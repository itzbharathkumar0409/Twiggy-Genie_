"""Idempotent database seeder for Twiggy Genie (reads JSON files from dataset/).

Upserts 120 restaurants and 3,000 dishes using their original IDs (R001..R120, D0001..D3000).
Re-running adds zero duplicate rows.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import Base, SessionLocal, engine
from app.models import Dish, Restaurant

VALID_ALLERGENS = {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}


def find_dataset_file(filename: str, dataset_dir: Path | None = None) -> Path:
    base = dataset_dir or (ROOT_DIR / "dataset")
    matches = list(base.rglob(filename))
    if not matches:
        raise FileNotFoundError(
            f"Missing {filename} under {base}. Run scripts/download_dataset.py first."
        )
    return matches[0]


def normalize_dish_allergens(raw) -> list[str] | None:
    """[] means none declared; missing/non-list/invalid entry means None (unknown)."""
    if not isinstance(raw, list):
        return None
    cleaned: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            return None
        val = item.strip().lower()
        if val not in VALID_ALLERGENS:
            return None
        if val not in cleaned:
            cleaned.append(val)
    return cleaned


def seed_database(db: Session, dataset_dir: Path | None = None) -> dict[str, int]:
    restaurants_path = find_dataset_file("restaurants.json", dataset_dir)
    dishes_path = find_dataset_file("dishes.json", dataset_dir)

    restaurants_data = json.loads(restaurants_path.read_text(encoding="utf-8"))
    dishes_data = json.loads(dishes_path.read_text(encoding="utf-8"))

    restaurants_inserted = 0
    restaurants_updated = 0
    existing_restaurants = {
        r.id: r for r in db.execute(select(Restaurant)).scalars().all()
    }

    for row in restaurants_data:
        rid = str(row["id"])
        existing = existing_restaurants.get(rid)
        if existing is None:
            db.add(
                Restaurant(
                    id=rid,
                    name=str(row["name"]),
                    city=str(row["city"]),
                    cuisine=str(row["cuisine"]),
                    description=str(row.get("description", "")),
                    lat=float(row["lat"]),
                    lng=float(row["lng"]),
                    rating=float(row["rating"]),
                    open_hours=str(row["open_hours"]),
                    is_open=bool(row["is_open"]),
                    price_band=int(row["price_band"]),
                )
            )
            restaurants_inserted += 1
        else:
            changed = (
                existing.name != str(row["name"])
                or existing.city != str(row["city"])
                or existing.cuisine != str(row["cuisine"])
                or existing.description != str(row.get("description", ""))
                or existing.lat != float(row["lat"])
                or existing.lng != float(row["lng"])
                or existing.rating != float(row["rating"])
                or existing.open_hours != str(row["open_hours"])
                or existing.is_open != bool(row["is_open"])
                or existing.price_band != int(row["price_band"])
            )
            if changed:
                existing.name = str(row["name"])
                existing.city = str(row["city"])
                existing.cuisine = str(row["cuisine"])
                existing.description = str(row.get("description", ""))
                existing.lat = float(row["lat"])
                existing.lng = float(row["lng"])
                existing.rating = float(row["rating"])
                existing.open_hours = str(row["open_hours"])
                existing.is_open = bool(row["is_open"])
                existing.price_band = int(row["price_band"])
                restaurants_updated += 1

    db.flush()

    dishes_inserted = 0
    dishes_updated = 0
    existing_dishes = {d.id: d for d in db.execute(select(Dish)).scalars().all()}

    for row in dishes_data:
        did = str(row["id"])
        price_paise = int(round(float(row["price"]) * 100))
        allergens = normalize_dish_allergens(row.get("allergens"))
        spice_level = int(row["spice_level"])
        if spice_level < 0 or spice_level > 5:
            raise ValueError(f"Dish {did} has invalid spice_level={spice_level}")
        veg_type = str(row["veg_type"])
        if veg_type not in {"veg", "egg", "nonveg"}:
            raise ValueError(f"Dish {did} has invalid veg_type={veg_type}")

        existing = existing_dishes.get(did)
        if existing is None:
            db.add(
                Dish(
                    id=did,
                    restaurant_id=str(row["restaurant_id"]),
                    name=str(row["name"]),
                    veg_type=veg_type,
                    jain_friendly=bool(row["jain_friendly"]),
                    spice_level=spice_level,
                    allergens=allergens,
                    price_paise=price_paise,
                    prep_minutes=int(row["prep_minutes"]),
                    rating=float(row["rating"]),
                )
            )
            dishes_inserted += 1
        else:
            changed = (
                existing.restaurant_id != str(row["restaurant_id"])
                or existing.name != str(row["name"])
                or existing.veg_type != veg_type
                or existing.jain_friendly != bool(row["jain_friendly"])
                or existing.spice_level != spice_level
                or existing.allergens != allergens
                or existing.price_paise != price_paise
                or existing.prep_minutes != int(row["prep_minutes"])
                or existing.rating != float(row["rating"])
            )
            if changed:
                existing.restaurant_id = str(row["restaurant_id"])
                existing.name = str(row["name"])
                existing.veg_type = veg_type
                existing.jain_friendly = bool(row["jain_friendly"])
                existing.spice_level = spice_level
                existing.allergens = allergens
                existing.price_paise = price_paise
                existing.prep_minutes = int(row["prep_minutes"])
                existing.rating = float(row["rating"])
                dishes_updated += 1

    db.commit()

    total_restaurants = db.execute(select(func.count(Restaurant.id))).scalar_one()
    total_dishes = db.execute(select(func.count(Dish.id))).scalar_one()
    return {
        "restaurants_inserted": restaurants_inserted,
        "restaurants_updated": restaurants_updated,
        "restaurants_total": total_restaurants,
        "dishes_inserted": dishes_inserted,
        "dishes_updated": dishes_updated,
        "dishes_total": total_dishes,
    }


def main() -> int:
    # Ensure schema exists if user runs seed directly without alembic (migrations are preferred)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        result = seed_database(db)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
