"""Order preview, cryptographically bound confirmation, atomic placement, tracking & cancel."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.errors import AppError
from app.models import (
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderFeedback,
    OrderItem,
    OrderStatusHistory,
    Restaurant,
    User,
)
from app.rules import (
    calculate_bill,
    calculate_eta_minutes,
    check_dish_safety,
    check_restaurant_available,
    format_rupees,
    normalize_city,
)
from app.security import generate_confirmation_token, hash_confirmation_token
from app.services.auth_service import get_default_address, serialize_address
from app.services.cart_service import get_or_create_cart
from app.services.catalog_service import get_city_average_coords, get_user_safety_context

LIFECYCLE_ORDER = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")
CANCELLABLE_STATUSES = ("PLACED", "ACCEPTED")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def serialize_feedback(fb: OrderFeedback) -> dict[str, Any]:
    return {
        "id": fb.id,
        "order_id": fb.order_id,
        "restaurant_id": fb.restaurant_id,
        "rating": fb.rating,
        "food_rating": fb.food_rating,
        "delivery_rating": fb.delivery_rating,
        "safety_accurate": fb.safety_accurate,
        "tags": list(fb.tags or []),
        "comment": fb.comment,
        "created_at": _as_utc(fb.created_at).isoformat(),
        "updated_at": _as_utc(fb.updated_at).isoformat(),
    }


def serialize_order(order: Order) -> dict[str, Any]:
    return {
        "id": order.id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant_name,
        "status": order.status,
        "subtotal_paise": order.subtotal_paise,
        "subtotal": order.subtotal_paise / 100.0,
        "tax_paise": order.tax_paise,
        "tax": order.tax_paise / 100.0,
        "delivery_fee_paise": order.delivery_fee_paise,
        "delivery_fee": order.delivery_fee_paise / 100.0,
        "total_paise": order.total_paise,
        "total": order.total_paise / 100.0,
        "eta_minutes": order.eta_minutes,
        "eta_approximate": order.eta_approximate,
        "delivery_address": order.delivery_address_snapshot,
        "delivery_instructions": order.delivery_instructions,
        "source": order.source,
        "cancelled_reason": order.cancelled_reason,
        "items": [
            {
                "id": item.id,
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "veg_type": item.veg_type,
                "jain_friendly": item.jain_friendly,
                "allergens": item.allergens,
                "spice_level": item.spice_level,
                "quantity": item.quantity,
                "unit_price_paise": item.unit_price_paise,
                "unit_price": item.unit_price_paise / 100.0,
                "line_total_paise": item.line_total_paise,
                "line_total": item.line_total_paise / 100.0,
            }
            for item in order.items
        ],
        "history": [
            {
                "from_status": h.from_status,
                "to_status": h.to_status,
                "note": h.note,
                "timestamp": _as_utc(h.created_at).isoformat(),
            }
            for h in sorted(order.history, key=lambda x: x.created_at)
        ],
        "created_at": _as_utc(order.created_at).isoformat(),
        "updated_at": _as_utc(order.updated_at).isoformat(),
        "last_status_at": _as_utc(order.last_status_at).isoformat(),
        "feedback": serialize_feedback(order.feedback) if order.feedback is not None else None,
    }


def preview_order(
    db: Session,
    user: User,
    *,
    delivery_instructions: str = "",
    budget_cap_rupees: float | None = None,
    conversation_id: str | None = None,
    conversation_diet: str | None = None,
    conversation_allergens: list[str] | None = None,
    source: str = "REST",
) -> dict[str, Any]:
    """Validate cart, compute authoritative bill/ETA/warnings, create hashed confirmation."""
    settings = get_settings()
    cart = get_or_create_cart(db, user.id)
    if not cart.items or not cart.restaurant_id:
        raise AppError(
            code="EMPTY_CART",
            message="Your cart is empty.",
            hint="Add at least one safe dish to your cart before previewing an order.",
            status_code=400,
        )

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise AppError(
            code="RESTAURANT_NOT_FOUND",
            message="The restaurant in your cart no longer exists.",
            hint="Clear your cart and pick another restaurant.",
            status_code=404,
        )

    profile, active_diet, blocked_allergens = get_user_safety_context(
        db,
        user,
        conversation_diet=conversation_diet,
        conversation_allergens=conversation_allergens,
    )
    user_city = normalize_city(profile.city)
    if restaurant.city != user_city:
        raise AppError(
            code="CITY_MISMATCH",
            message=f"{restaurant.name} is in {restaurant.city}, not your city ({user_city}).",
            hint=f"Clear your cart and order from a restaurant in {user_city}.",
            status_code=400,
        )

    available, avail_reason = check_restaurant_available(is_open=restaurant.is_open, open_hours=restaurant.open_hours)
    if not available:
        raise AppError(
            code="RESTAURANT_CLOSED",
            message=f"{restaurant.name}: {avail_reason}",
            hint="Orders cannot be placed while the restaurant is closed.",
            status_code=409,
        )

    default_addr = get_default_address(db, user.id)
    if default_addr is None:
        raise AppError(
            code="ADDRESS_REQUIRED",
            message="No delivery address found for your account.",
            hint="Add a delivery address in your profile before ordering.",
            status_code=400,
        )

    cart_items_snapshot: list[dict[str, Any]] = []
    subtotal_paise = 0
    max_prep = 0
    warnings: list[str] = []

    for ci in cart.items:
        dish = db.get(Dish, ci.dish_id)
        if dish is None:
            raise AppError(
                code="DISH_NOT_FOUND",
                message=f"Dish '{ci.dish_id}' in your cart is no longer available.",
                hint="Remove the unavailable dish from your cart.",
                status_code=404,
            )
        safety = check_dish_safety(
            dish_name=dish.name,
            veg_type=dish.veg_type,
            jain_friendly=dish.jain_friendly,
            dish_allergens=dish.allergens,
            restaurant_cuisine=restaurant.cuisine,
            active_diet=active_diet,
            blocked_allergens=blocked_allergens,
        )
        if not safety.allowed:
            raise AppError(
                code=safety.code or "DISH_NOT_ALLOWED",
                message=f"{dish.name} cannot be ordered: {safety.reason}",
                hint="Remove this dish from your cart before previewing.",
                status_code=400,
            )
        for note in safety.notes:
            if note not in warnings:
                warnings.append(note)

        line_total = dish.price_paise * ci.quantity
        subtotal_paise += line_total
        if dish.prep_minutes > max_prep:
            max_prep = dish.prep_minutes
        cart_items_snapshot.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": dish.allergens,
                "quantity": ci.quantity,
                "unit_price_paise": dish.price_paise,
                "unit_price": dish.price_paise / 100.0,
                "line_total_paise": line_total,
                "line_total": line_total / 100.0,
                "prep_minutes": dish.prep_minutes,
            }
        )

    bill = calculate_bill(subtotal_paise)
    user_lat = default_addr.lat if default_addr.city == restaurant.city else None
    user_lng = default_addr.lng if default_addr.city == restaurant.city else None
    city_avg_lat, city_avg_lng = get_city_average_coords(db, restaurant.city)
    eta_minutes, eta_approximate = calculate_eta_minutes(
        max_prep_minutes=max_prep,
        restaurant_lat=restaurant.lat,
        restaurant_lng=restaurant.lng,
        user_lat=user_lat,
        user_lng=user_lng,
        city_avg_lat=city_avg_lat,
        city_avg_lng=city_avg_lng,
    )

    if eta_approximate:
        warnings.append("ETA is approximate (based on city average coordinates because your address has no lat/lng).")

    budget_cap_paise = int(round(budget_cap_rupees * 100)) if budget_cap_rupees is not None else None
    if budget_cap_paise is not None and bill.total_paise > budget_cap_paise:
        overage = bill.total_paise - budget_cap_paise
        warnings.append(
            f"Hard budget cap exceeded: total {format_rupees(bill.total_paise)} exceeds "
            f"{format_rupees(budget_cap_paise)} by {format_rupees(overage)}."
        )

    requires_budget_override = False
    if profile.default_budget_paise is not None and bill.total_paise > profile.default_budget_paise:
        requires_budget_override = True
        overage = bill.total_paise - profile.default_budget_paise
        warnings.append(
            f"Total {format_rupees(bill.total_paise)} exceeds your default budget of "
            f"{format_rupees(profile.default_budget_paise)} by {format_rupees(overage)}. "
            "Explicit approval is required to exceed your budget."
        )

    if bill.requires_high_value_confirm:
        warnings.append(
            f"High-value order: total {format_rupees(bill.total_paise)} is above "
            f"{format_rupees(settings.high_value_threshold_paise)}. "
            "A second explicit confirmation (confirm_high_value=true) is required."
        )

    addr_snapshot = serialize_address(default_addr)
    cart_snapshot = {
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "restaurant_city": restaurant.city,
        "restaurant_cuisine": restaurant.cuisine,
        "items": cart_items_snapshot,
    }

    # Invalidate older open confirmations for this user so only the latest preview stays valid
    db.execute(
        update(OrderConfirmation)
        .where(OrderConfirmation.user_id == user.id, OrderConfirmation.status == "OPEN")
        .values(status="INVALIDATED")
    )

    raw_token, token_hash = generate_confirmation_token()
    now = _utcnow()
    expires_at = now + timedelta(seconds=settings.confirmation_ttl_seconds)

    conf = OrderConfirmation(
        token_hash=token_hash,
        user_id=user.id,
        cart_id=cart.id,
        address_id=default_addr.id,
        conversation_id=conversation_id,
        cart_version=cart.version,
        restaurant_id=restaurant.id,
        cart_snapshot=cart_snapshot,
        address_snapshot=addr_snapshot,
        delivery_instructions=delivery_instructions.strip(),
        subtotal_paise=bill.subtotal_paise,
        tax_paise=bill.tax_paise,
        delivery_fee_paise=bill.delivery_fee_paise,
        total_paise=bill.total_paise,
        eta_minutes=eta_minutes,
        eta_approximate=eta_approximate,
        warnings=warnings,
        active_diet=active_diet,
        active_allergens=blocked_allergens,
        budget_cap_paise=budget_cap_paise,
        requires_budget_override=requires_budget_override,
        requires_high_value_confirm=bill.requires_high_value_confirm,
        status="OPEN",
        source=source,
        expires_at=expires_at,
    )
    db.add(conf)
    db.commit()

    return {
        "confirmation_id": raw_token,
        "expires_at": expires_at.isoformat(),
        "cart": cart_snapshot,
        "address": addr_snapshot,
        "delivery_instructions": conf.delivery_instructions,
        "subtotal_paise": bill.subtotal_paise,
        "subtotal": bill.subtotal_paise / 100.0,
        "tax_paise": bill.tax_paise,
        "tax": bill.tax_paise / 100.0,
        "delivery_fee_paise": bill.delivery_fee_paise,
        "delivery_fee": bill.delivery_fee_paise / 100.0,
        "total_paise": bill.total_paise,
        "total": bill.total_paise / 100.0,
        "eta_minutes": eta_minutes,
        "eta_approximate": eta_approximate,
        "warnings": warnings,
        "requires_budget_override": requires_budget_override,
        "requires_high_value_confirm": bill.requires_high_value_confirm,
    }


def approve_confirmation(
    db: Session,
    user: User,
    *,
    raw_confirmation_id: str,
    approve_high_value: bool = False,
    approve_budget_override: bool = False,
) -> OrderConfirmation:
    """Record explicit human approval (button click or clear 'yes') AFTER preview creation."""
    token_hash = hash_confirmation_token(raw_confirmation_id.strip())
    conf = db.execute(
        select(OrderConfirmation).where(
            OrderConfirmation.token_hash == token_hash,
            OrderConfirmation.user_id == user.id,
        )
    ).scalar_one_or_none()
    if conf is None:
        raise AppError(
            code="CONFIRMATION_NOT_FOUND",
            message="Confirmation ID was not found for your account.",
            hint="Call preview_order to generate a fresh confirmation.",
            status_code=404,
        )
    if conf.status == "USED":
        raise AppError(
            code="CONFIRMATION_USED",
            message="This confirmation has already been used.",
            hint="Preview a new order if you want to place another one.",
            status_code=409,
        )
    if conf.status == "INVALIDATED":
        raise AppError(
            code="CONFIRMATION_INVALIDATED",
            message="This confirmation was invalidated by a cart or address change.",
            hint="Preview your order again before approving.",
            status_code=409,
        )
    now = _utcnow()
    if _as_utc(conf.expires_at) <= now:
        conf.status = "EXPIRED"
        db.commit()
        raise AppError(
            code="CONFIRMATION_EXPIRED",
            message="This confirmation has expired.",
            hint="Preview your order again to get a new confirmation ID.",
            status_code=409,
        )

    conf.user_approved_at = now
    if approve_high_value:
        conf.user_high_value_approved_at = now
    if approve_budget_override:
        conf.user_budget_approved_at = now
    db.commit()
    db.refresh(conf)
    return conf


def place_order(
    db: Session,
    user: User,
    *,
    confirmation_id: str,
    confirm_high_value: bool = False,
    confirm_budget_override: bool = False,
    require_user_approval: bool = False,
    conversation_diet: str | None = None,
    conversation_allergens: list[str] | None = None,
    source: str = "REST",
) -> dict[str, Any]:
    """Atomically verify & consume confirmation and place the order in one transaction."""
    if not confirmation_id or not confirmation_id.strip():
        raise AppError(
            code="CONFIRMATION_REQUIRED",
            message="A confirmation_id from preview_order is required.",
            hint="Call preview_order first and obtain explicit user approval.",
            status_code=400,
        )

    token_hash = hash_confirmation_token(confirmation_id.strip())
    settings = get_settings()
    dialect = db.get_bind().dialect.name

    stmt = select(OrderConfirmation).where(OrderConfirmation.token_hash == token_hash)
    if dialect == "postgresql":
        stmt = stmt.with_for_update()
    conf = db.execute(stmt).scalar_one_or_none()

    if conf is None or conf.user_id != user.id:
        raise AppError(
            code="CONFIRMATION_NOT_FOUND",
            message="Confirmation ID is invalid or does not belong to you.",
            hint="Call preview_order to generate a valid confirmation ID.",
            status_code=404,
        )

    if conf.status == "USED":
        raise AppError(
            code="CONFIRMATION_USED",
            message="This confirmation ID has already been used.",
            hint="Each confirmation ID can only place one order. Call preview_order for a new order.",
            status_code=409,
        )
    if conf.status == "INVALIDATED":
        raise AppError(
            code="CONFIRMATION_INVALIDATED",
            message="This confirmation ID was invalidated because your cart, profile, or address changed.",
            hint="Call preview_order again to get an updated confirmation.",
            status_code=409,
        )

    now = _utcnow()
    if conf.status == "EXPIRED" or _as_utc(conf.expires_at) <= now:
        conf.status = "EXPIRED"
        db.commit()
        raise AppError(
            code="CONFIRMATION_EXPIRED",
            message="This confirmation ID has expired.",
            hint="Call preview_order again to generate a fresh confirmation ID.",
            status_code=409,
        )

    # Genie agent guard: confirmation ID alone is NOT proof of human consent!
    if require_user_approval:
        if conf.user_approved_at is None or _as_utc(conf.user_approved_at) < _as_utc(conf.created_at):
            raise AppError(
                code="USER_APPROVAL_REQUIRED",
                message="Order cannot be placed without explicit user approval recorded after preview.",
                hint="Ask the user to approve this preview (or click Place order).",
                status_code=403,
            )

    # Verify cart version matches snapshot
    cart = get_or_create_cart(db, user.id)
    if cart.version != conf.cart_version or not cart.items or cart.restaurant_id != conf.restaurant_id:
        # Guard with status='OPEN' so a losing concurrent thread never overwrites 'USED'!
        upd = db.execute(
            update(OrderConfirmation)
            .where(OrderConfirmation.id == conf.id, OrderConfirmation.status == "OPEN")
            .values(status="INVALIDATED")
        )
        db.commit()
        if upd.rowcount == 0:
            raise AppError(
                code="CONFIRMATION_USED",
                message="This confirmation ID has already been used.",
                hint="Each confirmation ID can only place one order. Call preview_order for a new order.",
                status_code=409,
            )
        raise AppError(
            code="CART_CHANGED",
            message="Your cart changed after the order preview was generated.",
            hint="Call preview_order again to review the updated cart.",
            status_code=409,
        )

    # Verify default address still matches snapshot
    default_addr = get_default_address(db, user.id)
    if default_addr is None or serialize_address(default_addr) != conf.address_snapshot:
        upd = db.execute(
            update(OrderConfirmation)
            .where(OrderConfirmation.id == conf.id, OrderConfirmation.status == "OPEN")
            .values(status="INVALIDATED")
        )
        db.commit()
        if upd.rowcount == 0:
            raise AppError(
                code="CONFIRMATION_USED",
                message="This confirmation ID has already been used.",
                hint="Each confirmation ID can only place one order. Call preview_order for a new order.",
                status_code=409,
            )
        raise AppError(
            code="ADDRESS_CHANGED",
            message="Your delivery address changed after the preview.",
            hint="Call preview_order again to confirm the new address.",
            status_code=409,
        )

    # Recheck restaurant status and city
    restaurant = db.get(Restaurant, conf.restaurant_id)
    if restaurant is None:
        raise AppError(
            code="RESTAURANT_NOT_FOUND",
            message="Restaurant no longer exists.",
            hint="Search for another restaurant.",
            status_code=404,
        )

    profile, active_diet, blocked_allergens = get_user_safety_context(
        db,
        user,
        conversation_diet=conversation_diet or conf.active_diet,
        conversation_allergens=list(conf.active_allergens or []) + list(conversation_allergens or []),
    )
    if restaurant.city != normalize_city(profile.city):
        raise AppError(
            code="CITY_MISMATCH",
            message=f"{restaurant.name} is not in your city ({profile.city}).",
            hint="Order from a restaurant in your current city.",
            status_code=400,
        )

    available, avail_reason = check_restaurant_available(is_open=restaurant.is_open, open_hours=restaurant.open_hours)
    if not available:
        raise AppError(
            code="RESTAURANT_CLOSED",
            message=f"{restaurant.name}: {avail_reason}",
            hint="Orders cannot be placed while the restaurant is closed.",
            status_code=409,
        )

    # Recheck every dish's safety & authoritative price
    subtotal_paise = 0
    max_prep = 0
    order_items_to_create: list[OrderItem] = []

    for ci in cart.items:
        dish = db.get(Dish, ci.dish_id)
        if dish is None:
            raise AppError(
                code="DISH_NOT_FOUND",
                message=f"Dish '{ci.dish_id}' is no longer available.",
                hint="Update your cart and preview again.",
                status_code=404,
            )
        safety = check_dish_safety(
            dish_name=dish.name,
            veg_type=dish.veg_type,
            jain_friendly=dish.jain_friendly,
            dish_allergens=dish.allergens,
            restaurant_cuisine=restaurant.cuisine,
            active_diet=active_diet,
            blocked_allergens=blocked_allergens,
        )
        if not safety.allowed:
            raise AppError(
                code=safety.code or "DISH_NOT_ALLOWED",
                message=f"Safety check failed for {dish.name}: {safety.reason}",
                hint="Remove the dish from your cart and preview again.",
                status_code=400,
            )
        line_total = dish.price_paise * ci.quantity
        subtotal_paise += line_total
        if dish.prep_minutes > max_prep:
            max_prep = dish.prep_minutes
        order_items_to_create.append(
            OrderItem(
                dish_id=dish.id,
                dish_name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                allergens=dish.allergens,
                spice_level=dish.spice_level,
                unit_price_paise=dish.price_paise,
                quantity=ci.quantity,
                line_total_paise=line_total,
            )
        )

    bill = calculate_bill(subtotal_paise)
    if bill.total_paise != conf.total_paise:
        upd = db.execute(
            update(OrderConfirmation)
            .where(OrderConfirmation.id == conf.id, OrderConfirmation.status == "OPEN")
            .values(status="INVALIDATED")
        )
        db.commit()
        if upd.rowcount == 0:
            raise AppError(
                code="CONFIRMATION_USED",
                message="This confirmation ID has already been used.",
                hint="Each confirmation ID can only place one order. Call preview_order for a new order.",
                status_code=409,
            )
        raise AppError(
            code="PRICE_CHANGED",
            message=(
                f"Menu price changed from {format_rupees(conf.total_paise)} "
                f"to {format_rupees(bill.total_paise)}."
            ),
            hint="Call preview_order again to review the updated total.",
            status_code=409,
        )

    # Hard request budget cap cannot be silently ignored
    if conf.budget_cap_paise is not None and bill.total_paise > conf.budget_cap_paise:
        raise AppError(
            code="BUDGET_CAP_EXCEEDED",
            message=(
                f"Total {format_rupees(bill.total_paise)} exceeds the stated budget cap "
                f"of {format_rupees(conf.budget_cap_paise)}."
            ),
            hint="Reduce quantities or choose less expensive dishes.",
            status_code=400,
        )

    # Profile default budget override check
    if profile.default_budget_paise is not None and bill.total_paise > profile.default_budget_paise:
        budget_ok = confirm_budget_override or (conf.user_budget_approved_at is not None)
        if not budget_ok:
            overage = bill.total_paise - profile.default_budget_paise
            raise AppError(
                code="BUDGET_OVERRIDE_REQUIRED",
                message=(
                    f"Total {format_rupees(bill.total_paise)} exceeds your default budget "
                    f"({format_rupees(profile.default_budget_paise)}) by {format_rupees(overage)}."
                ),
                hint="Show the overage to the user and get explicit approval before placing.",
                status_code=400,
            )

    # High-value (> ₹2,000) second explicit confirmation rule
    if bill.requires_high_value_confirm:
        hv_ok = (
            (confirm_high_value and conf.user_high_value_approved_at is not None)
            if require_user_approval
            else confirm_high_value
        )
        if not hv_ok:
            raise AppError(
                code="HIGH_VALUE_CONFIRMATION_REQUIRED",
                message=(
                    f"Total {format_rupees(bill.total_paise)} exceeds "
                    f"{format_rupees(settings.high_value_threshold_paise)}. "
                    "A second explicit confirmation is required."
                ),
                hint="Confirm explicitly with confirm_high_value=true after user approval.",
                status_code=400,
            )

    # ATOMIC CONSUME: guarantees EXACTLY ONE concurrent place_order succeeds!
    claim_result = db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.id == conf.id,
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.status == "OPEN",
        )
        .values(status="USED", used_at=now)
    )
    if claim_result.rowcount != 1:
        db.rollback()
        raise AppError(
            code="CONFIRMATION_USED",
            message="This confirmation ID has already been consumed by another request.",
            hint="Call preview_order to start a new order.",
            status_code=409,
        )

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        status="PLACED",
        subtotal_paise=bill.subtotal_paise,
        tax_paise=bill.tax_paise,
        delivery_fee_paise=bill.delivery_fee_paise,
        total_paise=bill.total_paise,
        eta_minutes=conf.eta_minutes,
        eta_approximate=conf.eta_approximate,
        delivery_address_snapshot=conf.address_snapshot,
        delivery_instructions=conf.delivery_instructions,
        confirmation_id_used=conf.id,
        source=source,
        last_status_at=now,
    )
    db.add(order)
    db.flush()

    for oi in order_items_to_create:
        oi.order_id = order.id
        db.add(oi)

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=None,
            to_status="PLACED",
            note="Order placed and awaiting restaurant confirmation.",
            created_at=now,
        )
    )

    # Clear cart items atomically
    for ci in list(cart.items):
        db.delete(ci)
    cart.restaurant_id = None
    cart.version += 1

    db.commit()

    fresh = db.execute(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.history), selectinload(Order.feedback))
        .where(Order.id == order.id)
    ).scalar_one()
    return serialize_order(fresh)


def list_orders(db: Session, user: User) -> list[dict[str, Any]]:
    orders = db.execute(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.history), selectinload(Order.feedback))
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
    ).scalars().all()
    return [serialize_order(o) for o in orders]


def get_order(db: Session, user: User, order_id: str) -> dict[str, Any]:
    order = db.execute(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.history), selectinload(Order.feedback))
        .where(Order.id == order_id, Order.user_id == user.id)
    ).scalar_one_or_none()
    if order is None:
        raise AppError(
            code="ORDER_NOT_FOUND",
            message=f"Order '{order_id}' was not found.",
            hint="Check your order history for valid order IDs.",
            status_code=404,
        )
    return serialize_order(order)


def cancel_order(db: Session, user: User, order_id: str, reason: str = "Cancelled by user") -> dict[str, Any]:
    order = db.execute(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.history))
        .where(Order.id == order_id, Order.user_id == user.id)
    ).scalar_one_or_none()
    if order is None:
        raise AppError(
            code="ORDER_NOT_FOUND",
            message=f"Order '{order_id}' was not found.",
            hint="Check your order history for valid order IDs.",
            status_code=404,
        )
    if order.status == "CANCELLED":
        raise AppError(
            code="ORDER_ALREADY_CANCELLED",
            message="This order is already cancelled.",
            hint="No further action is needed.",
            status_code=409,
        )
    if order.status not in CANCELLABLE_STATUSES:
        raise AppError(
            code="CANNOT_CANCEL_ORDER",
            message=f"Orders in status '{order.status}' cannot be cancelled.",
            hint="Orders can only be cancelled while PLACED or ACCEPTED.",
            status_code=409,
        )

    now = _utcnow()
    prev = order.status
    order.status = "CANCELLED"
    order.cancelled_reason = reason.strip() or "Cancelled by user"
    order.last_status_at = now
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=prev,
            to_status="CANCELLED",
            note=order.cancelled_reason,
            created_at=now,
        )
    )
    db.commit()
    db.refresh(order)
    return serialize_order(order)


def advance_order_status(db: Session, order: Order, note: str | None = None) -> Order | None:
    """Advance an active order one step along PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED."""
    if order.status not in LIFECYCLE_ORDER:
        return None
    idx = LIFECYCLE_ORDER.index(order.status)
    if idx >= len(LIFECYCLE_ORDER) - 1:
        return None
    prev = order.status
    nxt = LIFECYCLE_ORDER[idx + 1]
    now = _utcnow()
    order.status = nxt
    order.last_status_at = now
    default_notes = {
        "ACCEPTED": "Restaurant accepted your order.",
        "PREPARING": "Kitchen is freshly preparing your dishes.",
        "OUT_FOR_DELIVERY": "Delivery partner picked up your order and is on the way.",
        "DELIVERED": "Order delivered. Enjoy your meal!",
    }
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=prev,
            to_status=nxt,
            note=note or default_notes.get(nxt, f"Status changed to {nxt}."),
            created_at=now,
        )
    )
    return order


def advance_due_orders(db: Session, interval_seconds: int) -> list[dict[str, Any]]:
    """Advance all orders whose last_status_at is older than interval_seconds."""
    cutoff = _utcnow() - timedelta(seconds=max(1, interval_seconds))
    active = db.execute(
        select(Order).where(Order.status.in_(LIFECYCLE_ORDER[:-1]))
    ).scalars().all()
    transitions: list[dict[str, Any]] = []
    for order in active:
        if _as_utc(order.last_status_at) <= cutoff:
            prev = order.status
            updated = advance_order_status(db, order)
            if updated is not None:
                transitions.append(
                    {
                        "order_id": updated.id,
                        "user_id": updated.user_id,
                        "from_status": prev,
                        "to_status": updated.status,
                        "timestamp": _as_utc(updated.last_status_at).isoformat(),
                    }
                )
    if transitions:
        db.commit()
    return transitions


def advance_order_by_id(db: Session, user: User, order_id: str) -> dict[str, Any]:
    """Manually advance a user's order one step in the lifecycle simulator."""
    order = db.execute(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.history), selectinload(Order.feedback))
        .where(Order.id == order_id, Order.user_id == user.id)
    ).scalar_one_or_none()
    if order is None:
        raise AppError(
            code="ORDER_NOT_FOUND",
            message=f"Order '{order_id}' was not found.",
            hint="Check your order history for valid order IDs.",
            status_code=404,
        )
    if order.status == "CANCELLED":
        raise AppError(
            code="ORDER_CANCELLED",
            message="Cancelled orders cannot be advanced.",
            hint="Place a new order to track delivery progress.",
            status_code=409,
        )
    if order.status == "DELIVERED":
        raise AppError(
            code="ORDER_ALREADY_DELIVERED",
            message="This order has already been delivered.",
            hint="You can leave feedback for this order instead.",
            status_code=409,
        )
    advance_order_status(db, order)
    db.commit()
    db.refresh(order)
    return serialize_order(order)


def submit_order_feedback(
    db: Session,
    user: User,
    order_id: str,
    *,
    rating: int,
    food_rating: int | None = None,
    delivery_rating: int | None = None,
    safety_accurate: bool = True,
    tags: list[str] | None = None,
    comment: str = "",
) -> dict[str, Any]:
    """Create or update customer feedback & ratings for an order owned by the user."""
    order = db.execute(
        select(Order).where(Order.id == order_id, Order.user_id == user.id)
    ).scalar_one_or_none()
    if order is None:
        raise AppError(
            code="ORDER_NOT_FOUND",
            message=f"Order '{order_id}' was not found.",
            hint="You can only leave feedback on your own orders.",
            status_code=404,
        )
    cleaned_tags = [str(t).strip()[:40] for t in (tags or []) if str(t).strip()][:10]
    existing = db.execute(
        select(OrderFeedback).where(OrderFeedback.order_id == order.id)
    ).scalar_one_or_none()
    if existing is None:
        fb = OrderFeedback(
            order_id=order.id,
            user_id=user.id,
            restaurant_id=order.restaurant_id,
            rating=rating,
            food_rating=food_rating,
            delivery_rating=delivery_rating,
            safety_accurate=safety_accurate,
            tags=cleaned_tags,
            comment=comment.strip(),
        )
        db.add(fb)
        db.commit()
        db.refresh(fb)
        return serialize_feedback(fb)
    existing.rating = rating
    existing.food_rating = food_rating
    existing.delivery_rating = delivery_rating
    existing.safety_accurate = safety_accurate
    existing.tags = cleaned_tags
    existing.comment = comment.strip()
    db.commit()
    db.refresh(existing)
    return serialize_feedback(existing)


def list_user_feedback(db: Session, user: User) -> list[dict[str, Any]]:
    rows = db.execute(
        select(OrderFeedback, Order.restaurant_name)
        .join(Order, OrderFeedback.order_id == Order.id)
        .where(OrderFeedback.user_id == user.id)
        .order_by(OrderFeedback.updated_at.desc())
    ).all()
    out = []
    for fb, rest_name in rows:
        item = serialize_feedback(fb)
        item["restaurant_name"] = rest_name
        out.append(item)
    return out


def list_restaurant_feedback(db: Session, restaurant_id: str) -> dict[str, Any]:
    rid = restaurant_id.strip().upper()
    rows = db.execute(
        select(OrderFeedback, User.name)
        .join(User, OrderFeedback.user_id == User.id)
        .where(OrderFeedback.restaurant_id == rid)
        .order_by(OrderFeedback.created_at.desc())
        .limit(50)
    ).all()
    items = []
    for fb, uname in rows:
        data = serialize_feedback(fb)
        # First name / initial only for privacy
        data["customer_name"] = uname.split(" ")[0] if uname else "Customer"
        items.append(data)
    avg = round(sum(i["rating"] for i in items) / len(items), 2) if items else None
    return {"restaurant_id": rid, "count": len(items), "average_rating": avg, "feedback": items}
