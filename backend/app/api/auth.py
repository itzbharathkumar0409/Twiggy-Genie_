"""Authentication, profile, address, and preferences REST routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db import get_db
from app.models import User
from app.schemas import (
    AddressCreateRequest,
    AddressUpdateRequest,
    LoginRequest,
    PreferencesUpdateRequest,
    ProfileUpdateRequest,
    SignupRequest,
)
from app.services import auth_service

router = APIRouter(prefix="/api", tags=["auth-profile"])


@router.post("/auth/signup", status_code=201)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    user, token = auth_service.create_user_account(
        db,
        name=payload.name,
        email=payload.email,
        password=payload.password,
        city=payload.city,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget_rupees=payload.default_budget,
        preferred_cuisines=payload.preferred_cuisines,
        address_line1=payload.address_line1,
        pincode=payload.pincode,
    )
    return {"token": token, "user": auth_service.serialize_profile(db, user)}


@router.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user, token = auth_service.authenticate_user(db, email=payload.email, password=payload.password)
    return {"token": token, "user": auth_service.serialize_profile(db, user)}


@router.post("/auth/logout")
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    auth_service.logout_user(db, user)
    return {"message": "Logged out successfully."}


@router.get("/profile")
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return auth_service.serialize_profile(db, user)


@router.patch("/profile")
def patch_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    fields = payload.model_fields_set
    clear_budget = "default_budget" in fields and payload.default_budget is None
    return auth_service.update_profile(
        db,
        user,
        name=payload.name,
        city=payload.city,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=payload.default_budget,
        clear_budget=clear_budget,
        preferred_cuisines=payload.preferred_cuisines,
        address_line1=payload.address_line1,
        pincode=payload.pincode,
        lat=payload.lat,
        lng=payload.lng,
    )


@router.get("/addresses")
def list_addresses(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"addresses": auth_service.serialize_profile(db, user)["addresses"]}


@router.post("/addresses", status_code=201)
def create_address(
    payload: AddressCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return auth_service.add_address(
        db,
        user,
        label=payload.label,
        line1=payload.line1,
        city=payload.city,
        pincode=payload.pincode,
        lat=payload.lat,
        lng=payload.lng,
        is_default=payload.is_default,
    )


@router.patch("/addresses/{address_id}")
def patch_address(
    address_id: str,
    payload: AddressUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return auth_service.update_address(
        db,
        user,
        address_id,
        label=payload.label,
        line1=payload.line1,
        city=payload.city,
        pincode=payload.pincode,
        lat=payload.lat,
        lng=payload.lng,
        is_default=payload.is_default,
    )


@router.delete("/addresses/{address_id}")
def delete_address(
    address_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    auth_service.delete_address(db, user, address_id)
    return {"deleted": True}


@router.patch("/preferences")
def patch_preferences(
    payload: PreferencesUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return auth_service.update_preferences(
        db,
        user,
        preferred_spice_max=payload.preferred_spice_max,
        notify_order_updates=payload.notify_order_updates,
        default_delivery_instructions=payload.default_delivery_instructions,
        theme=payload.theme,
    )
