"""SINGLE SOURCE OF TRUTH for all Twiggy Genie safety and business rules.

Used identically by REST API, MCP server, and Genie agent.
Prompts and UI are never the only defence.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, time
from typing import Iterable
from zoneinfo import ZoneInfo

from app.config import get_settings
from app.errors import AppError

IST = ZoneInfo("Asia/Kolkata")

VALID_CITIES = ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune")
CITY_ALIASES = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
    "chennai": "Chennai",
    "madras": "Chennai",
    "pune": "Pune",
}

VALID_DIETS = ("veg", "eggetarian", "jain", "nonveg")
DIET_ALIASES = {
    "veg": "veg",
    "vegetarian": "veg",
    "pure veg": "veg",
    "pure_veg": "veg",
    "eggetarian": "eggetarian",
    "egg": "eggetarian",
    "eggy": "eggetarian",
    "jain": "jain",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non veg": "nonveg",
    "all": "nonveg",
    "any": "nonveg",
}

# Strictness ranking for tighten-only checks.
# Note: Jain is strictest (requires jain_friendly == True AND veg_type == 'veg').
DIET_RANK = {
    "nonveg": 0,
    "eggetarian": 1,
    "veg": 2,
    "jain": 3,
}

CANONICAL_ALLERGENS = ("dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut")
VIRTUAL_ALLERGENS = ("fish",)  # Not a dataset tag; enforced by dish name + Seafood cuisine

ALLERGEN_ALIASES: dict[str, tuple[str, ...]] = {
    # dairy
    "dairy": ("dairy",),
    "milk": ("dairy",),
    "lactose": ("dairy",),
    "cream": ("dairy",),
    "cheese": ("dairy",),
    "butter": ("dairy",),
    "ghee": ("dairy",),
    "curd": ("dairy",),
    "yogurt": ("dairy",),
    "yoghurt": ("dairy",),
    "paneer": ("dairy",),
    # egg
    "egg": ("egg",),
    "eggs": ("egg",),
    # gluten
    "gluten": ("gluten",),
    "wheat": ("gluten",),
    "maida": ("gluten",),
    "barley": ("gluten",),
    "rye": ("gluten",),
    # peanut
    "peanut": ("peanut",),
    "peanuts": ("peanut",),
    "groundnut": ("peanut",),
    "groundnuts": ("peanut",),
    "mungfali": ("peanut",),
    # tree_nut
    "tree_nut": ("tree_nut",),
    "tree_nuts": ("tree_nut",),
    "tree nut": ("tree_nut",),
    "tree nuts": ("tree_nut",),
    "treenut": ("tree_nut",),
    "treenuts": ("tree_nut",),
    "almond": ("tree_nut",),
    "almonds": ("tree_nut",),
    "cashew": ("tree_nut",),
    "cashews": ("tree_nut",),
    "walnut": ("tree_nut",),
    "walnuts": ("tree_nut",),
    "pistachio": ("tree_nut",),
    "pistachios": ("tree_nut",),
    "hazelnut": ("tree_nut",),
    "hazelnuts": ("tree_nut",),
    # combined nuts
    "nut": ("peanut", "tree_nut"),
    "nuts": ("peanut", "tree_nut"),
    "mixed nuts": ("peanut", "tree_nut"),
    "mixed_nuts": ("peanut", "tree_nut"),
    # shellfish
    "shellfish": ("shellfish",),
    "shell fish": ("shellfish",),
    "prawn": ("shellfish",),
    "prawns": ("shellfish",),
    "shrimp": ("shellfish",),
    "crab": ("shellfish",),
    "lobster": ("shellfish",),
    "mussel": ("shellfish",),
    "mussels": ("shellfish",),
    "oyster": ("shellfish",),
    "squid": ("shellfish",),
    "calamari": ("shellfish",),
    # soy
    "soy": ("soy",),
    "soya": ("soy",),
    "soybean": ("soy",),
    "soybeans": ("soy",),
    "tofu": ("soy",),
    "edamame": ("soy",),
    # virtual fish allergen
    "fish": ("fish",),
    "fishes": ("fish",),
    "seafood": ("fish", "shellfish"),
}

FISH_DISH_NAME_RE = re.compile(
    r"\b(fish|salmon|tuna|pomfret|rohu|katla|hilsa|surmai|kingfish|mackerel|sardine|basa|cod|trout|tilapia|anchovy|anchovies|macher|meen|macchi|machli)\b",
    re.IGNORECASE,
)

FISH_DATA_NOTE = (
    "Note: the dataset does not include a dedicated 'fish' allergen tag, "
    "so fish-allergy protection blocks dishes matching fish names and all Seafood-cuisine restaurants."
)

OPEN_HOURS_RE = re.compile(r"^(\d{2}):(\d{2})-(\d{2}):(\d{2})$")


def normalize_city(value: str | None) -> str:
    if not value or not isinstance(value, str):
        raise AppError(
            code="INVALID_CITY",
            message="City is required.",
            hint=f"Valid cities: {', '.join(VALID_CITIES)} (Bangalore is accepted as an alias of Bengaluru).",
            status_code=400,
        )
    key = re.sub(r"\s+", " ", value.strip().lower())
    canonical = CITY_ALIASES.get(key)
    if not canonical:
        raise AppError(
            code="INVALID_CITY",
            message=f"Unsupported city: {value!r}.",
            hint=f"Valid cities: {', '.join(VALID_CITIES)} (Bangalore is accepted as an alias of Bengaluru).",
            status_code=400,
        )
    return canonical


def normalize_diet(value: str | None) -> str:
    if not value or not isinstance(value, str):
        return "nonveg"
    key = re.sub(r"\s+", " ", value.strip().lower())
    canonical = DIET_ALIASES.get(key)
    if not canonical:
        raise AppError(
            code="INVALID_DIET",
            message=f"Unsupported diet value: {value!r}.",
            hint=f"Valid diets: {', '.join(VALID_DIETS)}.",
            status_code=400,
        )
    return canonical


def tighten_diet(base_diet: str, requested_diet: str | None) -> str:
    """Apply diet tightening only; a request can NEVER loosen a user's profile diet."""
    base = normalize_diet(base_diet)
    if not requested_diet:
        return base
    req = normalize_diet(requested_diet)
    return req if DIET_RANK[req] > DIET_RANK[base] else base


def normalize_allergens(values: Iterable[str] | None) -> list[str]:
    """Normalize allergen names/aliases; REJECT unknown values (never silently ignore)."""
    if not values:
        return []
    result: list[str] = []
    for raw in values:
        if not isinstance(raw, str):
            raise AppError(
                code="UNKNOWN_ALLERGEN",
                message=f"Invalid allergen value: {raw!r}.",
                hint=f"Supported allergens: {', '.join(CANONICAL_ALLERGENS)}, fish.",
                status_code=400,
            )
        key = re.sub(r"\s+", " ", raw.strip().lower())
        if not key:
            continue
        mapped = ALLERGEN_ALIASES.get(key)
        if not mapped:
            raise AppError(
                code="UNKNOWN_ALLERGEN",
                message=f"Unknown allergen: {raw!r}.",
                hint=(
                    f"Supported allergens: {', '.join(CANONICAL_ALLERGENS)}, plus 'fish'. "
                    "Common aliases like peanuts, nuts, and milk are accepted."
                ),
                status_code=400,
            )
        for item in mapped:
            if item not in result:
                result.append(item)
    return result


def merge_allergens(profile_allergens: Iterable[str], extra_allergens: Iterable[str] | None) -> list[str]:
    """Union of profile allergens + conversation/request allergens (never removes profile allergens)."""
    merged = normalize_allergens(profile_allergens)
    if extra_allergens:
        for item in normalize_allergens(extra_allergens):
            if item not in merged:
                merged.append(item)
    return merged


@dataclass(frozen=True)
class DishSafetyResult:
    allowed: bool
    code: str | None = None
    reason: str = "Safe for your diet and allergens."
    notes: tuple[str, ...] = ()


def check_dish_diet(veg_type: str, jain_friendly: bool, active_diet: str) -> DishSafetyResult:
    diet = normalize_diet(active_diet)
    if diet == "nonveg":
        return DishSafetyResult(allowed=True)
    if diet == "eggetarian":
        if veg_type in ("veg", "egg"):
            return DishSafetyResult(allowed=True)
        return DishSafetyResult(
            allowed=False,
            code="DIET_VIOLATION",
            reason=f"Not allowed for eggetarian diet (dish is '{veg_type}').",
        )
    if diet == "veg":
        if veg_type == "veg":
            return DishSafetyResult(allowed=True)
        return DishSafetyResult(
            allowed=False,
            code="DIET_VIOLATION",
            reason=f"Not allowed for vegetarian diet (dish is '{veg_type}').",
        )
    if diet == "jain":
        if jain_friendly and veg_type == "veg":
            return DishSafetyResult(allowed=True)
        if not jain_friendly:
            return DishSafetyResult(
                allowed=False,
                code="DIET_VIOLATION",
                reason="Not Jain-friendly.",
            )
        return DishSafetyResult(
            allowed=False,
            code="DIET_VIOLATION",
            reason=f"Not allowed for Jain diet (dish is '{veg_type}').",
        )
    return DishSafetyResult(allowed=False, code="DIET_VIOLATION", reason="Unsupported diet rule.")


def check_dish_allergens(
    dish_name: str,
    dish_allergens: list[str] | None,
    restaurant_cuisine: str,
    blocked_allergens: list[str],
) -> DishSafetyResult:
    if not blocked_allergens:
        return DishSafetyResult(allowed=True)

    notes: list[str] = []
    if "fish" in blocked_allergens:
        notes.append(FISH_DATA_NOTE)

    # Missing or invalid allergen data -> UNKNOWN -> block for users with ANY allergy.
    if dish_allergens is None or not isinstance(dish_allergens, list):
        return DishSafetyResult(
            allowed=False,
            code="ALLERGEN_DATA_UNKNOWN",
            reason="Allergen information is missing or invalid; blocked for your safety.",
            notes=tuple(notes),
        )

    dish_tags = {str(a).strip().lower() for a in dish_allergens}
    for allergen in blocked_allergens:
        if allergen == "fish":
            if restaurant_cuisine.strip().lower() == "seafood":
                return DishSafetyResult(
                    allowed=False,
                    code="ALLERGEN_CONFLICT",
                    reason=f"Blocked for fish allergy: Seafood-cuisine restaurant. {FISH_DATA_NOTE}",
                    notes=tuple(notes),
                )
            if FISH_DISH_NAME_RE.search(dish_name):
                return DishSafetyResult(
                    allowed=False,
                    code="ALLERGEN_CONFLICT",
                    reason=f"Blocked for fish allergy: dish name indicates fish. {FISH_DATA_NOTE}",
                    notes=tuple(notes),
                )
        elif allergen in dish_tags:
            return DishSafetyResult(
                allowed=False,
                code="ALLERGEN_CONFLICT",
                reason=f"Contains declared allergen: {allergen}.",
                notes=tuple(notes),
            )

    return DishSafetyResult(allowed=True, notes=tuple(notes))


def check_dish_safety(
    *,
    dish_name: str,
    veg_type: str,
    jain_friendly: bool,
    dish_allergens: list[str] | None,
    restaurant_cuisine: str,
    active_diet: str,
    blocked_allergens: list[str],
) -> DishSafetyResult:
    diet_res = check_dish_diet(veg_type, jain_friendly, active_diet)
    if not diet_res.allowed:
        return diet_res
    allergen_res = check_dish_allergens(dish_name, dish_allergens, restaurant_cuisine, blocked_allergens)
    if not allergen_res.allowed:
        return allergen_res
    return DishSafetyResult(
        allowed=True,
        reason="Safe for your diet and allergens.",
        notes=allergen_res.notes,
    )


def parse_open_hours(open_hours: str) -> tuple[time, time] | None:
    match = OPEN_HOURS_RE.match(str(open_hours).strip())
    if not match:
        return None
    sh, sm, eh, em = (int(x) for x in match.groups())
    if not (0 <= sh <= 23 and 0 <= sm <= 59 and 0 <= eh <= 23 and 0 <= em <= 59):
        return None
    return time(sh, sm), time(eh, em)


def is_within_open_hours(open_hours: str, now_utc: datetime | None = None) -> bool:
    """Check if `open_hours` (e.g. '10:00-23:00' or overnight '18:00-02:00') is open in Asia/Kolkata."""
    parsed = parse_open_hours(open_hours)
    if parsed is None:
        return False
    start, end = parsed
    now_ist = (now_utc or datetime.now(IST)).astimezone(IST).time()
    if start == end:
        return True
    if start < end:
        return start <= now_ist <= end
    # Overnight range e.g. 18:00-02:00
    return now_ist >= start or now_ist <= end


def check_restaurant_available(
    *,
    is_open: bool,
    open_hours: str,
    enforce_open_hours: bool | None = None,
    now_utc: datetime | None = None,
) -> tuple[bool, str]:
    """Always reject is_open=False; optionally enforce open_hours in Asia/Kolkata."""
    if not is_open:
        return False, "Restaurant is currently closed and not accepting orders."
    enforce = get_settings().enforce_open_hours if enforce_open_hours is None else enforce_open_hours
    if enforce and not is_within_open_hours(open_hours, now_utc=now_utc):
        return False, f"Restaurant is outside operating hours ({open_hours} IST)."
    return True, "Open"


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def calculate_eta_minutes(
    *,
    max_prep_minutes: int,
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float | None,
    user_lng: float | None,
    city_avg_lat: float,
    city_avg_lng: float,
) -> tuple[int, bool]:
    """ETA = max(prep_minutes) + haversine_km / 20 km/h * 60 + 5.

    Returns (eta_minutes, is_approximate).
    """
    if user_lat is None or user_lng is None:
        target_lat, target_lng = city_avg_lat, city_avg_lng
        approximate = True
    else:
        target_lat, target_lng = user_lat, user_lng
        approximate = False

    distance_km = haversine_km(restaurant_lat, restaurant_lng, target_lat, target_lng)
    travel_minutes = (distance_km / 20.0) * 60.0
    eta = int(math.ceil(max_prep_minutes + travel_minutes + 5.0))
    return eta, approximate


@dataclass(frozen=True)
class BillBreakdown:
    subtotal_paise: int
    tax_paise: int
    delivery_fee_paise: int
    total_paise: int
    requires_high_value_confirm: bool


def calculate_bill(subtotal_paise: int) -> BillBreakdown:
    settings = get_settings()
    if subtotal_paise <= 0:
        return BillBreakdown(
            subtotal_paise=0,
            tax_paise=0,
            delivery_fee_paise=0,
            total_paise=0,
            requires_high_value_confirm=False,
        )
    # Integer half-up rounding for tax
    tax_paise = (subtotal_paise * settings.tax_rate_percent + 50) // 100
    delivery_fee_paise = settings.delivery_fee_paise
    total_paise = subtotal_paise + tax_paise + delivery_fee_paise
    return BillBreakdown(
        subtotal_paise=subtotal_paise,
        tax_paise=tax_paise,
        delivery_fee_paise=delivery_fee_paise,
        total_paise=total_paise,
        requires_high_value_confirm=total_paise > settings.high_value_threshold_paise,
    )


def format_rupees(paise: int) -> str:
    if paise % 100 == 0:
        return f"₹{paise // 100:,}"
    return f"₹{paise / 100:,.2f}"
