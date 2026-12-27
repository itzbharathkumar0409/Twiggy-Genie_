"""Phase 1 gate tests: dataset validation, schema tables, seeding counts, idempotency."""

from __future__ import annotations

from sqlalchemy import func, inspect, select

from app.db import engine
from app.models import Dish, Restaurant
from scripts.seed_database import normalize_dish_allergens, seed_database
from scripts.validate_dataset import validate


def test_dataset_validation_passes():
    summary = validate(raise_on_error=True)
    assert summary["restaurants"] == 120
    assert summary["dishes"] == 3000
    assert summary["intents"] == 40
    assert summary["closed_restaurants"] == 9
    assert summary["orphan_dishes"] == 0
    assert summary["errors"] == []


def test_all_14_tables_exist(db_session):
    expected_tables = {
        "users",
        "user_profiles",
        "addresses",
        "restaurants",
        "dishes",
        "carts",
        "cart_items",
        "orders",
        "order_items",
        "order_confirmations",
        "order_status_history",
        "conversations",
        "conversation_messages",
        "user_preferences",
    }
    actual_tables = set(inspect(db_session.get_bind()).get_table_names())
    assert expected_tables.issubset(actual_tables)


def test_seeded_counts_and_original_ids(db_session):
    assert db_session.execute(select(func.count(Restaurant.id))).scalar_one() == 120
    assert db_session.execute(select(func.count(Dish.id))).scalar_one() == 3000
    assert db_session.get(Restaurant, "R001") is not None
    assert db_session.get(Restaurant, "R120") is not None
    assert db_session.get(Dish, "D0001") is not None
    assert db_session.get(Dish, "D3000") is not None

    closed = db_session.execute(
        select(func.count(Restaurant.id)).where(Restaurant.is_open.is_(False))
    ).scalar_one()
    assert closed == 9

    # Money stored in integer paise (D0001 is ₹343 -> 34300 paise)
    d1 = db_session.get(Dish, "D0001")
    assert d1.price_paise == 34300
    assert isinstance(d1.price_paise, int)


def test_reseed_is_idempotent(db_session):
    result = seed_database(db_session)
    assert result["restaurants_inserted"] == 0
    assert result["restaurants_updated"] == 0
    assert result["dishes_inserted"] == 0
    assert result["dishes_updated"] == 0
    assert result["restaurants_total"] == 120
    assert result["dishes_total"] == 3000


def test_allergen_field_normalization():
    assert normalize_dish_allergens([]) == []
    assert normalize_dish_allergens(["dairy", "peanut", "dairy"]) == ["dairy", "peanut"]
    assert normalize_dish_allergens(None) is None
    assert normalize_dish_allergens("peanut") is None
    assert normalize_dish_allergens(["unknown_tag"]) is None
