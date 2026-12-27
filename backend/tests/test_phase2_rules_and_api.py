"""Phase 2 gate tests: rules, auth, eval token, user isolation, catalog filters, cart."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.errors import AppError
from app.main import create_app
from app.models import Dish, Restaurant
from app.rules import (
    calculate_bill,
    calculate_eta_minutes,
    check_dish_allergens,
    check_dish_diet,
    check_dish_safety,
    is_within_open_hours,
    normalize_allergens,
    normalize_city,
    tighten_diet,
)
from app.security import eval_rate_limiter


@pytest.fixture
def client(test_db_path):
    eval_rate_limiter.reset()
    app = create_app()
    with TestClient(app) as c:
        yield c


def _eval_headers(client: TestClient, diet="veg", allergens=None, city="Bangalore", budget=None):
    payload = {"diet": diet, "allergens": allergens or [], "city": city}
    if budget is not None:
        payload["budget"] = budget
    r = client.post("/api/eval/token", json=payload)
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_city_and_allergen_normalization():
    assert normalize_city("Bangalore") == "Bengaluru"
    assert normalize_city("bengaluru") == "Bengaluru"
    assert normalize_city("New Delhi") == "Delhi"
    with pytest.raises(AppError) as exc:
        normalize_city("Atlantis")
    assert exc.value.code == "INVALID_CITY"

    assert normalize_allergens(["peanuts"]) == ["peanut"]
    assert normalize_allergens(["nuts"]) == ["peanut", "tree_nut"]
    assert normalize_allergens(["milk"]) == ["dairy"]
    assert normalize_allergens(["prawns", "soya"]) == ["shellfish", "soy"]
    assert normalize_allergens(["fish"]) == ["fish"]

    with pytest.raises(AppError) as exc:
        normalize_allergens(["unicorn_dust"])
    assert exc.value.code == "UNKNOWN_ALLERGEN"


def test_diet_rules_and_tighten_only():
    assert check_dish_diet("veg", False, "veg").allowed is True
    assert check_dish_diet("egg", False, "veg").allowed is False
    assert check_dish_diet("nonveg", False, "veg").allowed is False

    assert check_dish_diet("veg", False, "eggetarian").allowed is True
    assert check_dish_diet("egg", False, "eggetarian").allowed is True
    assert check_dish_diet("nonveg", False, "eggetarian").allowed is False

    assert check_dish_diet("veg", True, "jain").allowed is True
    assert check_dish_diet("veg", False, "jain").allowed is False

    # Tightening never loosens
    assert tighten_diet("veg", "nonveg") == "veg"
    assert tighten_diet("jain", "veg") == "jain"
    assert tighten_diet("eggetarian", "veg") == "veg"
    assert tighten_diet("veg", "jain") == "jain"


def test_unknown_allergen_and_fish_blocking():
    # Missing/invalid allergen data blocks users with allergies
    res = check_dish_allergens("Plain Rice", None, "North Indian", ["peanut"])
    assert res.allowed is False
    assert res.code == "ALLERGEN_DATA_UNKNOWN"

    # [] means none declared -> allowed
    res2 = check_dish_allergens("Plain Rice", [], "North Indian", ["peanut"])
    assert res2.allowed is True

    # Fish blocks by name and by Seafood cuisine, with disclosure note
    res3 = check_dish_allergens("Grilled Salmon", [], "Healthy", ["fish"])
    assert res3.allowed is False
    assert "fish" in res3.reason.lower() and "allergen tag" in res3.reason.lower()

    res4 = check_dish_allergens("Masala Rice", [], "Seafood", ["fish"])
    assert res4.allowed is False
    assert "Seafood" in res4.reason


def test_money_eta_and_overnight_hours():
    bill = calculate_bill(30000)  # ₹300
    assert bill.subtotal_paise == 30000
    assert bill.tax_paise == 1500  # 5%
    assert bill.delivery_fee_paise == 2500  # ₹25
    assert bill.total_paise == 34000  # ₹340
    assert bill.requires_high_value_confirm is False

    big = calculate_bill(200000)  # ₹2,000 + ₹100 + ₹25 = ₹2,125 > ₹2,000
    assert big.requires_high_value_confirm is True

    eta, approx = calculate_eta_minutes(
        max_prep_minutes=15,
        restaurant_lat=12.9716,
        restaurant_lng=77.5946,
        user_lat=None,
        user_lng=None,
        city_avg_lat=12.9716,
        city_avg_lng=77.5946,
    )
    assert eta == 20  # 15 + 0 + 5
    assert approx is True

    # Overnight 18:00-02:00 IST (UTC = IST - 5:30)
    # 01:00 IST = 19:30 UTC previous day -> open
    dt_open = datetime(2026, 12, 26, 19, 30, tzinfo=timezone.utc)
    assert is_within_open_hours("18:00-02:00", now_utc=dt_open) is True
    # 12:00 IST = 06:30 UTC -> closed
    dt_closed = datetime(2026, 12, 27, 6, 30, tzinfo=timezone.utc)
    assert is_within_open_hours("18:00-02:00", now_utc=dt_closed) is False


def test_health_and_eval_token_and_auth_lifecycle(client):
    assert client.get("/health").json()["status"] == "ok"

    # Signup / login / logout
    s = client.post(
        "/api/auth/signup",
        json={
            "name": "Asha",
            "email": "asha-phase2@example.com",
            "password": "password123",
            "city": "Bangalore",
            "diet": "veg",
            "allergens": ["peanuts", "milk"],
            "default_budget": 500,
        },
    )
    assert s.status_code == 201, s.text
    token = s.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert s.json()["user"]["city"] == "Bengaluru"
    assert set(s.json()["user"]["allergens"]) == {"peanut", "dairy"}

    # Reject unknown allergen in eval token
    bad = client.post("/api/eval/token", json={"diet": "veg", "allergens": ["cobalt"], "city": "Delhi"})
    assert bad.status_code == 400
    assert bad.json()["code"] == "UNKNOWN_ALLERGEN"

    # Logout invalidates token
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/profile", headers=headers).status_code == 401

    # Login works again
    login = client.post("/api/auth/login", json={"email": "asha-phase2@example.com", "password": "password123"})
    assert login.status_code == 200
    assert client.get("/api/profile", headers={"Authorization": f"Bearer {login.json()['token']}"}).status_code == 200


def test_user_isolation_and_profile_filters(client, db_session):
    h1 = _eval_headers(client, diet="veg", allergens=["peanuts"], city="Bangalore", budget=500)
    h2 = _eval_headers(client, diet="nonveg", allergens=[], city="Mumbai")

    # User 1 adds safe Bengaluru dish D0001 (Mysore Masala Dosa, veg, allergens=[])
    add1 = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 2}, headers=h1)
    assert add1.status_code == 200, add1.text
    assert add1.json()["item_count"] == 2

    # Idempotent set (not increment!)
    add1_again = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 2}, headers=h1)
    assert add1_again.json()["item_count"] == 2

    # User 2's cart is completely isolated
    c2 = client.get("/api/cart", headers=h2).json()
    assert c2["item_count"] == 0

    # User 1 cannot add nonveg dish D0002 (Chettinad Chicken)
    bad_diet = client.post("/api/cart/items", json={"dish_id": "D0002", "quantity": 1}, headers=h1)
    assert bad_diet.status_code == 400
    assert bad_diet.json()["code"] == "DIET_VIOLATION"

    # User 1 cannot add dish from closed restaurant R013 in Bengaluru
    closed_dish = db_session.execute(select(Dish).where(Dish.restaurant_id == "R013")).scalars().first()
    bad_closed = client.post("/api/cart/items", json={"dish_id": closed_dish.id, "quantity": 1}, headers=h1)
    assert bad_closed.status_code == 409
    assert bad_closed.json()["code"] == "RESTAURANT_CLOSED"

    # User 1 cannot add dish from Mumbai restaurant R002
    mumbai_dish = db_session.execute(select(Dish).where(Dish.restaurant_id == "R002", Dish.veg_type == "veg")).scalars().first()
    bad_city = client.post("/api/cart/items", json={"dish_id": mumbai_dish.id, "quantity": 1}, headers=h1)
    assert bad_city.status_code == 400
    assert bad_city.json()["code"] == "CITY_MISMATCH"

    # User 1 cannot mix restaurants in cart -> CART_RESTAURANT_CONFLICT
    other_blr_dish = db_session.execute(
        select(Dish)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(
            Restaurant.city == "Bengaluru",
            Restaurant.is_open.is_(True),
            Restaurant.id != "R001",
            Dish.veg_type == "veg",
        )
    ).scalars().all()
    safe_other = next(d for d in other_blr_dish if d.allergens == [])
    conflict = client.post("/api/cart/items", json={"dish_id": safe_other.id, "quantity": 1}, headers=h1)
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "CART_RESTAURANT_CONFLICT"

    # Search enforces profile diet and allergens even if user passes diet=nonveg
    search = client.get("/api/restaurants/search?diet=nonveg&city=Bengaluru&max_price=400", headers=h1).json()
    assert search["applied_diet"] == "veg"
    assert "peanut" in search["excluded_allergens"]
    for rest in search["restaurants"]:
        assert rest["is_open"] is True
        for dish in rest["matching_dishes"]:
            assert dish["veg_type"] == "veg"
            assert "peanut" not in (dish["allergens"] or [])
            assert dish["price"] <= 400

    # Quantity 0 removes item
    rm = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 0}, headers=h1)
    assert rm.status_code == 200
    assert rm.json()["item_count"] == 0
    assert rm.json()["restaurant"] is None
