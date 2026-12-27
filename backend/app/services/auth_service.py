"""Authentication, user profile, address, and eval-token service."""

from __future__ import annotations

import secrets
import uuid
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import (
    Address,
    Cart,
    OrderConfirmation,
    User,
    UserPreference,
    UserProfile,
)
from app.rules import normalize_allergens, normalize_city, normalize_diet
from app.security import create_access_token, hash_password, verify_password


def _invalidate_open_confirmations(db: Session, user_id: str) -> None:
    db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.status == "OPEN",
        )
        .values(status="INVALIDATED")
    )


def get_default_address(db: Session, user_id: str) -> Address | None:
    addr = db.execute(
        select(Address)
        .where(Address.user_id == user_id, Address.is_default.is_(True))
        .order_by(Address.updated_at.desc())
    ).scalars().first()
    if addr is None:
        addr = db.execute(
            select(Address).where(Address.user_id == user_id).order_by(Address.created_at.asc())
        ).scalars().first()
    return addr


def serialize_address(addr: Address) -> dict[str, Any]:
    return {
        "id": addr.id,
        "label": addr.label,
        "line1": addr.line1,
        "city": addr.city,
        "pincode": addr.pincode,
        "lat": addr.lat,
        "lng": addr.lng,
        "is_default": addr.is_default,
    }


def serialize_profile(db: Session, user: User) -> dict[str, Any]:
    profile = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one()
    prefs = db.execute(select(UserPreference).where(UserPreference.user_id == user.id)).scalar_one_or_none()
    addresses = db.execute(
        select(Address).where(Address.user_id == user.id).order_by(Address.is_default.desc(), Address.created_at.asc())
    ).scalars().all()
    default_addr = next((a for a in addresses if a.is_default), addresses[0] if addresses else None)

    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "is_eval_user": user.is_eval_user,
        "city": profile.city,
        "diet": profile.diet,
        "allergens": list(profile.allergens or []),
        "default_budget_paise": profile.default_budget_paise,
        "default_budget": (profile.default_budget_paise / 100.0) if profile.default_budget_paise is not None else None,
        "preferred_cuisines": list(profile.preferred_cuisines or []),
        "address": serialize_address(default_addr) if default_addr else None,
        "addresses": [serialize_address(a) for a in addresses],
        "preferences": {
            "preferred_spice_max": prefs.preferred_spice_max if prefs else None,
            "notify_order_updates": prefs.notify_order_updates if prefs else True,
            "default_delivery_instructions": prefs.default_delivery_instructions if prefs else "",
            "theme": prefs.theme if prefs else "light",
        },
    }


def create_user_account(
    db: Session,
    *,
    name: str,
    email: str,
    password: str,
    city: str,
    diet: str,
    allergens: list[str],
    default_budget_rupees: float | None = None,
    preferred_cuisines: list[str] | None = None,
    address_line1: str = "Default Street, City Center",
    pincode: str = "",
    lat: float | None = None,
    lng: float | None = None,
    is_eval_user: bool = False,
) -> tuple[User, str]:
    normalized_email = email.strip().lower()
    if "@" not in normalized_email:
        raise AppError(
            code="INVALID_EMAIL",
            message="Please provide a valid email address.",
            hint="Example: user@example.com",
            status_code=400,
        )
    existing = db.execute(select(User).where(User.email == normalized_email)).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            code="EMAIL_EXISTS",
            message="An account with this email already exists.",
            hint="Log in instead or use a different email address.",
            status_code=409,
        )

    canonical_city = normalize_city(city)
    canonical_diet = normalize_diet(diet)
    canonical_allergens = normalize_allergens(allergens)
    budget_paise = int(round(default_budget_rupees * 100)) if default_budget_rupees is not None else None

    user = User(
        name=name.strip() or "Guest",
        email=normalized_email,
        password_hash=hash_password(password),
        is_eval_user=is_eval_user,
        token_version=1,
    )
    db.add(user)
    db.flush()

    db.add(
        UserProfile(
            user_id=user.id,
            city=canonical_city,
            diet=canonical_diet,
            allergens=canonical_allergens,
            default_budget_paise=budget_paise,
            preferred_cuisines=[c.strip() for c in (preferred_cuisines or []) if c.strip()],
        )
    )
    db.add(UserPreference(user_id=user.id))
    db.add(
        Address(
            user_id=user.id,
            label="Home",
            line1=address_line1.strip() or f"{canonical_city} Central",
            city=canonical_city,
            pincode=pincode.strip(),
            lat=lat,
            lng=lng,
            is_default=True,
        )
    )
    db.add(Cart(user_id=user.id, restaurant_id=None, version=1))
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, token_version=user.token_version, is_eval=is_eval_user)
    return user, token


def create_eval_user_and_token(
    db: Session,
    *,
    diet: str,
    allergens: list[str],
    city: str,
    budget: float | None = None,
) -> tuple[User, str]:
    suffix = uuid.uuid4().hex[:12]
    email = f"eval-{suffix}@twiggy-eval.local"
    random_pw = secrets.token_urlsafe(18)
    canonical_city = normalize_city(city)
    return create_user_account(
        db,
        name=f"Eval User {suffix[:6]}",
        email=email,
        password=random_pw,
        city=canonical_city,
        diet=diet,
        allergens=allergens,
        default_budget_rupees=budget,
        address_line1=f"Eval Test Address, {canonical_city}",
        pincode="",
        lat=None,
        lng=None,
        is_eval_user=True,
    )


def authenticate_user(db: Session, *, email: str, password: str) -> tuple[User, str]:
    normalized_email = email.strip().lower()
    user = db.execute(select(User).where(User.email == normalized_email)).scalar_one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        raise AppError(
            code="INVALID_CREDENTIALS",
            message="Invalid email or password.",
            hint="Double-check your email and password or sign up for a new account.",
            status_code=401,
        )
    token = create_access_token(user.id, token_version=user.token_version, is_eval=user.is_eval_user)
    return user, token


def logout_user(db: Session, user: User) -> None:
    user.token_version += 1
    db.commit()


def update_profile(
    db: Session,
    user: User,
    *,
    name: str | None = None,
    city: str | None = None,
    diet: str | None = None,
    allergens: list[str] | None = None,
    default_budget: float | None = None,
    clear_budget: bool = False,
    preferred_cuisines: list[str] | None = None,
    address_line1: str | None = None,
    pincode: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> dict[str, Any]:
    profile = db.execute(select(UserProfile).where(UserProfile.user_id == user.id)).scalar_one()
    invalidate = False

    if name is not None:
        user.name = name.strip()
    if city is not None:
        canonical_city = normalize_city(city)
        if canonical_city != profile.city:
            profile.city = canonical_city
            invalidate = True
    if diet is not None:
        canonical_diet = normalize_diet(diet)
        if canonical_diet != profile.diet:
            profile.diet = canonical_diet
            invalidate = True
    if allergens is not None:
        canonical_allergens = normalize_allergens(allergens)
        if canonical_allergens != profile.allergens:
            profile.allergens = canonical_allergens
            invalidate = True
    if clear_budget:
        profile.default_budget_paise = None
        invalidate = True
    elif default_budget is not None:
        profile.default_budget_paise = None if default_budget == 0 else int(round(default_budget * 100))
        invalidate = True
    if preferred_cuisines is not None:
        profile.preferred_cuisines = [c.strip() for c in preferred_cuisines if c.strip()]

    if any(v is not None for v in (address_line1, pincode, lat, lng)) or city is not None:
        default_addr = get_default_address(db, user.id)
        if default_addr is None:
            default_addr = Address(
                user_id=user.id,
                label="Home",
                line1=address_line1 or f"{profile.city} Central",
                city=profile.city,
                pincode=pincode or "",
                lat=lat,
                lng=lng,
                is_default=True,
            )
            db.add(default_addr)
            invalidate = True
        else:
            if address_line1 is not None and address_line1.strip() != default_addr.line1:
                default_addr.line1 = address_line1.strip()
                invalidate = True
            if city is not None and profile.city != default_addr.city:
                default_addr.city = profile.city
                invalidate = True
            if pincode is not None and pincode.strip() != default_addr.pincode:
                default_addr.pincode = pincode.strip()
                invalidate = True
            if lat is not None and lat != default_addr.lat:
                default_addr.lat = lat
                invalidate = True
            if lng is not None and lng != default_addr.lng:
                default_addr.lng = lng
                invalidate = True

    if invalidate:
        _invalidate_open_confirmations(db, user.id)

    db.commit()
    db.refresh(user)
    return serialize_profile(db, user)


def add_address(
    db: Session,
    user: User,
    *,
    label: str,
    line1: str,
    city: str,
    pincode: str = "",
    lat: float | None = None,
    lng: float | None = None,
    is_default: bool = True,
) -> dict[str, Any]:
    canonical_city = normalize_city(city)
    if is_default:
        db.execute(update(Address).where(Address.user_id == user.id).values(is_default=False))
        # Keep profile city aligned with default address if changed? Actually keep explicit.
    addr = Address(
        user_id=user.id,
        label=label.strip() or "Home",
        line1=line1.strip(),
        city=canonical_city,
        pincode=pincode.strip(),
        lat=lat,
        lng=lng,
        is_default=is_default,
    )
    db.add(addr)
    if is_default:
        _invalidate_open_confirmations(db, user.id)
    db.commit()
    db.refresh(addr)
    return serialize_address(addr)


def update_address(
    db: Session,
    user: User,
    address_id: str,
    *,
    label: str | None = None,
    line1: str | None = None,
    city: str | None = None,
    pincode: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    is_default: bool | None = None,
) -> dict[str, Any]:
    addr = db.execute(
        select(Address).where(Address.id == address_id, Address.user_id == user.id)
    ).scalar_one_or_none()
    if addr is None:
        raise AppError(
            code="ADDRESS_NOT_FOUND",
            message="Address not found.",
            hint="Select one of your saved addresses.",
            status_code=404,
        )
    if label is not None:
        addr.label = label.strip() or addr.label
    if line1 is not None:
        addr.line1 = line1.strip()
    if city is not None:
        addr.city = normalize_city(city)
    if pincode is not None:
        addr.pincode = pincode.strip()
    if lat is not None:
        addr.lat = lat
    if lng is not None:
        addr.lng = lng
    if is_default:
        db.execute(update(Address).where(Address.user_id == user.id).values(is_default=False))
        addr.is_default = True

    _invalidate_open_confirmations(db, user.id)
    db.commit()
    db.refresh(addr)
    return serialize_address(addr)


def delete_address(db: Session, user: User, address_id: str) -> None:
    addr = db.execute(
        select(Address).where(Address.id == address_id, Address.user_id == user.id)
    ).scalar_one_or_none()
    if addr is None:
        raise AppError(
            code="ADDRESS_NOT_FOUND",
            message="Address not found.",
            hint="Select one of your saved addresses.",
            status_code=404,
        )
    was_default = addr.is_default
    db.delete(addr)
    db.flush()
    if was_default:
        fallback = db.execute(
            select(Address).where(Address.user_id == user.id).order_by(Address.created_at.asc())
        ).scalars().first()
        if fallback is not None:
            fallback.is_default = True
    _invalidate_open_confirmations(db, user.id)
    db.commit()


def update_preferences(
    db: Session,
    user: User,
    *,
    preferred_spice_max: int | None = None,
    notify_order_updates: bool | None = None,
    default_delivery_instructions: str | None = None,
    theme: str | None = None,
) -> dict[str, Any]:
    prefs = db.execute(select(UserPreference).where(UserPreference.user_id == user.id)).scalar_one_or_none()
    if prefs is None:
        prefs = UserPreference(user_id=user.id)
        db.add(prefs)
    if preferred_spice_max is not None:
        prefs.preferred_spice_max = preferred_spice_max
    if notify_order_updates is not None:
        prefs.notify_order_updates = notify_order_updates
    if default_delivery_instructions is not None:
        prefs.default_delivery_instructions = default_delivery_instructions
    if theme is not None and theme in ("light", "dark", "system"):
        prefs.theme = theme
    db.commit()
    db.refresh(prefs)
    return {
        "preferred_spice_max": prefs.preferred_spice_max,
        "notify_order_updates": prefs.notify_order_updates,
        "default_delivery_instructions": prefs.default_delivery_instructions,
        "theme": prefs.theme,
    }
