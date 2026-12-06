import json
import os
import re

from app.services.nutrition import scale, search_local

_NUMBER_WORDS = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "ek": 1,
    "do": 2,
    "teen": 3,
    "char": 4,
    "paanch": 5,
}
_MEALS = (
    ("breakfast", "breakfast"),
    ("morning", "breakfast"),
    ("lunch", "lunch"),
    ("dinner", "dinner"),
    ("supper", "dinner"),
    ("snack", "snack"),
)
_FILLER = {
    "i", "ate", "had", "have", "eaten", "eat", "for", "the", "some", "of", "my",
    "thinnanu", "tinna", "thinnan", "tinnanu", "na", "lo", "mein", "me", "today",
    "just", "only", "and", "with", "please", "around", "about",
    "litre", "litres", "liter", "liters", "hour", "hours",
}
_UNITS = {
    "piece": "pieces",
    "pieces": "pieces",
    "pc": "pieces",
    "pcs": "pieces",
    "bowl": "bowl",
    "bowls": "bowl",
    "plate": "plate",
    "plates": "plate",
    "cup": "cup",
    "cups": "cup",
    "glass": "glass",
    "glasses": "glass",
    "spoon": "spoon",
    "spoons": "spoon",
    "tablespoon": "tablespoon",
    "tbsp": "tablespoon",
    "gram": "g",
    "grams": "g",
    "g": "g",
    "ml": "ml",
}
_PROTEIN = ("egg", "dal", "lentil", "curd", "dahi", "chicken", "paneer", "fish")
_VEG = ("palak", "spinach", "vegetable", "sabzi", "sambar", "salad", "beans")


def interpret_meal(text, draft=None, answer=None):
    transcript = _latinize(" ".join(str(text or "").split()))
    if answer and isinstance(draft, dict):
        return _apply_answer(transcript, draft, answer)
    meal = _meal_type(transcript)
    foods = _foods_from_text(transcript, meal)
    heard = _daily_fields(transcript)
    question = _one_question(foods)
    return _pack(transcript, meal, foods, question, heard)


def accept_model_foods(transcript, payload):
    """Keep a local model's foods only when each name and quantity is in the transcript."""
    if not isinstance(payload, dict):
        return None
    foods = payload.get("foods")
    if not isinstance(foods, list) or not foods:
        return None
    lowered = transcript.lower()
    accepted = []
    for item in foods:
        if not isinstance(item, dict):
            return None
        name = " ".join(str(item.get("name") or "").split()).strip(" .")
        if len(name) < 2 or name.lower() not in lowered:
            return None
        quantity = item.get("quantity")
        if quantity is not None:
            try:
                quantity = float(quantity)
            except (TypeError, ValueError):
                return None
            if quantity <= 0 or str(int(quantity)) not in lowered and _number_word(quantity) not in lowered:
                return None
        else:
            quantity = None
        unit = item.get("unit")
        unit = _UNITS.get(str(unit or "").lower())
        if quantity is None:
            portion = "unknown"
            quantity_text = ""
            unit = None
        else:
            portion = "stated"
            if unit is None:
                unit = "pieces"
            quantity_text = f"{_trim_number(quantity)} {unit}"
        accepted.append(_food(name, quantity, unit, portion, quantity_text))
    meal = payload.get("meal_type")
    meal = meal if meal in {value for _, value in _MEALS} and _meal_word_present(transcript, meal) else _meal_type(transcript)
    return _pack(transcript, meal, accepted, _one_question(accepted), _daily_fields(transcript))


def local_model_foods(transcript):
    model = _model_name()
    if not model or not transcript.strip():
        return None
    base = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    try:
        import requests

        response = requests.post(
            f"{base}/api/chat",
            json={
                "model": model,
                "stream": False,
                "format": "json",
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Extract foods the user actually named. Return JSON with meal_type and foods. "
                            "meal_type is breakfast, lunch, dinner, snack, or null. "
                            "Each food has name, quantity, and unit. quantity is null when no number was spoken. "
                            "Never add a food or a number that is not in the sentence."
                        ),
                    },
                    {"role": "user", "content": transcript},
                ],
            },
            timeout=12,
        )
        response.raise_for_status()
        content = response.json().get("message", {}).get("content") or ""
        return accept_model_foods(transcript, _json_object(content))
    except Exception:
        return None


def meal_insight(names, confirmed_name=None):
    cleaned = [name.strip() for name in names if name and name.strip()]
    if not cleaned:
        return "No food is saved for this day, so there is no meal note."
    text = " ".join(name.lower() for name in cleaned)
    bits = []
    protein = [name for name in cleaned if any(word in name.lower() for word in _PROTEIN)]
    if protein:
        shown = ", ".join(protein[:3])
        bits.append(f"Protein in today's log is named in {shown}.")
    if not any(word in text for word in _VEG):
        bits.append("A vegetable side such as palak or sambar is not in today's saved meals.")
    if confirmed_name:
        bits.append(
            f"A confirmed result on file is {confirmed_name}. This note does not treat food as treatment for that result."
        )
    bits.append("Foods without a reliable gram weight are left out of the nutrition total. This is not a diagnosis.")
    return " ".join(bits)


_SCRIPT = (
    ("మరియు", " and "),
    ("और", " and "),
    ("ఇడ్లీ", "idli"),
    ("ఇడ్లి", "idli"),
    ("సాంబార్", "sambar"),
    ("సాంబర్", "sambar"),
    ("రోటీ", "roti"),
    ("రొట్టె", "roti"),
    ("దాల్", "dal"),
    ("పప్పు", "dal"),
    ("అన్నం", "rice"),
    ("గుడ్డు", "egg"),
    ("పెరుగు", "curd"),
    ("మూడు", "3"),
    ("రెండు", "2"),
    ("ఒక", "1"),
    ("లంచ్", "lunch"),
    ("డిన్నర్", "dinner"),
    ("रोटी", "roti"),
    ("दाल", "dal"),
    ("चावल", "rice"),
    ("अंडा", "egg"),
    ("अण्डा", "egg"),
    ("दही", "curd"),
    ("इडली", "idli"),
    ("सांभर", "sambar"),
    ("एक", "1"),
    ("दो", "2"),
    ("तीन", "3"),
    ("लंच", "lunch"),
    ("दोपहर", "lunch"),
    ("रात", "dinner"),
    ("नाश्ता", "breakfast"),
    ("चपाती", "chapati"),
    ("डोसा", "dosa"),
    ("पोहा", "poha"),
    ("उपमा", "upma"),
    ("चिकन", "chicken"),
    ("पालक", "palak"),
    ("केला", "banana"),
    ("सेब", "apple"),
    ("चार", "4"),
    ("पांच", "5"),
    ("कप", "cup"),
    ("कटोरी", "bowl"),
    ("దోసె", "dosa"),
    ("అట్టు", "dosa"),
    ("పోహా", "poha"),
    ("ఉప్మా", "upma"),
    ("చపాతీ", "chapati"),
    ("పాలకూర", "palak"),
    ("అరటిపండు", "banana"),
    ("కప్పు", "cup"),
    ("గిన్నె", "bowl"),
    ("నాలుగు", "4"),
    ("ఐదు", "5"),
)


def _latinize(text):
    for source, target in _SCRIPT:
        text = text.replace(source, f" {target} ")
    return " ".join(text.split())


def _pack(transcript, meal, foods, question, heard):
    return {
        "transcript": transcript,
        "meal_type": meal,
        "foods": foods,
        "question": question,
        "daily": heard,
    }


def _apply_answer(transcript, draft, answer):
    foods = []
    for item in draft.get("foods") or []:
        if not isinstance(item, dict):
            continue
        name = " ".join(str(item.get("name") or "").split())
        if len(name) < 2 or name.lower() not in transcript.lower():
            continue
        foods.append(_food(
            name,
            item.get("quantity"),
            item.get("unit"),
            "stated" if item.get("portion_status") == "stated" and item.get("quantity") is not None else "unknown",
            str(item.get("quantity_text") or ""),
        ))
    target = next((item for item in foods if item["portion_status"] != "stated"), None)
    if target is not None:
        quantity, unit = _quantity_and_unit(answer)
        if quantity is not None:
            target["quantity"] = quantity
            target["unit"] = unit or "pieces"
            target["portion_status"] = "stated"
            target["quantity_text"] = " ".join(str(answer or "").split())[:120]
            target.update(_nutrition_fields(target["name"], target["quantity"], target["unit"]))
    meal = draft.get("meal_type") if draft.get("meal_type") in {value for _, value in _MEALS} else _meal_type(transcript)
    heard = draft.get("daily") if isinstance(draft.get("daily"), dict) else _daily_fields(transcript)
    return _pack(transcript, meal, foods, None, heard)


def _foods_from_text(text, meal):
    body = text
    for word, _value in _MEALS:
        body = re.sub(rf"\b{word}\b", " ", body, flags=re.IGNORECASE)
    body = re.sub(r"\b(drank|drunk|water|slept|sleep|walked|walking|steps)\b", " ", body, flags=re.IGNORECASE)
    parts = re.split(r",|\band\b|\bwith\b", body, flags=re.IGNORECASE)
    foods = []
    seen = set()
    for part in parts:
        parsed = _parse_chunk(part)
        if parsed is None:
            continue
        key = parsed["name"].lower()
        if key in seen:
            continue
        seen.add(key)
        foods.append(parsed)
    return foods


def _parse_chunk(part):
    tokens = [token.strip(" .") for token in part.lower().split()]
    tokens = [token for token in tokens if re.fullmatch(r"[a-z0-9]+", token or "")]
    tokens = [token for token in tokens if token and token not in _FILLER and token not in {word for word, _value in _MEALS}]
    if not tokens:
        return None
    quantity = None
    if _as_number(tokens[0]) is not None:
        quantity = _as_number(tokens[0])
        tokens = tokens[1:]
    unit = None
    if tokens and tokens[0] in _UNITS:
        unit = _UNITS[tokens[0]]
        tokens = tokens[1:]
    if tokens and tokens[0] in {"of", "medium", "small", "large"}:
        if tokens[0] in _UNITS:
            unit = _UNITS[tokens[0]]
        tokens = [token for token in tokens[1:] if token not in {"of", "medium", "small", "large"}]
        if tokens and tokens[0] in _UNITS:
            unit = _UNITS[tokens[0]]
            tokens = tokens[1:]
    name = " ".join(token for token in tokens if token not in _FILLER).strip()
    if len(name) < 2 or name in _UNITS:
        return None
    if quantity is None:
        return _food(name, None, None, "unknown", "")
    if unit is None:
        unit = "pieces"
    return _food(name, quantity, unit, "stated", f"{_trim_number(quantity)} {unit}")


def _food(name, quantity, unit, portion, quantity_text):
    try:
        quantity = None if quantity is None else float(quantity)
    except (TypeError, ValueError):
        quantity = None
        portion = "unknown"
        unit = None
        quantity_text = ""
    if quantity is not None and quantity <= 0:
        quantity = None
        portion = "unknown"
    item = {
        "name": name[:80],
        "quantity": _trim_number(quantity) if quantity is not None else None,
        "unit": unit,
        "portion_status": "stated" if portion == "stated" and quantity is not None else "unknown",
        "quantity_text": quantity_text[:120],
    }
    item.update(_nutrition_fields(item["name"], item["quantity"], item["unit"]))
    return item


def saved_nutrients(name, quantity, unit, portion_status):
    if portion_status != "stated":
        quantity = None
    fields = _nutrition_fields(name, quantity, unit)
    source = "manual"
    if fields.get("grams") and fields.get("match"):
        source = "estimated" if fields["nutrition_status"] == "estimated" else "database"
    return fields, source


def _nutrition_fields(name, quantity=None, unit=None):
    match = _match_food(name)
    empty = {
        "match": None,
        "grams": None,
        "nutrition_status": "not_available",
        "nutrition_note": "Not available. No reliable database match.",
        "energy_kcal": None,
        "protein_g": None,
        "carbohydrate_g": None,
        "fat_g": None,
        "fibre_g": None,
    }
    if match is None:
        return empty
    listed = {
        "code": match["code"],
        "name": match["name"],
        "source": match["source"],
        "per_100g": match["per_100g"],
    }
    grams, basis, label = _portion_grams(match, quantity, unit)
    if basis is None:
        return {
            **empty,
            "match": listed,
            "nutrition_status": "per_100g_only",
            "nutrition_note": (
                f"Matched to {match['source']}: {match['name']}. "
                "Nutrients are published per 100 g. No published weight matches this portion, so they are not totalled."
            ),
        }
    scaled = {key: scale(match["per_100g"].get(key), grams) for key in ("energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "fibre_g")}
    if basis == "stated":
        note = f"Stated weight {grams:g} g, matched to {match['source']}: {match['name']}."
        status = "calculated"
    else:
        note = f"Estimated from {label}: {grams:g} g. This was not weighed. {match['source']}: {match['name']}."
        status = "estimated"
    return {"match": listed, "grams": grams, "nutrition_status": status, "nutrition_note": note, **scaled}


def _portion_grams(match, quantity, unit):
    if quantity is None:
        return None, None, ""
    if unit == "g":
        return round(float(quantity), 1), "stated", "stated gram weight"
    for portion in match.get("portions") or []:
        if portion.get("unit") == unit:
            return round(float(portion["grams"]) * float(quantity), 1), "estimated", portion.get("label") or unit
    return None, None, ""


def _match_food(name):
    direct = search_local(name)
    if len(direct) == 1:
        return direct[0]
    tokens = [token.rstrip("s") for token in re.findall(r"[a-z]{3,}", name.lower())]
    hits = []
    for token in tokens:
        found = search_local(token)
        if len(found) == 1:
            hits.append(found[0])
    codes = {item["code"] for item in hits}
    if len(codes) == 1:
        return hits[0]
    return None


def _one_question(foods):
    missing = next((item for item in foods if item["portion_status"] != "stated"), None)
    if missing is None:
        return None
    return f"How much {missing['name']} did you have?"


def _meal_type(text):
    lowered = text.lower()
    for word, meal in _MEALS:
        if re.search(rf"\b{word}\b", lowered):
            return meal
    return None


def _meal_word_present(text, meal):
    lowered = text.lower()
    return any(re.search(rf"\b{word}\b", lowered) for word, value in _MEALS if value == meal)


def _daily_fields(text):
    lowered = text.lower().replace(",", "")
    water = None
    water_text = ""
    water_match = re.search(r"(\d+(?:\.\d+)?|one|two|three|four|five)\s*(litres|liters|litre|liter|l)\b", lowered)
    ml_match = re.search(r"(\d+)\s*ml\b", lowered)
    if "water" in lowered and water_match:
        water = int(round(_as_number(water_match.group(1)) * 1000))
        water_text = water_match.group(0)
    elif "water" in lowered and ml_match:
        water = int(ml_match.group(1))
        water_text = ml_match.group(0)
    if water is not None and (water < 1 or water > 5000):
        water = None
        water_text = ""
    steps = None
    steps_match = re.search(r"(\d+)\s*steps\b", lowered)
    if steps_match:
        steps = int(steps_match.group(1))
        if steps < 1 or steps > 200000:
            steps = None
    sleep_note = ""
    sleep_match = re.search(r"(\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten)\s*hours?\b", lowered)
    if sleep_match and re.search(r"\b(slept|sleep)\b", lowered):
        sleep_note = (
            f"{sleep_match.group(0)} of sleep was heard. "
            "A start and end time were not said, so sleep is not prepared for saving."
        )
    return {"water_ml": water, "water_text": water_text, "steps": steps, "sleep_note": sleep_note}


def _quantity_and_unit(answer):
    tokens = [token.strip(" .") for token in str(answer or "").lower().split()]
    quantity = None
    unit = None
    for token in tokens:
        if quantity is None and _as_number(token) is not None:
            quantity = _as_number(token)
        if token in _UNITS:
            unit = _UNITS[token]
    return quantity, unit


def _as_number(token):
    if token is None:
        return None
    token = str(token).replace(",", "").lower()
    if token in _NUMBER_WORDS:
        return _NUMBER_WORDS[token]
    if re.fullmatch(r"\d+(?:\.\d+)?", token):
        value = float(token)
        return int(value) if value.is_integer() else value
    return None


def _trim_number(value):
    if value is None:
        return None
    value = float(value)
    if value.is_integer():
        return int(value)
    return round(value, 2)


def _number_word(value):
    for word, number in _NUMBER_WORDS.items():
        if number == value and word not in {"a", "an"}:
            return word
    return ""


_FOUND_MODEL = {"ready": False, "name": ""}


def _model_name():
    configured = os.environ.get("OLLAMA_MODEL", "").strip()
    if configured:
        return configured
    if _FOUND_MODEL["ready"]:
        return _FOUND_MODEL["name"]
    _FOUND_MODEL["ready"] = True
    base = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    try:
        import requests

        response = requests.get(f"{base}/api/tags", timeout=1)
        response.raise_for_status()
        names = [item.get("name") for item in response.json().get("models") or [] if item.get("name")]
        _FOUND_MODEL["name"] = names[0] if names else ""
    except Exception:
        _FOUND_MODEL["name"] = ""
    return _FOUND_MODEL["name"]


def _json_object(content):
    start = content.find("{")
    end = content.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(content[start : end + 1])
    except json.JSONDecodeError:
        return None
