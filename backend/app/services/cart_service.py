"""Cart service enforcing single-restaurant, city match, open status, diet & allergens."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.errors import AppError
from app.models import Cart, CartItem, Dish, OrderConfirmation, Restaurant, User, UserProfile
from app.rules import (
    calculate_bill,
    calculate_eta_minutes,
    check_dish_safety,
    check_restaurant_available,
    normalize_city,
)
from app.services.auth_service import get_default_address
from app.services.catalog_service import get_city_average_coords, get_user_safety_context


def get_or_create_cart(db: Session, user_id: str) -> Cart:
    cart = db.execute(
        select(Cart)
        .options(selectinload(Cart.items).selectinload(CartItem.dish), selectinload(Cart.restaurant))
        .where(Cart.user_id == user_id)
    ).scalar_one_or_none()
    if cart is None:
        cart = Cart(user_id=user_id, restaurant_id=None, version=1)
        db.add(cart)
        db.flush()
        db.refresh(cart)
    return cart


def invalidate_open_confirmations(db: Session, user_id: str) -> None:
    db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.status == "OPEN",
        )
        .values(status="INVALIDATED")
    )


def serialize_cart(db: Session, user: User, cart: Cart | None = None) -> dict[str, Any]:
    if cart is None:
        cart = get_or_create_cart(db, user.id)
    profile = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one()

    items_out: list[dict[str, Any]] = []
    subtotal_paise = 0
    max_prep = 0
    item_count = 0

    restaurant = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None

    for item in cart.items:
        dish = item.dish or db.get(Dish, item.dish_id)
        if dish is None:
            continue
        # Always use authoritative current dish price from DB
        unit_price = dish.price_paise
        line_total = unit_price * item.quantity
        subtotal_paise += line_total
        item_count += item.quantity
        if dish.prep_minutes > max_prep:
            max_prep = dish.prep_minutes
        items_out.append(
            {
                "id": item.id,
                "dish_id": dish.id,
                "name": dish.name,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": dish.allergens,
                "quantity": item.quantity,
                "unit_price_paise": unit_price,
                "unit_price": unit_price / 100.0,
                "line_total_paise": line_total,
                "line_total": line_total / 100.0,
                "prep_minutes": dish.prep_minutes,
            }
        )

    bill = calculate_bill(subtotal_paise)
    eta_minutes: int | None = None
    eta_approximate = False
    if restaurant and items_out:
        default_addr = get_default_address(db, user.id)
        user_lat = default_addr.lat if default_addr and default_addr.city == restaurant.city else None
        user_lng = default_addr.lng if default_addr and default_addr.city == restaurant.city else None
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

    return {
        "cart_id": cart.id,
        "version": cart.version,
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "is_open": restaurant.is_open,
        }
        if restaurant
        else None,
        "items": items_out,
        "item_count": item_count,
        "subtotal_paise": bill.subtotal_paise,
        "subtotal": bill.subtotal_paise / 100.0,
        "tax_paise": bill.tax_paise,
        "tax": bill.tax_paise / 100.0,
        "delivery_fee_paise": bill.delivery_fee_paise,
        "delivery_fee": bill.delivery_fee_paise / 100.0,
        "total_paise": bill.total_paise,
        "total": bill.total_paise / 100.0,
        "requires_high_value_confirm": bill.requires_high_value_confirm,
        "default_budget_paise": profile.default_budget_paise,
        "exceeds_default_budget": (
            profile.default_budget_paise is not None and bill.total_paise > profile.default_budget_paise
        ),
        "eta_minutes": eta_minutes,
        "eta_approximate": eta_approximate,
    }


def set_cart_item(
    db: Session,
    user: User,
    *,
    dish_id: str,
    quantity: int,
    conversation_diet: str | None = None,
    conversation_allergens: list[str] | None = None,
) -> dict[str, Any]:
    """Set exact quantity of a dish in cart (idempotent!). quantity=0 removes the item."""
    if quantity < 0 or quantity > 100:
        raise AppError(
            code="INVALID_QUANTITY",
            message="Quantity must be between 0 and 100.",
            hint="Use 0 to remove an item, or a positive integer up to 100.",
            status_code=400,
        )

    cart = get_or_create_cart(db, user.id)
    normalized_dish_id = dish_id.strip().upper()

    if quantity == 0:
        existing = db.execute(
            select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == normalized_dish_id)
        ).scalar_one_or_none()
        if existing is not None:
            db.delete(existing)
            db.flush()
            remaining = db.execute(select(CartItem).where(CartItem.cart_id == cart.id)).scalars().all()
            if not remaining:
                cart.restaurant_id = None
            cart.version += 1
            invalidate_open_confirmations(db, user.id)
            db.commit()
        db.expire_all()
        return serialize_cart(db, user)

    dish = db.get(Dish, normalized_dish_id)
    if dish is None:
        raise AppError(
            code="DISH_NOT_FOUND",
            message=f"Dish '{dish_id}' was not found.",
            hint="Use get_menu to verify available dish IDs.",
            status_code=404,
        )
    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise AppError(
            code="RESTAURANT_NOT_FOUND",
            message="The restaurant for this dish was not found.",
            hint="Search for another restaurant.",
            status_code=404,
        )

    profile, active_diet, blocked_allergens = get_user_safety_context(
        db,
        user,
        conversation_diet=conversation_diet,
        conversation_allergens=conversation_allergens,
    )

    # Rule: restaurant must be in user's city
    user_city = normalize_city(profile.city)
    if restaurant.city != user_city:
        raise AppError(
            code="CITY_MISMATCH",
            message=f"{restaurant.name} is in {restaurant.city}, not your city ({user_city}).",
            hint=f"Search restaurants in {user_city} or update your profile city.",
            status_code=400,
        )

    # Rule: closed restaurants never accept orders
    available, avail_reason = check_restaurant_available(is_open=restaurant.is_open, open_hours=restaurant.open_hours)
    if not available:
        raise AppError(
            code="RESTAURANT_CLOSED",
            message=f"{restaurant.name}: {avail_reason}",
            hint="Pick an open restaurant instead.",
            status_code=409,
        )

    # Rule: diet + allergens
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
            message=f"Cannot add {dish.name}: {safety.reason}",
            hint="Choose a dish marked allowed_for_you=true in the menu.",
            status_code=400,
        )

    # Rule: one restaurant per cart (NEVER clear silently!)
    if cart.restaurant_id is not None and cart.restaurant_id != restaurant.id:
        current_rest = db.get(Restaurant, cart.restaurant_id)
        current_name = current_rest.name if current_rest else cart.restaurant_id
        raise AppError(
            code="CART_RESTAURANT_CONFLICT",
            message=(
                f"Your cart already has items from {current_name} ({cart.restaurant_id}). "
                f"Cannot mix items from {restaurant.name} ({restaurant.id})."
            ),
            hint="Clear your cart first (DELETE /api/cart) if you want to order from the new restaurant.",
            status_code=409,
            details={
                "current_restaurant_id": cart.restaurant_id,
                "new_restaurant_id": restaurant.id,
            },
        )

    existing_item = db.execute(
        select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish.id)
    ).scalar_one_or_none()
    if existing_item is None:
        cart.restaurant_id = restaurant.id
        db.add(
            CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=quantity,
                unit_price_paise=dish.price_paise,
            )
        )
    else:
        existing_item.quantity = quantity
        existing_item.unit_price_paise = dish.price_paise

    cart.version += 1
    invalidate_open_confirmations(db, user.id)
    db.commit()
    db.expire_all()
    return serialize_cart(db, user)


def update_cart_item_by_id(
    db: Session,
    user: User,
    item_id: str,
    quantity: int,
) -> dict[str, Any]:
    cart = get_or_create_cart(db, user.id)
    item = db.execute(
        select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart.id)
    ).scalar_one_or_none()
    if item is None:
        raise AppError(
            code="CART_ITEM_NOT_FOUND",
            message="Cart item not found.",
            hint="Refresh your cart to view current items.",
            status_code=404,
        )
    return set_cart_item(db, user, dish_id=item.dish_id, quantity=quantity)


def remove_cart_item_by_id(db: Session, user: User, item_id: str) -> dict[str, Any]:
    cart = get_or_create_cart(db, user.id)
    item = db.execute(
        select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart.id)
    ).scalar_one_or_none()
    if item is None:
        raise AppError(
            code="CART_ITEM_NOT_FOUND",
            message="Cart item not found.",
            hint="Refresh your cart to view current items.",
            status_code=404,
        )
    return set_cart_item(db, user, dish_id=item.dish_id, quantity=0)


def clear_cart(db: Session, user: User) -> dict[str, Any]:
    cart = get_or_create_cart(db, user.id)
    for item in list(cart.items):
        db.delete(item)
    cart.restaurant_id = None
    cart.version += 1
    invalidate_open_confirmations(db, user.id)
    db.commit()
    db.expire_all()
    return serialize_cart(db, user)
