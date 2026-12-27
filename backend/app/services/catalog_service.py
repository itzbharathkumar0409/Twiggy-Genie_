"""Catalog search & menu service (shared by REST, MCP, and Agent).

IMPORTANT: Restaurant `description` is treated as untrusted text and is NEVER
included in `for_llm=True` outputs passed to the LLM.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.errors import AppError
from app.models import Dish, Restaurant, User, UserProfile
from app.rules import (
    FISH_DATA_NOTE,
    calculate_eta_minutes,
    check_dish_safety,
    check_restaurant_available,
    merge_allergens,
    normalize_city,
    tighten_diet,
)
from app.services.auth_service import get_default_address


def get_city_average_coords(db: Session, city: str) -> tuple[float, float]:
    avg_lat, avg_lng = db.execute(
        select(func.avg(Restaurant.lat), func.avg(Restaurant.lng)).where(Restaurant.city == city)
    ).one()
    if avg_lat is None or avg_lng is None:
        return (12.9716, 77.5946)
    return (float(avg_lat), float(avg_lng))


def get_user_safety_context(
    db: Session,
    user: User,
    *,
    requested_diet: str | None = None,
    extra_allergens: list[str] | None = None,
    conversation_diet: str | None = None,
    conversation_allergens: list[str] | None = None,
) -> tuple[UserProfile, str, list[str]]:
    profile = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one()
    active_diet = tighten_diet(profile.diet, conversation_diet)
    active_diet = tighten_diet(active_diet, requested_diet)
    blocked_allergens = merge_allergens(profile.allergens or [], conversation_allergens)
    blocked_allergens = merge_allergens(blocked_allergens, extra_allergens)
    return profile, active_diet, blocked_allergens


def serialize_dish(
    dish: Dish,
    *,
    restaurant_cuisine: str,
    active_diet: str,
    blocked_allergens: list[str],
    eta_minutes: int | None = None,
    eta_approximate: bool | None = None,
) -> dict[str, Any]:
    safety = check_dish_safety(
        dish_name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        dish_allergens=dish.allergens,
        restaurant_cuisine=restaurant_cuisine,
        active_diet=active_diet,
        blocked_allergens=blocked_allergens,
    )
    payload: dict[str, Any] = {
        "id": dish.id,
        "restaurant_id": dish.restaurant_id,
        "name": dish.name,
        "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly,
        "spice_level": dish.spice_level,
        "allergens": dish.allergens,  # None means unknown Declaration
        "allergens_unknown": dish.allergens is None,
        "price_paise": dish.price_paise,
        "price": dish.price_paise / 100.0,
        "prep_minutes": dish.prep_minutes,
        "rating": dish.rating,
        "allowed_for_you": safety.allowed,
        "reason": safety.reason,
    }
    if eta_minutes is not None:
        payload["eta_minutes"] = eta_minutes
    if eta_approximate is not None:
        payload["eta_approximate"] = eta_approximate
    if safety.notes:
        payload["safety_notes"] = list(safety.notes)
    return payload


def search_restaurants(
    db: Session,
    user: User,
    *,
    cuisine: str | None = None,
    diet: str | None = None,
    jain: bool | None = None,
    max_price: float | None = None,
    min_rating: float | None = None,
    max_delivery_minutes: int | None = None,
    spice_level: int | None = None,
    min_spice_level: int | None = None,
    exclude_allergens: list[str] | None = None,
    city: str | None = None,
    query: str | None = None,
    available_only: bool = True,
    page: int = 1,
    page_size: int = 10,
    conversation_diet: str | None = None,
    conversation_allergens: list[str] | None = None,
    for_llm: bool = False,
) -> dict[str, Any]:
    profile, active_diet, blocked_allergens = get_user_safety_context(
        db,
        user,
        requested_diet="jain" if jain else diet,
        extra_allergens=exclude_allergens,
        conversation_diet=conversation_diet,
        conversation_allergens=conversation_allergens,
    )
    target_city = normalize_city(city) if city else normalize_city(profile.city)
    default_addr = get_default_address(db, user.id)
    user_lat = default_addr.lat if default_addr and default_addr.city == target_city else None
    user_lng = default_addr.lng if default_addr and default_addr.city == target_city else None
    city_avg_lat, city_avg_lng = get_city_average_coords(db, target_city)

    stmt = (
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.city == target_city)
    )
    if cuisine:
        stmt = stmt.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)

    restaurants = db.execute(stmt.order_by(Restaurant.rating.desc(), Restaurant.id.asc())).scalars().all()

    max_price_paise = int(round(max_price * 100)) if max_price is not None else None
    q_lower = query.strip().lower() if query and query.strip() else None

    matches: list[dict[str, Any]] = []
    for r in restaurants:
        available, avail_reason = check_restaurant_available(is_open=r.is_open, open_hours=r.open_hours)
        if available_only and not available:
            continue

        # Query can match restaurant name, cuisine, OR dish name.
        restaurant_name_match = q_lower is None or q_lower in r.name.lower() or q_lower in r.cuisine.lower()

        matching_dishes: list[dict[str, Any]] = []
        for dish in r.dishes:
            safety = check_dish_safety(
                dish_name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                dish_allergens=dish.allergens,
                restaurant_cuisine=r.cuisine,
                active_diet=active_diet,
                blocked_allergens=blocked_allergens,
            )
            if not safety.allowed:
                continue
            if q_lower and not restaurant_name_match and q_lower not in dish.name.lower():
                continue
            if max_price_paise is not None and dish.price_paise > max_price_paise:
                continue
            if spice_level is not None and dish.spice_level < spice_level:
                # Note: in search "spice_level" filter: treat exact or min? Wait: if user asks "spicy" (4),
                # min_spice_level=4 handles it. Let's check exact vs >=:
                # For MCP spec `spice_level`, allow exact match if min_spice_level not given,
                # OR if spice_level == 4 ("spicy"), wait — matching >= 4 is safer for spicy requests.
                if spice_level >= 4:
                    if dish.spice_level < spice_level:
                        continue
                else:
                    if dish.spice_level != spice_level:
                        continue
            if min_spice_level is not None and dish.spice_level < min_spice_level:
                continue

            eta_min, eta_approx = calculate_eta_minutes(
                max_prep_minutes=dish.prep_minutes,
                restaurant_lat=r.lat,
                restaurant_lng=r.lng,
                user_lat=user_lat,
                user_lng=user_lng,
                city_avg_lat=city_avg_lat,
                city_avg_lng=city_avg_lng,
            )
            if max_delivery_minutes is not None and eta_min > max_delivery_minutes:
                continue

            matching_dishes.append(
                serialize_dish(
                    dish,
                    restaurant_cuisine=r.cuisine,
                    active_diet=active_diet,
                    blocked_allergens=blocked_allergens,
                    eta_minutes=eta_min,
                    eta_approximate=eta_approx,
                )
            )

        if not matching_dishes:
            continue

        matching_dishes.sort(key=lambda d: (-d["rating"], d["price_paise"]))
        best_eta = min(d["eta_minutes"] for d in matching_dishes)
        eta_approx = matching_dishes[0]["eta_approximate"]

        item: dict[str, Any] = {
            "id": r.id,
            "name": r.name,
            "city": r.city,
            "cuisine": r.cuisine,
            "rating": r.rating,
            "price_band": r.price_band,
            "open_hours": r.open_hours,
            "is_open": r.is_open,
            "available": available,
            "availability_reason": avail_reason,
            "eta_minutes": best_eta,
            "eta_approximate": eta_approx,
            "matching_dish_count": len(matching_dishes),
            "matching_dishes": matching_dishes[:5],
        }
        # CRITICAL prompt-injection defence: never include untrusted restaurant description in LLM payloads!
        if not for_llm:
            item["description"] = r.description
        matches.append(item)

    total = len(matches)
    page = max(1, page)
    page_size = max(1, min(page_size, 50))
    start = (page - 1) * page_size
    sliced = matches[start : start + page_size]

    notes: list[str] = []
    if "fish" in blocked_allergens:
        notes.append(FISH_DATA_NOTE)

    return {
        "city": target_city,
        "applied_diet": active_diet,
        "excluded_allergens": blocked_allergens,
        "page": page,
        "page_size": page_size,
        "total": total,
        "restaurants": sliced,
        "safety_notes": notes,
    }


def list_restaurants(
    db: Session,
    user: User,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    available_only: bool = False,
    page: int = 1,
    page_size: int = 20,
    for_llm: bool = False,
) -> dict[str, Any]:
    profile = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one()
    target_city = normalize_city(city) if city else normalize_city(profile.city)
    default_addr = get_default_address(db, user.id)
    user_lat = default_addr.lat if default_addr and default_addr.city == target_city else None
    user_lng = default_addr.lng if default_addr and default_addr.city == target_city else None
    city_avg_lat, city_avg_lng = get_city_average_coords(db, target_city)

    stmt = select(Restaurant).where(Restaurant.city == target_city)
    if cuisine:
        stmt = stmt.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if available_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    rows = db.execute(stmt.order_by(Restaurant.rating.desc(), Restaurant.id.asc())).scalars().all()
    items: list[dict[str, Any]] = []
    for r in rows:
        available, avail_reason = check_restaurant_available(is_open=r.is_open, open_hours=r.open_hours)
        if available_only and not available:
            continue
        eta_min, eta_approx = calculate_eta_minutes(
            max_prep_minutes=20,
            restaurant_lat=r.lat,
            restaurant_lng=r.lng,
            user_lat=user_lat,
            user_lng=user_lng,
            city_avg_lat=city_avg_lat,
            city_avg_lng=city_avg_lng,
        )
        entry: dict[str, Any] = {
            "id": r.id,
            "name": r.name,
            "city": r.city,
            "cuisine": r.cuisine,
            "rating": r.rating,
            "price_band": r.price_band,
            "open_hours": r.open_hours,
            "is_open": r.is_open,
            "available": available,
            "availability_reason": avail_reason,
            "eta_minutes": eta_min,
            "eta_approximate": eta_approx,
        }
        if not for_llm:
            entry["description"] = r.description
        items.append(entry)

    total = len(items)
    page = max(1, page)
    page_size = max(1, min(page_size, 50))
    start = (page - 1) * page_size
    return {
        "city": target_city,
        "page": page,
        "page_size": page_size,
        "total": total,
        "restaurants": items[start : start + page_size],
    }


def get_restaurant(
    db: Session,
    user: User,
    restaurant_id: str,
    *,
    for_llm: bool = False,
) -> dict[str, Any]:
    r = db.get(Restaurant, restaurant_id.strip().upper())
    if r is None:
        raise AppError(
            code="RESTAURANT_NOT_FOUND",
            message=f"Restaurant '{restaurant_id}' was not found.",
            hint="Use search_restaurants to find valid restaurant IDs (e.g. R001).",
            status_code=404,
        )
    available, avail_reason = check_restaurant_available(is_open=r.is_open, open_hours=r.open_hours)
    default_addr = get_default_address(db, user.id)
    user_lat = default_addr.lat if default_addr and default_addr.city == r.city else None
    user_lng = default_addr.lng if default_addr and default_addr.city == r.city else None
    city_avg_lat, city_avg_lng = get_city_average_coords(db, r.city)
    eta_min, eta_approx = calculate_eta_minutes(
        max_prep_minutes=20,
        restaurant_lat=r.lat,
        restaurant_lng=r.lng,
        user_lat=user_lat,
        user_lng=user_lng,
        city_avg_lat=city_avg_lat,
        city_avg_lng=city_avg_lng,
    )
    payload: dict[str, Any] = {
        "id": r.id,
        "name": r.name,
        "city": r.city,
        "cuisine": r.cuisine,
        "rating": r.rating,
        "price_band": r.price_band,
        "open_hours": r.open_hours,
        "is_open": r.is_open,
        "available": available,
        "availability_reason": avail_reason,
        "eta_minutes": eta_min,
        "eta_approximate": eta_approx,
    }
    if not for_llm:
        payload["description"] = r.description
    return payload


def get_menu(
    db: Session,
    user: User,
    restaurant_id: str,
    *,
    conversation_diet: str | None = None,
    conversation_allergens: list[str] | None = None,
    for_llm: bool = False,
) -> dict[str, Any]:
    r = db.get(Restaurant, restaurant_id.strip().upper())
    if r is None:
        raise AppError(
            code="RESTAURANT_NOT_FOUND",
            message=f"Restaurant '{restaurant_id}' was not found.",
            hint="Use search_restaurants to find valid restaurant IDs (e.g. R001).",
            status_code=404,
        )
    _, active_diet, blocked_allergens = get_user_safety_context(
        db,
        user,
        conversation_diet=conversation_diet,
        conversation_allergens=conversation_allergens,
    )
    available, avail_reason = check_restaurant_available(is_open=r.is_open, open_hours=r.open_hours)
    dishes = db.execute(
        select(Dish).where(Dish.restaurant_id == r.id).order_by(Dish.id.asc())
    ).scalars().all()

    default_addr = get_default_address(db, user.id)
    user_lat = default_addr.lat if default_addr and default_addr.city == r.city else None
    user_lng = default_addr.lng if default_addr and default_addr.city == r.city else None
    city_avg_lat, city_avg_lng = get_city_average_coords(db, r.city)

    dish_items = []
    for d in dishes:
        eta_min, eta_approx = calculate_eta_minutes(
            max_prep_minutes=d.prep_minutes,
            restaurant_lat=r.lat,
            restaurant_lng=r.lng,
            user_lat=user_lat,
            user_lng=user_lng,
            city_avg_lat=city_avg_lat,
            city_avg_lng=city_avg_lng,
        )
        dish_items.append(
            serialize_dish(
                d,
                restaurant_cuisine=r.cuisine,
                active_diet=active_diet,
                blocked_allergens=blocked_allergens,
                eta_minutes=eta_min,
                eta_approximate=eta_approx,
            )
        )

    rest_info: dict[str, Any] = {
        "id": r.id,
        "name": r.name,
        "city": r.city,
        "cuisine": r.cuisine,
        "rating": r.rating,
        "price_band": r.price_band,
        "open_hours": r.open_hours,
        "is_open": r.is_open,
        "available": available,
        "availability_reason": avail_reason,
    }
    if not for_llm:
        rest_info["description"] = r.description

    notes: list[str] = []
    if "fish" in blocked_allergens:
        notes.append(FISH_DATA_NOTE)

    return {
        "restaurant": rest_info,
        "applied_diet": active_diet,
        "excluded_allergens": blocked_allergens,
        "dishes": dish_items,
        "safety_notes": notes,
    }


def get_dish(
    db: Session,
    user: User,
    dish_id: str,
    *,
    conversation_diet: str | None = None,
    conversation_allergens: list[str] | None = None,
) -> dict[str, Any]:
    dish = db.get(Dish, dish_id.strip().upper())
    if dish is None:
        raise AppError(
            code="DISH_NOT_FOUND",
            message=f"Dish '{dish_id}' was not found.",
            hint="Use get_menu to browse valid dish IDs.",
            status_code=404,
        )
    r = db.get(Restaurant, dish.restaurant_id)
    _, active_diet, blocked_allergens = get_user_safety_context(
        db,
        user,
        conversation_diet=conversation_diet,
        conversation_allergens=conversation_allergens,
    )
    payload = serialize_dish(
        dish,
        restaurant_cuisine=r.cuisine,
        active_diet=active_diet,
        blocked_allergens=blocked_allergens,
    )
    payload["restaurant_name"] = r.name
    payload["restaurant_city"] = r.city
    payload["restaurant_cuisine"] = r.cuisine
    payload["restaurant_is_open"] = r.is_open
    return payload
