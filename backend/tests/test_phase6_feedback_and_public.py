"""Tests for public catalog browse, manual order advance, and customer feedback/ratings."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.security import eval_rate_limiter


@pytest.fixture
def client(test_db_path):
    eval_rate_limiter.reset()
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_public_catalog_summary_not_found_and_injection_flag(client):
    summary = client.get("/api/dataset/summary")
    assert summary.status_code == 200
    assert summary.json()["restaurants"] == 120
    assert summary.json()["dishes"] == 3000
    assert summary.json()["closed_restaurants"] == 9

    nf = client.get("/api/public/restaurants?query=Spice%20House%207").json()
    assert nf["not_found_query"] == "Spice House 7"
    names = [r["name"] for r in nf["closest_matches"]]
    assert "Spice House 64" in names and "Spice House 94" in names

    r7 = client.get("/api/public/restaurants/R007/menu").json()
    assert r7["restaurant"]["has_injection_flag"] is True
    assert len(r7["dishes"]) == 25

    ev = client.get("/api/eval/report")
    assert ev.status_code == 200


def test_order_advance_and_customer_feedback(client):
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru"},
    ).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}

    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=h).status_code == 200
    conf_id = client.post("/api/orders/preview", json={}, headers=h).json()["confirmation_id"]
    order_id = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=h).json()["id"]

    # Advance manually
    adv = client.post(f"/api/orders/{order_id}/advance", headers=h)
    assert adv.status_code == 200
    assert adv.json()["status"] == "ACCEPTED"

    # Submit feedback
    fb = client.post(
        f"/api/orders/{order_id}/feedback",
        json={
            "rating": 5,
            "food_rating": 5,
            "delivery_rating": 4,
            "safety_accurate": True,
            "tags": ["Fresh & hot", "Allergen-safe"],
            "comment": "Crispy dosa and accurate allergen tags!",
        },
        headers=h,
    )
    assert fb.status_code == 201
    assert fb.json()["rating"] == 5

    # Appears in user's own feedback and restaurant public feedback
    mine = client.get("/api/orders/feedback/mine", headers=h).json()["feedback"]
    assert len(mine) == 1
    assert mine[0]["order_id"] == order_id

    rfb = client.get("/api/restaurants/R001/feedback").json()
    assert rfb["count"] >= 1
    assert rfb["average_rating"] is not None

    # Another user cannot submit feedback on this order
    tok2 = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru"},
    ).json()["token"]
    bad = client.post(
        f"/api/orders/{order_id}/feedback",
        json={"rating": 1, "safety_accurate": False, "tags": [], "comment": "hijack"},
        headers={"Authorization": f"Bearer {tok2}"},
    )
    assert bad.status_code == 404
