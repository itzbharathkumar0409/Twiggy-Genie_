"""Order preview, place, list, detail, cancel, and live SSE status stream routes."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.api.deps import authenticate_token, get_current_user
from app.db import get_db
from app.models import User
from app.schemas import (
    ApproveConfirmationRequest,
    OrderCancelRequest,
    OrderFeedbackRequest,
    OrderPlaceRequest,
    OrderPreviewRequest,
)
from app.services import order_service
from app.services.order_simulator import order_event_bus

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview")
def preview_order(
    payload: OrderPreviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return order_service.preview_order(
        db,
        user,
        delivery_instructions=payload.delivery_instructions,
        budget_cap_rupees=payload.budget_cap,
        conversation_id=payload.conversation_id,
        source="REST",
    )


@router.post("/confirm-approval")
def approve_order_preview(
    payload: ApproveConfirmationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conf = order_service.approve_confirmation(
        db,
        user,
        raw_confirmation_id=payload.confirmation_id,
        approve_high_value=payload.approve_high_value,
        approve_budget_override=payload.approve_budget_override,
    )
    return {
        "approved": True,
        "user_approved_at": conf.user_approved_at.isoformat() if conf.user_approved_at else None,
        "high_value_approved": conf.user_high_value_approved_at is not None,
        "budget_override_approved": conf.user_budget_approved_at is not None,
    }


@router.post("", status_code=201)
def place_order(
    payload: OrderPlaceRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return order_service.place_order(
        db,
        user,
        confirmation_id=payload.confirmation_id,
        confirm_high_value=payload.confirm_high_value,
        confirm_budget_override=payload.confirm_budget_override,
        require_user_approval=False,
        source="REST",
    )


@router.get("")
def list_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"orders": order_service.list_orders(db, user)}


@router.get("/stream")
async def stream_order_updates(
    token: str = Query(..., description="Bearer token for SSE connection (EventSource cannot set headers)"),
    db: Session = Depends(get_db),
):
    user = authenticate_token(db, token)
    user_id = user.id
    queue = order_event_bus.subscribe(user_id)

    async def event_generator():
        try:
            yield {"event": "connected", "data": json.dumps({"user_id": user_id})}
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield {"event": "order_status", "data": json.dumps(event)}
                except TimeoutError:
                    yield {"event": "ping", "data": "{}"}
        finally:
            order_event_bus.unsubscribe(user_id, queue)

    return EventSourceResponse(event_generator())


@router.get("/feedback/mine")
def get_my_feedback(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"feedback": order_service.list_user_feedback(db, user)}


@router.get("/{order_id}")
def get_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return order_service.get_order(db, user, order_id)


@router.post("/{order_id}/advance")
def advance_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = order_service.advance_order_by_id(db, user, order_id)
    order_event_bus.publish(
        user.id,
        {
            "order_id": order["id"],
            "user_id": user.id,
            "to_status": order["status"],
            "timestamp": order["last_status_at"],
        },
    )
    return order


@router.post("/{order_id}/feedback", status_code=201)
def submit_feedback(
    order_id: str,
    payload: OrderFeedbackRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return order_service.submit_order_feedback(
        db,
        user,
        order_id,
        rating=payload.rating,
        food_rating=payload.food_rating,
        delivery_rating=payload.delivery_rating,
        safety_accurate=payload.safety_accurate,
        tags=payload.tags,
        comment=payload.comment,
    )


@router.post("/{order_id}/cancel")
def cancel_order(
    order_id: str,
    payload: OrderCancelRequest = OrderCancelRequest(),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return order_service.cancel_order(db, user, order_id, reason=payload.reason)
