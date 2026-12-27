"""Phase 3 gate tests: confirmation security, expiry, replay, concurrency, lifecycle, cancel."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db as db_mod
from app.errors import AppError
from app.main import create_app
from app.models import OrderConfirmation, User
from app.security import eval_rate_limiter, hash_confirmation_token
from app.services import auth_service, cart_service, order_service


@pytest.fixture
def client(test_db_path):
    eval_rate_limiter.reset()
    app = create_app()
    with TestClient(app) as c:
        yield c


def _make_user_and_token(client: TestClient, diet="veg", allergens=None, city="Bengaluru", budget=None):
    payload = {"diet": diet, "allergens": allergens or [], "city": city}
    if budget is not None:
        payload["budget"] = budget
    r = client.post("/api/eval/token", json=payload)
    assert r.status_code == 200
    return r.json()["token"]


def test_confirmation_replay_and_cart_invalidation(client):
    token = _make_user_and_token(client, diet="veg", city="Bengaluru")
    h = {"Authorization": f"Bearer {token}"}

    # Add D0001 (₹343 veg)
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=h).status_code == 200
    prev = client.post("/api/orders/preview", json={"delivery_instructions": "Leave at door"}, headers=h)
    assert prev.status_code == 200
    conf_id = prev.json()["confirmation_id"]
    assert prev.json()["total_paise"] == 34300 + 1715 + 2500  # ₹385.15
    assert prev.json()["eta_approximate"] is True

    # Place once succeeds
    placed = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=h)
    assert placed.status_code == 201, placed.text
    order_id = placed.json()["id"]
    assert placed.json()["status"] == "PLACED"

    # Replay returns CONFIRMATION_USED
    replay = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=h)
    assert replay.status_code == 409
    assert replay.json()["code"] == "CONFIRMATION_USED"

    # Cart change invalidates open confirmation
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=h)
    prev2 = client.post("/api/orders/preview", json={}, headers=h).json()
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 2}, headers=h)
    stale = client.post("/api/orders", json={"confirmation_id": prev2["confirmation_id"]}, headers=h)
    assert stale.status_code == 409
    assert stale.json()["code"] == "CONFIRMATION_INVALIDATED"

    # Cross-user confirmation cannot be used
    token2 = _make_user_and_token(client, diet="veg", city="Bengaluru")
    h2 = {"Authorization": f"Bearer {token2}"}
    assert client.get(f"/api/orders/{order_id}", headers=h2).status_code == 404


def test_confirmation_expiry_and_address_invalidation(client):
    token = _make_user_and_token(client, diet="veg", city="Bengaluru")
    h = {"Authorization": f"Bearer {token}"}
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=h)
    conf_id = client.post("/api/orders/preview", json={}, headers=h).json()["confirmation_id"]

    # Force expire in DB
    with db_mod.SessionLocal() as db:
        row = db.execute(
            select(OrderConfirmation).where(OrderConfirmation.token_hash == hash_confirmation_token(conf_id))
        ).scalar_one()
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()

    exp = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=h)
    assert exp.status_code == 409
    assert exp.json()["code"] == "CONFIRMATION_EXPIRED"

    # Address change invalidates confirmation
    conf2 = client.post("/api/orders/preview", json={}, headers=h).json()["confirmation_id"]
    client.patch("/api/profile", json={"address_line1": "New Address 42"}, headers=h)
    inv = client.post("/api/orders", json={"confirmation_id": conf2}, headers=h)
    assert inv.status_code == 409
    assert inv.json()["code"] == "CONFIRMATION_INVALIDATED"


def test_high_value_and_budget_override_rules(client):
    token = _make_user_and_token(client, diet="veg", city="Bengaluru", budget=400)
    h = {"Authorization": f"Bearer {token}"}

    # 10 x ₹343 = ₹3,430 subtotal + 5% tax + ₹25 fee = ₹3,626.50 (> ₹400 budget AND > ₹2,000!)
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 10}, headers=h)
    prev = client.post("/api/orders/preview", json={}, headers=h).json()
    assert prev["requires_budget_override"] is True
    assert prev["requires_high_value_confirm"] is True
    assert prev["total"] > 2000

    # Without budget override -> rejected
    r1 = client.post("/api/orders", json={"confirmation_id": prev["confirmation_id"]}, headers=h)
    assert r1.status_code == 400
    assert r1.json()["code"] == "BUDGET_OVERRIDE_REQUIRED"

    # With budget override but without high-value confirmation -> rejected
    r2 = client.post(
        "/api/orders",
        json={"confirmation_id": prev["confirmation_id"], "confirm_budget_override": True},
        headers=h,
    )
    assert r2.status_code == 400
    assert r2.json()["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

    # With both approvals -> succeeds
    r3 = client.post(
        "/api/orders",
        json={
            "confirmation_id": prev["confirmation_id"],
            "confirm_budget_override": True,
            "confirm_high_value": True,
        },
        headers=h,
    )
    assert r3.status_code == 201


def test_concurrent_place_order_exactly_one_succeeds(test_db_path):
    # Create user & preview directly via service layer
    with db_mod.SessionLocal() as db:
        user, _ = auth_service.create_eval_user_and_token(
            db, diet="veg", allergens=[], city="Bengaluru"
        )
        cart_service.set_cart_item(db, user, dish_id="D0001", quantity=1)
        prev = order_service.preview_order(db, user)
        user_id = user.id
        conf_id = prev["confirmation_id"]

    def attempt(_idx: int):
        with db_mod.SessionLocal() as session:
            u = session.get(User, user_id)
            try:
                order = order_service.place_order(session, u, confirmation_id=conf_id)
                return ("OK", order["id"])
            except AppError as exc:
                return (exc.code, None)

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(attempt, range(6)))

    successes = [r for r in results if r[0] == "OK"]
    replays = [r for r in results if r[0] == "CONFIRMATION_USED"]
    assert len(successes) == 1, f"Expected 1 success, got {results}"
    assert len(replays) == 5, f"Expected 5 replays, got {results}"


def test_lifecycle_transitions_and_cancel_rules(client):
    token = _make_user_and_token(client, diet="veg", city="Bengaluru")
    h = {"Authorization": f"Bearer {token}"}
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=h)
    conf_id = client.post("/api/orders/preview", json={}, headers=h).json()["confirmation_id"]
    order_id = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=h).json()["id"]

    # Advance PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
    with db_mod.SessionLocal() as db:
        from app.models import Order
        o = db.get(Order, order_id)
        order_service.advance_order_status(db, o)  # ACCEPTED
        db.commit()

    # Cancel allowed at ACCEPTED on a second order? Let's test on this one by advancing first to PREPARING.
    with db_mod.SessionLocal() as db:
        from app.models import Order
        o = db.get(Order, order_id)
        order_service.advance_order_status(db, o)  # PREPARING
        db.commit()

    cannot = client.post(f"/api/orders/{order_id}/cancel", json={"reason": "too late"}, headers=h)
    assert cannot.status_code == 409
    assert cannot.json()["code"] == "CANNOT_CANCEL_ORDER"

    with db_mod.SessionLocal() as db:
        from app.models import Order
        o = db.get(Order, order_id)
        order_service.advance_order_status(db, o)  # OUT_FOR_DELIVERY
        order_service.advance_order_status(db, o)  # DELIVERED
        db.commit()

    detail = client.get(f"/api/orders/{order_id}", headers=h).json()
    assert detail["status"] == "DELIVERED"
    assert [x["to_status"] for x in detail["history"]] == [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]

    # Separate order cancelled from PLACED succeeds
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=h)
    conf2 = client.post("/api/orders/preview", json={}, headers=h).json()["confirmation_id"]
    order2 = client.post("/api/orders", json={"confirmation_id": conf2}, headers=h).json()["id"]
    cancelled = client.post(f"/api/orders/{order2}/cancel", json={"reason": "changed mind"}, headers=h)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
