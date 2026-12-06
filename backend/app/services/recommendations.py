import re

from app.services.nutrition import search_local

_FOOD_WORDS = {
    "roti",
    "chapati",
    "phulka",
    "rice",
    "chawal",
    "dal",
    "dall",
    "daal",
    "lentil",
    "masoor",
    "palak",
    "spinach",
    "sabzi",
    "chana",
    "chickpea",
    "rajma",
    "curd",
    "dahi",
    "yogurt",
    "egg",
    "anda",
    "banana",
    "kela",
    "apple",
    "oats",
    "upma",
    "dalia",
    "sundal",
    "sprouts",
    "sprout",
    "pesarattu",
    "moong",
    "paneer",
}
_CANON = {
    "dall": "dal",
    "daal": "dal",
    "lentil": "dal",
    "masoor": "dal",
    "chapati": "roti",
    "phulka": "roti",
    "chawal": "rice",
    "dahi": "curd",
    "yogurt": "curd",
    "yoghurt": "curd",
    "kela": "banana",
    "anda": "egg",
    "spinach": "palak",
}
_SKIP_TOKENS = {"g", "gm", "gms", "gram", "grams", "ml", "bowl", "bowls", "plate", "plates", "cup", "cups", "piece", "pieces"}

_RECIPES = [
    {
        "title": "Palak dal",
        "gap": "Palak is a food you like, and it is not in today's log",
        "likes_any": ("palak", "spinach"),
        "uses_log_any": ("dal", "roti", "rice"),
        "not_if_logged": ("palak",),
        "groups": {"pulse", "vegetable", "vegan"},
        "ingredients": "Cooked lentils (dal), spinach (palak), cumin, turmeric, water, and salt.",
        "steps": "Cook the dal until soft. Add chopped spinach and simmer until it wilts. Season with cumin, turmeric, and salt.",
        "components": ("dal", "palak"),
    },
    {
        "title": "Masoor dal",
        "gap": "Dal is a food you like, and today's log does not name it",
        "likes_any": ("dal", "lentil", "masoor"),
        "uses_log_any": ("roti", "rice"),
        "not_if_logged": ("dal",),
        "groups": {"pulse", "vegan"},
        "ingredients": "Dry or cooked masoor dal, turmeric, cumin, water, and salt.",
        "steps": "Rinse the dal, simmer it in water until soft, and season with turmeric, cumin, and salt.",
        "components": ("dal",),
    },
    {
        "title": "Vegetable dalia",
        "gap": "Dalia is a food you like, and it is not in today's log",
        "likes_any": ("dalia", "broken wheat"),
        "uses_log_any": ("roti", "rice", "dal"),
        "not_if_logged": ("dalia",),
        "groups": {"grain", "vegan"},
        "ingredients": "Broken wheat (dalia), a vegetable you already eat, cumin, water, and salt.",
        "steps": "Rinse the dalia. Simmer it in water until soft. Stir in the vegetable and season with cumin and salt.",
        "components": (),
    },
    {
        "title": "Vegetable oats upma",
        "gap": "Oats or upma is a food you like, and it is not in today's log",
        "likes_any": ("oats", "upma"),
        "uses_log_any": ("roti", "rice", "dal"),
        "not_if_logged": ("oats", "upma"),
        "groups": {"grain", "vegan"},
        "ingredients": "Rolled oats, a vegetable you already eat, mustard seeds if you use them, water, and salt.",
        "steps": "Warm the spices, add the vegetable, then add oats and water. Cook until the oats are soft.",
        "components": (),
    },
    {
        "title": "Sprouts sundal",
        "gap": "Sprouts are a food you like, and they are not in today's log",
        "likes_any": ("sprout", "sprouts", "sundal"),
        "uses_log_any": ("roti", "rice", "dal"),
        "not_if_logged": ("sprout", "sundal"),
        "groups": {"pulse", "vegan"},
        "ingredients": "Sprouted beans you already eat, grated coconut if you use it, curry leaves if you use them, and salt.",
        "steps": "Steam or warm the sprouts. Toss them with coconut, curry leaves, and salt if you use those.",
        "components": (),
    },
    {
        "title": "Vegetable pesarattu",
        "gap": "Pesarattu or moong is a food you like, and it is not in today's log",
        "likes_any": ("pesarattu", "moong"),
        "uses_log_any": ("roti", "rice", "dal"),
        "not_if_logged": ("pesarattu", "moong"),
        "groups": {"pulse", "vegan"},
        "ingredients": "Soaked whole green moong, ginger, cumin, a vegetable you already eat, and salt.",
        "steps": "Grind the soaked moong with ginger and cumin. Stir in the vegetable. Cook thin dosas on a hot tawa.",
        "components": (),
    },
    {
        "title": "Plain dahi",
        "gap": "Dahi is a food you like, and today's log does not name it",
        "likes_any": ("dahi", "curd", "yogurt", "yoghurt"),
        "uses_log_any": ("roti", "rice", "dal"),
        "not_if_logged": ("curd",),
        "groups": {"dairy"},
        "ingredients": "Plain dahi (curd), with salt or cumin if you already use them.",
        "steps": "Set plain dahi aside with the meal you logged. No sugar is added in this idea.",
        "components": ("curd",),
    },
    {
        "title": "Hard-boiled egg",
        "gap": "Egg is a food you like, and today's log does not name it",
        "likes_any": ("egg", "anda"),
        "uses_log_any": ("roti", "rice", "dal"),
        "not_if_logged": ("egg",),
        "groups": {"egg"},
        "ingredients": "One egg.",
        "steps": "Boil the egg until the white and yolk are set, then eat it with a meal you already logged.",
        "components": ("egg",),
    },
    {
        "title": "Banana",
        "gap": "Banana is a food you like, and today's log does not name it",
        "likes_any": ("banana", "kela"),
        "uses_log_any": ("roti", "rice", "dal"),
        "not_if_logged": ("banana",),
        "groups": {"fruit", "vegan"},
        "skip_if": {"diabetes"},
        "ingredients": "A banana you already eat.",
        "steps": "Eat the banana with a meal rather than as juice.",
        "components": ("banana",),
    },
]


def analyse(profile, foods, waters):
    items = _distinct_items(foods)
    known = [item for item in foods if item.nutrient_source == "database" and item.grams]
    totals = {
        "energy_kcal": _sum(known, "energy_kcal"),
        "protein_g": _sum(known, "protein_g"),
        "carbohydrate_g": _sum(known, "carbohydrate_g"),
        "fat_g": _sum(known, "fat_g"),
        "fibre_g": _sum(known, "fibre_g"),
    }
    plain = sum(item.amount_ml for item in waters if item.beverage == "water")
    other = sum(item.amount_ml for item in waters if item.beverage != "water")
    named = " ".join(_canon(part) for part in items)
    return {
        "meals_logged": len(foods),
        "food_entries": len(foods),
        "foods_named": items,
        "meals_with_database_nutrients": len(known),
        "meals_without_nutrients": len(foods) - len(known),
        "missing_weight": [item.name for item in foods if not item.grams],
        "totals": totals,
        "summary": _summary(foods, items, known, totals),
        "flags": {
            "no_pulse": bool(foods) and not _has(named, ("dal",)),
            "no_vegetable": bool(foods) and not _has(named, ("palak", "sabzi")),
            "no_fruit": bool(foods) and not _has(named, ("banana", "apple")),
            "no_dairy": bool(foods) and not _has(named, ("curd",)),
            "no_protein_food": bool(foods) and not _has(named, ("dal", "curd", "egg")),
            "below_water_target": bool(waters)
            and profile.water_target_ml is not None
            and (plain + other) < profile.water_target_ml,
        },
        "plain_ml": plain if waters else None,
        "other_ml": other if waters else None,
    }


def suggest(profile, foods, waters, blocked_titles, blocked_terms):
    if not foods and not waters:
        return []
    info = analyse(profile, foods, waters)
    likes = set(split_terms(getattr(profile, "food_likes", "")))
    likes |= {_canon(term) for term in likes}
    context = f"{getattr(profile, 'conditions', '')} {getattr(profile, 'dietary_restrictions', '')}".lower()
    flags = set()
    if "diabet" in context:
        flags.add("diabetes")
    if any(word in context for word in ("kidney", "ckd", "dialysis", "fluid restriction", "potassium")):
        flags.add("fluid_limit")
    preference = (getattr(profile, "dietary_preference", "") or "").lower()
    logged = set()
    for item in info["foods_named"]:
        logged.add(_canon(item))
        logged.add(item.lower())
    chosen = []
    if foods:
        for recipe in _RECIPES:
            if not _likes(likes, recipe["likes_any"]):
                continue
            if not _logged_any(logged, recipe["uses_log_any"]):
                continue
            if _logged_any(logged, recipe["not_if_logged"]):
                continue
            idea = _recipe_idea(recipe, foods, info)
            if _blocked(idea, blocked_titles, blocked_terms, flags, preference):
                continue
            chosen.append(idea)
            if len(chosen) == 3:
                break
        if not chosen:
            chosen.append(_missing_idea(foods, info, likes))
    if info["flags"]["below_water_target"] and "fluid_limit" not in flags and len(chosen) < 3:
        water = _water_idea(profile, info)
        if not _blocked(water, blocked_titles, blocked_terms, flags, preference):
            chosen.append(water)
    return [item for item in chosen if item["title"].lower() not in blocked_titles][:3]


def water_note(profile, waters):
    context = f"{profile.conditions} {profile.dietary_restrictions}".lower()
    limited = "fluid restriction" in context or "kidney" in context or "dialysis" in context
    if not waters:
        return "No fluid was recorded for this day. Missing entries are not counted as zero."
    plain = sum(item.amount_ml for item in waters if item.beverage == "water")
    other = sum(item.amount_ml for item in waters if item.beverage != "water")
    text = f"Plain water recorded: {plain} ml. Other drinks recorded: {other} ml. The total adds both."
    if limited:
        return text + " A prescribed fluid limit takes priority over a general suggestion to drink more."
    if profile.water_target_ml is None:
        return text + " No personal target is saved, so this is not compared with a universal amount."
    total = plain + other
    if total < profile.water_target_ml:
        return (
            text
            + f" The combined total is below the {profile.water_target_ml} ml target you set. Plain water is the drink suggested here."
        )
    return text + f" The combined total meets the {profile.water_target_ml} ml target you set."


def split_terms(value):
    parts = re.split(r"[,;\n]", value or "")
    return [part.strip().lower() for part in parts if len(part.strip()) >= 3]


def _summary(foods, items, known, totals):
    if not foods:
        return "No food is saved for today."
    entry_word = "entry" if len(foods) == 1 else "entries"
    food_word = "food" if len(items) == 1 else "foods"
    text = f"{len(foods)} food {entry_word} saved, with {len(items)} {food_word} named: {', '.join(items)}."
    missing_weight = [item.name for item in foods if not item.grams]
    if missing_weight:
        text += " Add a weight in grams for " + ", ".join(missing_weight) + " before nutrients can be calculated."
    if not known:
        text += " No saved entry has both a weight and database nutrients, so protein, fibre, and energy are not totalled."
        return text
    bits = []
    for label, key, unit in (
        ("Energy", "energy_kcal", "kcal"),
        ("Protein", "protein_g", "g"),
        ("Carbohydrate", "carbohydrate_g", "g"),
        ("Fat", "fat_g", "g"),
        ("Fibre", "fibre_g", "g"),
    ):
        value = totals[key]
        if value is None:
            bits.append(f"{label.lower()} is not recorded for those entries")
        else:
            bits.append(f"{label.lower()} {value:g} {unit}")
    text += f" From {len(known)} entries with a weight and database nutrients: {', '.join(bits)}."
    left_out = len(foods) - len(known)
    if left_out:
        text += f" {left_out} entries are left out of that total because a weight or a database match is missing."
    return text


def _recipe_idea(recipe, foods, info):
    logged = ", ".join(info["foods_named"]) or "no foods"
    weight = "Weights are saved for some foods." if any(getattr(item, "grams", None) for item in foods) else "No gram weights are saved, so today's nutrients were not calculated."
    nutrition_note, source = _component_note(recipe["components"])
    return {
        "title": recipe["title"],
        "gap": recipe["gap"],
        "reason": (
            f"You logged {logged}. {weight} {recipe['gap']}. "
            "This is a variety idea for today, not a pattern over several days and not a finding that a nutrient is low."
        ),
        "details": f"Ingredients: {recipe['ingredients']} Preparation: {recipe['steps']}",
        "nutrition_note": nutrition_note,
        "source": source,
        "groups": recipe["groups"],
        "skip_if": set(recipe.get("skip_if") or ()),
    }


def _missing_idea(foods, info, likes):
    logged = ", ".join(info["foods_named"]) or "no foods"
    if not likes:
        gap = "Foods you like are not saved, so a specific dish was not chosen"
    else:
        gap = "None of the saved liked foods made a dish that fits today's log"
    missing = info["missing_weight"]
    weight = (
        "Add a weight in grams for " + ", ".join(missing) + "."
        if missing
        else "Nutrients were totalled only where a weight and a database match exist."
    )
    return {
        "title": "No dish chosen yet",
        "gap": gap,
        "reason": (
            f"You logged {logged}. {weight} {gap}. "
            "HealthLens will not guess a vegetable, protein, or fibre gap from one meal."
        ),
        "details": "Save foods you like on your profile, and add a weight in grams for today's foods, if you want a dish chosen from those likes.",
        "nutrition_note": "Nutrient values stay blank where a weight or a database match is missing. Missing values are not treated as zero.",
        "source": None,
        "groups": set(),
    }


def _water_idea(profile, info):
    total = (info["plain_ml"] or 0) + (info["other_ml"] or 0)
    return {
        "title": "Plain water",
        "gap": f"Recorded drinks are below the {profile.water_target_ml} ml target you set",
        "reason": (
            f"Plain water recorded: {info['plain_ml']} ml. Other drinks recorded: {info['other_ml']} ml. "
            f"Together that is {total} ml, below the {profile.water_target_ml} ml target saved on your profile."
        ),
        "details": "Drink plain water with a meal. This uses your saved target. It does not set a new amount.",
        "nutrition_note": "No nutrient value is calculated for water.",
        "source": None,
        "groups": {"water", "vegan"},
    }


def _component_note(queries):
    if not queries:
        return (
            "This dish is not in the saved USDA food list, so no calorie or nutrient total is shown.",
            None,
        )
    lines = []
    sources = []
    for query in queries:
        matches = search_local(query)
        if not matches:
            lines.append(f"{query}: nutrient information is not in the saved food list.")
            continue
        food = matches[0]
        sources.append(food)
        parts = []
        for key, label in (
            ("energy_kcal", "kcal"),
            ("protein_g", "g protein"),
            ("carbohydrate_g", "g carbohydrate"),
            ("fat_g", "g fat"),
            ("fibre_g", "g fibre"),
        ):
            value = food["per_100g"].get(key)
            if value is None:
                parts.append(f"{label} not recorded")
            else:
                parts.append(f"{_number(value)} {label}")
        lines.append(f"{food['name']}: {', '.join(parts)} per 100 g.")
    note = " ".join(lines)
    note += " No serving weight is set for this suggestion, so these figures are not multiplied into a dish total."
    if not sources:
        return note, None
    first = sources[0]
    extra = " ".join(f"{item['name']} {item['url']}" for item in sources)
    return note, {
        "organization": first["source"],
        "title": first["name"] if len(sources) == 1 else "Food composition, per 100 g",
        "url": first["url"],
        "relevant_text": extra,
        "limitation": "Per 100 g of the named food. This is not a calculated serving of the suggested dish.",
    }


def _blocked(idea, blocked_titles, blocked_terms, flags, preference):
    if idea["title"].lower() in blocked_titles:
        return True
    if flags & set(idea.get("skip_if") or ()):
        return True
    groups = idea.get("groups") or set()
    if "fluid_limit" in flags and "water" in groups:
        return True
    if preference == "vegan" and groups & {"dairy", "egg", "meat"}:
        return True
    if preference == "vegetarian" and groups & {"meat", "fish"}:
        return True
    haystack = f"{idea['title']} {idea.get('details', '')} {idea.get('gap', '')}".lower()
    return any(term and term in haystack for term in blocked_terms)


def _likes(likes, words):
    wanted = {_canon(word) for word in words}
    return bool(likes & wanted or likes & set(words))


def _logged_any(logged, words):
    wanted = {_canon(word) for word in words}
    return bool(logged & wanted or logged & set(words))


def _distinct_items(foods):
    seen = []
    keys = set()
    for entry in foods:
        for item in _items_in_name(entry.name):
            key = _canon(item)
            if key in keys:
                continue
            keys.add(key)
            seen.append(item)
    return seen


def _items_in_name(name):
    cleaned = _clean_token(name or "")
    if not cleaned:
        return []
    parts = re.split(r"\s*(?:,|&|\+|\/|\band\b|\bwith\b)\s*", cleaned, flags=re.IGNORECASE)
    items = []
    for part in parts:
        part = _clean_token(part)
        if not part:
            continue
        sides = [side.strip() for side in part.split("-")]
        if len(sides) == 2 and all(_known_food_word(side) for side in sides):
            items.extend(sides)
        else:
            items.append(part)
    return [item for item in items if item.lower() not in _SKIP_TOKENS]


def _known_food_word(word):
    token = re.sub(r"[^a-z]", "", word.lower())
    return token in _FOOD_WORDS or _canon(token) in _FOOD_WORDS


def _clean_token(value):
    text = re.sub(r"^\d+(?:\.\d+)?\s*(?:x\s*)?", "", (value or "").strip(), flags=re.IGNORECASE)
    return text.strip(" .-")


def _canon(value):
    token = re.sub(r"[^a-z]", "", (value or "").lower())
    return _CANON.get(token, token)


def _has(text, words):
    return any(word in text for word in words)


def _sum(items, field):
    values = [getattr(item, field) for item in items if getattr(item, field) is not None]
    if not values:
        return None
    return round(sum(values), 1)


def _number(value):
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return f"{number:g}"
