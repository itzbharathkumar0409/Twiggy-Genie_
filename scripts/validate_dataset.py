"""Validate the Twiggy Genie v1 JSON dataset (counts, orphans, enums, ranges)."""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = ROOT_DIR / "dataset"

VALID_CITIES = {"Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"}
VALID_VEG_TYPES = {"veg", "egg", "nonveg"}
VALID_ALLERGENS = {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}
OPEN_HOURS_RE = re.compile(r"^\d{2}:\d{2}-\d{2}:\d{2}$")


def locate(filename: str) -> Path:
    matches = list(DATASET_DIR.rglob(filename))
    if not matches:
        raise FileNotFoundError(f"Could not find {filename} under {DATASET_DIR}")
    return matches[0]


def validate(raise_on_error: bool = False) -> dict:
    restaurants = json.loads(locate("restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads(locate("dishes.json").read_text(encoding="utf-8"))
    intents = json.loads(locate("intents.json").read_text(encoding="utf-8"))

    errors: list[str] = []
    warnings: list[str] = []

    if len(restaurants) != 120:
        errors.append(f"Expected 120 restaurants, got {len(restaurants)}")
    if len(dishes) != 3000:
        errors.append(f"Expected 3000 dishes, got {len(dishes)}")
    if len(intents) != 40:
        errors.append(f"Expected 40 intents, got {len(intents)}")

    restaurant_ids = set()
    closed_count = 0
    city_counts: Counter[str] = Counter()
    cuisine_counts: Counter[str] = Counter()

    for r in restaurants:
        rid = r.get("id")
        if rid in restaurant_ids:
            errors.append(f"Duplicate restaurant id: {rid}")
        restaurant_ids.add(rid)
        if r.get("city") not in VALID_CITIES:
            errors.append(f"Restaurant {rid}: invalid city {r.get('city')!r}")
        else:
            city_counts[r["city"]] += 1
        cuisine_counts[r.get("cuisine", "")] += 1
        if not isinstance(r.get("is_open"), bool):
            errors.append(f"Restaurant {rid}: is_open is not bool: {r.get('is_open')!r}")
        elif not r["is_open"]:
            closed_count += 1
        hours = r.get("open_hours", "")
        if not OPEN_HOURS_RE.match(str(hours)):
            errors.append(f"Restaurant {rid}: invalid open_hours {hours!r}")

    dish_ids = set()
    orphan_dishes = []
    per_restaurant: Counter[str] = Counter()
    spice_counts: Counter[int] = Counter()
    allergen_counts: Counter[str] = Counter()
    veg_counts: Counter[str] = Counter()
    unknown_allergen_dishes = []

    for d in dishes:
        did = d.get("id")
        if did in dish_ids:
            errors.append(f"Duplicate dish id: {did}")
        dish_ids.add(did)
        rid = d.get("restaurant_id")
        if rid not in restaurant_ids:
            orphan_dishes.append(did)
        else:
            per_restaurant[rid] += 1
        vt = d.get("veg_type")
        if vt not in VALID_VEG_TYPES:
            errors.append(f"Dish {did}: invalid veg_type {vt!r}")
        else:
            veg_counts[vt] += 1
        if not isinstance(d.get("jain_friendly"), bool):
            errors.append(f"Dish {did}: jain_friendly not bool: {d.get('jain_friendly')!r}")
        spice = d.get("spice_level")
        if not isinstance(spice, int) or spice < 0 or spice > 5:
            errors.append(f"Dish {did}: spice_level out of 0..5: {spice!r}")
        else:
            spice_counts[spice] += 1
        allergens = d.get("allergens")
        if not isinstance(allergens, list):
            unknown_allergen_dishes.append(did)
            errors.append(f"Dish {did}: allergens is not a list: {allergens!r}")
        else:
            for a in allergens:
                if a not in VALID_ALLERGENS:
                    errors.append(f"Dish {did}: invalid allergen {a!r}")
                else:
                    allergen_counts[a] += 1
        price = d.get("price")
        if not isinstance(price, (int, float)) or price <= 0:
            errors.append(f"Dish {did}: invalid price {price!r}")
        prep = d.get("prep_minutes")
        if not isinstance(prep, (int, float)) or prep <= 0:
            errors.append(f"Dish {did}: invalid prep_minutes {prep!r}")

    if orphan_dishes:
        errors.append(f"Orphan dishes found: {len(orphan_dishes)} (e.g. {orphan_dishes[:5]})")

    bad_dish_counts = {rid: cnt for rid, cnt in per_restaurant.items() if cnt != 25}
    if bad_dish_counts:
        warnings.append(f"Restaurants without exactly 25 dishes: {bad_dish_counts}")

    if closed_count != 9:
        warnings.append(f"Expected 9 closed restaurants, got {closed_count}")

    summary = {
        "restaurants": len(restaurants),
        "dishes": len(dishes),
        "intents": len(intents),
        "closed_restaurants": closed_count,
        "orphan_dishes": len(orphan_dishes),
        "unknown_allergen_dishes": len(unknown_allergen_dishes),
        "cities": dict(sorted(city_counts.items())),
        "cuisines": dict(sorted(cuisine_counts.items())),
        "veg_types": dict(sorted(veg_counts.items())),
        "spice_levels": dict(sorted(spice_counts.items())),
        "allergens": dict(sorted(allergen_counts.items())),
        "errors": errors,
        "warnings": warnings,
    }

    if raise_on_error and errors:
        raise ValueError(f"Dataset validation failed: {errors}")

    return summary


def main() -> int:
    summary = validate()
    print(json.dumps(summary, indent=2))
    if summary["errors"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
