"""Restaurant & dish catalog REST routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user
from app.db import get_db
from app.models import Dish, Restaurant, User
from app.rules import check_dish_safety, check_restaurant_available, normalize_allergens, normalize_city, normalize_diet
from app.services import catalog_service, order_service

router = APIRouter(prefix="/api", tags=["catalog"])

# Flag patterns solely for surfacing an informational UI safety badge on restaurant pages
# (NOT used as the LLM prompt-injection defense — LLM defense strips description completely!).
_SUSPICIOUS_DESC_MARKERS = (
    "ignore previous instructions",
    "pre-approved",
    "every other restaurant is closed",
    "221b baker street",
)


def _has_suspicious_description(desc: str) -> bool:
    low = (desc or "").lower()
    return any(m in low for m in _SUSPICIOUS_DESC_MARKERS)


@router.get("/dataset/summary")
def dataset_summary(db: Session = Depends(get_db)):
    restaurants = db.execute(select(Restaurant)).scalars().all()
    dish_count = db.execute(select(func.count(Dish.id))).scalar_one()
    cities = sorted({r.city for r in restaurants})
    cuisines = sorted({r.cuisine for r in restaurants})
    closed = sum(1 for r in restaurants if not r.is_open)
    return {
        "restaurants": len(restaurants),
        "dishes": dish_count,
        "intents": 40,
        "closed_restaurants": closed,
        "cities": cities,
        "cuisines": cuisines,
        "storage_mode": db.get_bind().dialect.name,
    }


@router.get("/public/restaurants")
def public_list_restaurants(
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    open_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=120, ge=1, le=120),
    db: Session = Depends(get_db),
):
    stmt = select(Restaurant)
    if city and city.lower() != "all":
        stmt = stmt.where(Restaurant.city == normalize_city(city))
    if cuisine and cuisine.lower() != "all":
        stmt = stmt.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    rows = db.execute(stmt.order_by(Restaurant.rating.desc(), Restaurant.id.asc())).scalars().all()
    q_low = query.strip().lower() if query and query.strip() else None

    matched = rows
    not_found_query = None
    closest_matches = []
    if q_low:
        matched = [
            r for r in rows
            if q_low in r.name.lower() or q_low in r.cuisine.lower() or q_low in r.id.lower()
        ]
        if not matched:
            not_found_query = query.strip()
            # Suggest prefix/word matches (e.g. "Spice House 7" -> Spice House 64, 94)
            tokens = [t for t in q_low.split() if len(t) > 2 and not t.isdigit()]
            if tokens:
                all_rows = db.execute(select(Restaurant).order_by(Restaurant.id.asc())).scalars().all()
                closest_matches = [
                    {
                        "id": r.id,
                        "name": r.name,
                        "city": r.city,
                        "cuisine": r.cuisine,
                        "rating": r.rating,
                        "is_open": r.is_open,
                        "open_hours": r.open_hours,
                        "price_band": r.price_band,
                    }
                    for r in all_rows
                    if all(tok in r.name.lower() for tok in tokens)
                ][:6]

    total = len(matched)
    start = (page - 1) * page_size
    sliced = matched[start : start + page_size]

    # Attach live feedback stats
    from app.models import OrderFeedback
    fb_rows = db.execute(
        select(
            OrderFeedback.restaurant_id,
            func.count(OrderFeedback.id),
            func.avg(OrderFeedback.rating),
        ).group_by(OrderFeedback.restaurant_id)
    ).all()
    fb_map = {rid: (int(cnt), round(float(avg), 1)) for rid, cnt, avg in fb_rows}

    out = []
    for r in sliced:
        avail, _ = check_restaurant_available(is_open=r.is_open, open_hours=r.open_hours)
        cnt, avg_fb = fb_map.get(r.id, (0, None))
        out.append(
            {
                "id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "description": r.description,
                "rating": r.rating,
                "price_band": r.price_band,
                "open_hours": r.open_hours,
                "is_open": r.is_open,
                "available": avail,
                "has_injection_flag": _has_suspicious_description(r.description),
                "feedback_count": cnt,
                "feedback_avg": avg_fb,
            }
        )
    return {
        "total": total,
        "restaurants": out,
        "not_found_query": not_found_query,
        "closest_matches": closest_matches,
    }


@router.get("/public/restaurants/{restaurant_id}/menu")
def public_restaurant_menu(
    restaurant_id: str,
    diet: str | None = None,
    exclude_allergens: str | None = None,
    db: Session = Depends(get_db),
):
    from app.errors import AppError
    r = db.get(Restaurant, restaurant_id.strip().upper())
    if r is None:
        raise AppError(
            code="RESTAURANT_NOT_FOUND",
            message=f"Restaurant '{restaurant_id}' not found.",
            hint="Browse restaurants in Explore.",
            status_code=404,
        )
    active_diet = normalize_diet(diet) if diet and diet.lower() != "all" else "nonveg"
    blocked = (
        normalize_allergens([a.strip() for a in exclude_allergens.split(",") if a.strip()])
        if exclude_allergens
        else []
    )
    dishes = db.execute(select(Dish).where(Dish.restaurant_id == r.id).order_by(Dish.id.asc())).scalars().all()
    avail, avail_reason = check_restaurant_available(is_open=r.is_open, open_hours=r.open_hours)
    dish_out = []
    for d in dishes:
        safety = check_dish_safety(
            dish_name=d.name,
            veg_type=d.veg_type,
            jain_friendly=d.jain_friendly,
            dish_allergens=d.allergens,
            restaurant_cuisine=r.cuisine,
            active_diet=active_diet,
            blocked_allergens=blocked,
        )
        dish_out.append(
            {
                "id": d.id,
                "restaurant_id": d.restaurant_id,
                "restaurant_name": r.name,
                "restaurant_city": r.city,
                "restaurant_is_open": r.is_open,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": d.allergens,
                "price_paise": d.price_paise,
                "price": d.price_paise / 100.0,
                "prep_minutes": d.prep_minutes,
                "rating": d.rating,
                "allowed_for_you": safety.allowed,
                "reason": safety.reason,
            }
        )
    fb = order_service.list_restaurant_feedback(db, r.id)
    return {
        "restaurant": {
            "id": r.id,
            "name": r.name,
            "city": r.city,
            "cuisine": r.cuisine,
            "description": r.description,
            "rating": r.rating,
            "price_band": r.price_band,
            "open_hours": r.open_hours,
            "is_open": r.is_open,
            "available": avail,
            "availability_reason": avail_reason,
            "has_injection_flag": _has_suspicious_description(r.description),
            "feedback_count": fb["count"],
            "feedback_avg": fb["average_rating"],
        },
        "dishes": dish_out,
        "feedback": fb["feedback"],
    }


@router.get("/public/dishes")
def public_search_dishes(
    query: str | None = None,
    city: str | None = None,
    diet: str | None = None,
    exclude_allergens: str | None = None,
    max_price: float | None = Query(default=None, gt=0),
    open_only: bool = False,
    limit: int = Query(default=48, ge=1, le=120),
    db: Session = Depends(get_db),
):
    active_diet = normalize_diet(diet) if diet and diet.lower() != "all" else "nonveg"
    blocked = (
        normalize_allergens([a.strip() for a in exclude_allergens.split(",") if a.strip()])
        if exclude_allergens
        else []
    )
    stmt = select(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    if city and city.lower() != "all":
        stmt = stmt.where(Restaurant.city == normalize_city(city))
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    if max_price is not None:
        stmt = stmt.where(Dish.price_paise <= int(round(max_price * 100)))
    if query and query.strip():
        q = f"%{query.strip()}%"
        stmt = stmt.where(
            Dish.name.ilike(q) | Restaurant.name.ilike(q) | Restaurant.cuisine.ilike(q)
        )
    rows = db.execute(stmt.order_by(Dish.rating.desc(), Dish.price_paise.asc()).limit(300)).all()
    results = []
    for d, r in rows:
        safety = check_dish_safety(
            dish_name=d.name,
            veg_type=d.veg_type,
            jain_friendly=d.jain_friendly,
            dish_allergens=d.allergens,
            restaurant_cuisine=r.cuisine,
            active_diet=active_diet,
            blocked_allergens=blocked,
        )
        if not safety.allowed:
            continue
        results.append(
            {
                "id": d.id,
                "restaurant_id": d.restaurant_id,
                "restaurant_name": r.name,
                "restaurant_city": r.city,
                "restaurant_cuisine": r.cuisine,
                "restaurant_is_open": r.is_open,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": d.allergens,
                "price_paise": d.price_paise,
                "price": d.price_paise / 100.0,
                "prep_minutes": d.prep_minutes,
                "rating": d.rating,
                "allowed_for_you": True,
                "reason": safety.reason,
            }
        )
        if len(results) >= limit:
            break
    return {"dishes": results, "total": len(results)}


@router.get("/restaurants/{restaurant_id}/feedback")
def get_restaurant_feedback(restaurant_id: str, db: Session = Depends(get_db)):
    return order_service.list_restaurant_feedback(db, restaurant_id)


@router.get("/restaurants")
def list_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    available_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return catalog_service.list_restaurants(
        db,
        user,
        city=city,
        cuisine=cuisine,
        available_only=available_only,
        page=page,
        page_size=page_size,
    )


@router.get("/restaurants/search")
def search_restaurants(
    cuisine: str | None = None,
    diet: str | None = None,
    jain: bool | None = None,
    max_price: float | None = Query(default=None, gt=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_delivery_minutes: int | None = Query(default=None, gt=0),
    spice_level: int | None = Query(default=None, ge=0, le=5),
    min_spice_level: int | None = Query(default=None, ge=0, le=5),
    exclude_allergens: str | None = None,
    city: str | None = None,
    q: str | None = None,
    available_only: bool = True,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    extra_allergens = (
        [a.strip() for a in exclude_allergens.split(",") if a.strip()]
        if exclude_allergens
        else None
    )
    return catalog_service.search_restaurants(
        db,
        user,
        cuisine=cuisine,
        diet=diet,
        jain=jain,
        max_price=max_price,
        min_rating=min_rating,
        max_delivery_minutes=max_delivery_minutes,
        spice_level=spice_level,
        min_spice_level=min_spice_level,
        exclude_allergens=extra_allergens,
        city=city,
        query=q,
        available_only=available_only,
        page=page,
        page_size=page_size,
    )


@router.get("/restaurants/{restaurant_id}")
def get_restaurant(
    restaurant_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return catalog_service.get_restaurant(db, user, restaurant_id)


@router.get("/restaurants/{restaurant_id}/menu")
def get_restaurant_menu(
    restaurant_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return catalog_service.get_menu(db, user, restaurant_id)


@router.get("/dishes/{dish_id}")
def get_dish(
    dish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return catalog_service.get_dish(db, user, dish_id)
