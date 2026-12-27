"""Cart REST routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db import get_db
from app.models import User
from app.schemas import CartItemAddRequest, CartItemUpdateRequest
from app.services import cart_service

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("")
def get_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cart_service.serialize_cart(db, user)


@router.delete("")
def clear_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cart_service.clear_cart(db, user)


@router.post("/items")
def add_or_set_cart_item(
    payload: CartItemAddRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return cart_service.set_cart_item(db, user, dish_id=payload.dish_id, quantity=payload.quantity)


@router.patch("/items/{item_id}")
def update_cart_item(
    item_id: str,
    payload: CartItemUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return cart_service.update_cart_item_by_id(db, user, item_id=item_id, quantity=payload.quantity)


@router.delete("/items/{item_id}")
def delete_cart_item(
    item_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return cart_service.remove_cart_item_by_id(db, user, item_id=item_id)
