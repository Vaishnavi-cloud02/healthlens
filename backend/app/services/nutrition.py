import json
import os
from pathlib import Path

_CACHE = {}
_FOODS = json.loads((Path(__file__).resolve().parents[1] / "data" / "foods.json").read_text(encoding="utf-8"))


def scale(per_100g, grams):
    if per_100g is None or grams is None:
        return None
    return round(float(per_100g) * float(grams) / 100, 1)


def search_local(query):
    cleaned = " ".join((query or "").lower().split())
    if len(cleaned) < 2:
        return []
    words = cleaned.split()
    matches = []
    for food in _FOODS:
        haystack = " ".join([food["name"], *food.get("aliases", [])]).lower()
        if all(word in haystack for word in words):
            matches.append(
                {
                    "code": food["code"],
                    "name": food["name"],
                    "brand": "",
                    "per_100g": food["per_100g"],
                    "portions": food.get("portions") or [],
                    "source": food["source"],
                    "url": food["url"],
                }
            )
    return matches


def search_foods(query):
    """Search the saved USDA list, then Open Food Facts. Missing nutrients stay missing."""
    cleaned = " ".join((query or "").split())
    if len(cleaned) < 2:
        return []
    cached = _CACHE.get(cleaned.lower())
    if cached is not None:
        return cached
    local = search_local(cleaned)
    try:
        remote = _search_open_food_facts(cleaned)
    except Exception:
        if not local:
            raise
        remote = []
    seen = set()
    products = []
    for item in local + remote:
        key = item["name"].lower()
        if key in seen:
            continue
        seen.add(key)
        products.append(item)
    products = products[:12]
    _CACHE[cleaned.lower()] = products
    return products


def _search_open_food_facts(cleaned):
    import requests

    response = requests.get(
        "https://search.openfoodfacts.org/search",
        params={
            "q": cleaned,
            "page_size": 8,
            "fields": "code,product_name,nutriments,brands",
        },
        headers={"User-Agent": os.environ.get("OFF_USER_AGENT", "HealthLens/0.1 (local personal project)")},
        timeout=12,
    )
    response.raise_for_status()
    payload = response.json()
    products = []
    for item in payload.get("hits") or payload.get("products") or []:
        name = (item.get("product_name") or "").strip()
        code = str(item.get("code") or "").strip()
        if not name or not code:
            continue
        nutriments = item.get("nutriments") or {}
        brands = item.get("brands") or ""
        if isinstance(brands, list):
            brand = str(brands[0]).strip() if brands else ""
        else:
            brand = str(brands).split(",")[0].strip()
        products.append(
            {
                "code": code,
                "name": name,
                "brand": brand,
                "per_100g": {
                    "energy_kcal": _nutrient(nutriments, "energy-kcal_100g"),
                    "protein_g": _nutrient(nutriments, "proteins_100g"),
                    "carbohydrate_g": _nutrient(nutriments, "carbohydrates_100g"),
                    "fat_g": _nutrient(nutriments, "fat_100g"),
                    "fibre_g": _nutrient(nutriments, "fiber_100g"),
                },
                "source": "Open Food Facts",
                "url": f"https://world.openfoodfacts.org/product/{code}",
            }
        )
    return products


def _nutrient(nutriments, key):
    value = nutriments.get(key)
    if value is None or value == "":
        return None
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None
