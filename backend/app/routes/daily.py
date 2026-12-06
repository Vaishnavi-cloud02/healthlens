from datetime import datetime, timedelta
import time

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.database import Session
from app.http import current_user, error, optional_float, parse_day
from app.models import DailyCheckin, DailySummary, FoodEntry, MedicalTestResult, WaterEntry
from app.routes.activity import day_summary
from app.services.activity import describe_day
from app.services.food_speech import interpret_meal, local_model_foods, meal_insight, saved_nutrients
from app.services.nutrition import scale, search_foods
from app.services.recommendations import water_note

daily_bp = Blueprint("daily", __name__)
_MEALS = {"breakfast", "lunch", "dinner", "snack"}
_DRINKS = {"water", "other"}
_RECENT_UTTERANCES = {}


@daily_bp.get("/food/search")
@jwt_required()
def search():
    user, failure = current_user()
    if failure:
        return failure
    try:
        products = search_foods(request.args.get("q") or "")
    except Exception:
        return error("The food database could not be reached. You can still save the food without nutrient numbers.", 503)
    return jsonify({"products": products})


@daily_bp.get("/food")
@jwt_required()
def list_food():
    user, failure = current_user()
    if failure:
        return failure
    day = parse_day(request.args.get("date"))
    if day is None:
        return error("Use a date in YYYY-MM-DD form.", 400)
    entries = (
        Session.query(FoodEntry)
        .filter_by(user_id=user.id, log_date=day)
        .order_by(FoodEntry.created_at.asc())
        .all()
    )
    return jsonify({
        "date": day.isoformat(),
        "entries": [_food_json(item) for item in entries],
        "totals": _totals(entries),
        "insight": meal_insight([item.name for item in entries], _confirmed_name(user.id)),
    })


@daily_bp.post("/food/interpret")
@jwt_required()
def interpret_food():
    user, failure = current_user()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    text = str(payload.get("text") or "")
    if len(text.strip()) < 2:
        return error("Nothing was heard to interpret.", 400)
    draft = payload.get("draft") if isinstance(payload.get("draft"), dict) else None
    answer = str(payload.get("answer") or "").strip()
    if answer:
        result = interpret_meal(text, draft=draft, answer=answer)
    else:
        result = local_model_foods(text) or interpret_meal(text)
    return jsonify(result)


@daily_bp.post("/food/confirm")
@jwt_required()
def confirm_food():
    user, failure = current_user()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    meal = str(payload.get("meal_type") or "").strip().lower()
    if meal not in _MEALS:
        return error("Choose breakfast, lunch, dinner, or snack.", 400)
    day = parse_day(payload.get("date"))
    if day is None:
        return error("Use a date in YYYY-MM-DD form.", 400)
    foods = payload.get("foods")
    if not isinstance(foods, list) or not foods:
        return error("There is no food to save.", 400)
    utterance_key = str(payload.get("utterance_key") or "")[:80]
    remembered = _remembered(user.id, utterance_key)
    if remembered is not None:
        return jsonify({"entries": remembered, "duplicate": True, "insight": meal_insight([item["name"] for item in remembered], _confirmed_name(user.id))})
    saved = []
    skipped = False
    for item in foods:
        if not isinstance(item, dict):
            continue
        name = " ".join(str(item.get("name") or "").split())
        if len(name) < 2:
            continue
        quantity_text = str(item.get("quantity_text") or "")[:120]
        fields, nutrient_source = saved_nutrients(name, item.get("quantity"), item.get("unit"), item.get("portion_status"))
        if _recent_same(user.id, day, meal, name, quantity_text):
            skipped = True
            continue
        entry, failure = _save_food(user, {
            "date": day.isoformat(),
            "name": name,
            "meal_type": meal,
            "grams": fields.get("grams"),
            "quantity_text": quantity_text,
            "product_code": (fields.get("match") or {}).get("code") if isinstance(fields.get("match"), dict) else "",
            "per_100g": (fields.get("match") or {}).get("per_100g") if fields.get("grams") else None,
            "nutrient_source": nutrient_source,
        })
        if failure:
            return failure
        saved.append(entry)
    if not saved and not skipped:
        return error("There is no food to save.", 400)
    if utterance_key and saved:
        _RECENT_UTTERANCES[(user.id, utterance_key)] = (time.time(), [_food_json(item) for item in saved])
    names = [item.name for item in Session.query(FoodEntry).filter_by(user_id=user.id, log_date=day).all()]
    return jsonify({
        "entries": [_food_json(item) for item in saved],
        "duplicate": skipped and not saved,
        "insight": meal_insight(names, _confirmed_name(user.id)),
    }), 201


@daily_bp.post("/food")
@jwt_required()
def add_food():
    user, failure = current_user()
    if failure:
        return failure
    entry, failure = _save_food(user, request.get_json(silent=True) or {})
    if failure:
        return failure
    return jsonify(_food_json(entry)), 201


@daily_bp.delete("/food/<int:entry_id>")
@jwt_required()
def delete_food(entry_id):
    user, failure = current_user()
    if failure:
        return failure
    entry = Session.get(FoodEntry, entry_id)
    if entry is None or entry.user_id != user.id:
        return error("That food entry was not found.", 404)
    Session.delete(entry)
    Session.commit()
    return jsonify({"status": "ok"})


@daily_bp.get("/water")
@jwt_required()
def list_water():
    user, failure = current_user()
    if failure:
        return failure
    day = parse_day(request.args.get("date"))
    if day is None:
        return error("Use a date in YYYY-MM-DD form.", 400)
    entries = Session.query(WaterEntry).filter_by(user_id=user.id, log_date=day).order_by(WaterEntry.logged_at.asc()).all()
    return jsonify(
        {
            "date": day.isoformat(),
            "entries": [_water_json(item) for item in entries],
            "target_ml": user.profile.water_target_ml if user.profile else None,
            "note": water_note(user.profile, entries) if user.profile else "",
        }
    )


@daily_bp.post("/water")
@jwt_required()
def add_water():
    user, failure = current_user()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    day = parse_day(payload.get("date"))
    if day is None:
        return error("Use a date in YYYY-MM-DD form.", 400)
    try:
        amount = int(payload.get("amount_ml"))
    except (TypeError, ValueError):
        return error("Enter an amount in millilitres.", 400)
    if amount < 1 or amount > 5000:
        return error("Amount must be between 1 and 5000 ml.", 400)
    beverage = str(payload.get("beverage") or "water").lower()
    if beverage not in _DRINKS:
        return error("Record the drink as water or other.", 400)
    entry = WaterEntry(user_id=user.id, log_date=day, amount_ml=amount, beverage=beverage, source="manual")
    Session.add(entry)
    Session.commit()
    return jsonify(_water_json(entry)), 201


@daily_bp.delete("/water/<int:entry_id>")
@jwt_required()
def delete_water(entry_id):
    user, failure = current_user()
    if failure:
        return failure
    entry = Session.get(WaterEntry, entry_id)
    if entry is None or entry.user_id != user.id:
        return error("That water entry was not found.", 404)
    Session.delete(entry)
    Session.commit()
    return jsonify({"status": "ok"})


@daily_bp.get("/checkins")
@jwt_required()
def get_checkin():
    user, failure = current_user()
    if failure:
        return failure
    day = parse_day(request.args.get("date"))
    if day is None:
        return error("Use a date in YYYY-MM-DD form.", 400)
    return jsonify(_checkin_body(user, day))


@daily_bp.post("/checkins")
@jwt_required()
def submit_checkin():
    user, failure = current_user()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    day = parse_day(payload.get("date"))
    if day is None:
        return error("Use a date in YYYY-MM-DD form.", 400)
    checkin = Session.query(DailyCheckin).filter_by(user_id=user.id, log_date=day).one_or_none()
    if checkin is None:
        checkin = DailyCheckin(user_id=user.id, log_date=day)
        Session.add(checkin)
    else:
        from app.models import utcnow

        checkin.submitted_at = utcnow()
    summary_text = _summary_text(user, day)
    summary = Session.query(DailySummary).filter_by(user_id=user.id, log_date=day).one_or_none()
    if summary is None:
        Session.add(DailySummary(user_id=user.id, log_date=day, body=summary_text))
    else:
        summary.body = summary_text
    Session.commit()
    return jsonify(_checkin_body(user, day))


def _checkin_body(user, day):
    foods = Session.query(FoodEntry).filter_by(user_id=user.id, log_date=day).all()
    waters = Session.query(WaterEntry).filter_by(user_id=user.id, log_date=day).all()
    checkin = Session.query(DailyCheckin).filter_by(user_id=user.id, log_date=day).one_or_none()
    summary = Session.query(DailySummary).filter_by(user_id=user.id, log_date=day).one_or_none()
    activity = day_summary(user.id, day)
    return {
        "date": day.isoformat(),
        "submitted": checkin is not None,
        "submitted_at": checkin.submitted_at.isoformat() if checkin else None,
        "food_count": len(foods),
        "water_count": len(waters),
        "steps": activity["steps"],
        "sleep_minutes": activity["sleep_minutes"],
        "exercise_minutes": activity["exercise_minutes"],
        "activity": describe_day(activity),
        "summary": summary.body if summary else "",
    }


def _summary_text(user, day):
    foods = Session.query(FoodEntry).filter_by(user_id=user.id, log_date=day).all()
    waters = Session.query(WaterEntry).filter_by(user_id=user.id, log_date=day).all()
    known = [item for item in foods if item.nutrient_source == "database"]
    parts = [f"On {day.isoformat()} you saved {len(foods)} food entries."]
    if known:
        energy = _sum(known, "energy_kcal")
        protein = _sum(known, "protein_g")
        parts.append(
            f"Database nutrients were available for {len(known)} of them"
            f" (energy {_num(energy, 'kcal')}, protein {_num(protein, 'g')})."
        )
    elif foods:
        parts.append("None of those entries has database nutrients, so intake was not totalled.")
    else:
        parts.append("No food was logged. That is left blank, not counted as zero.")
    if waters:
        plain = sum(item.amount_ml for item in waters if item.beverage == "water")
        other = sum(item.amount_ml for item in waters if item.beverage != "water")
        parts.append(f"Plain water {plain} ml. Other drinks {other} ml.")
    else:
        parts.append("No water was logged.")
    parts.append(describe_day(day_summary(user.id, day)))
    return " ".join(parts)


def _save_food(user, payload):
    name = str(payload.get("name") or "").strip()
    meal = str(payload.get("meal_type") or "").strip().lower()
    if len(name) < 2:
        return None, error("Enter the food name.", 400)
    if meal not in _MEALS:
        return None, error("Choose breakfast, lunch, dinner, or snack.", 400)
    day = parse_day(payload.get("date"))
    if day is None:
        return None, error("Use a date in YYYY-MM-DD form.", 400)
    try:
        grams = optional_float(payload.get("grams"))
    except ValueError as exc:
        return None, error(str(exc), 400)
    if grams is not None and (grams <= 0 or grams > 2000):
        return None, error("Portion weight must be between 1 and 2000 grams.", 400)
    per_100g = payload.get("per_100g") if isinstance(payload.get("per_100g"), dict) else None
    nutrients = {key: None for key in ("energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "fibre_g")}
    source = "manual"
    if per_100g and grams is not None:
        source = "estimated" if payload.get("nutrient_source") == "estimated" else "database"
        for key in nutrients:
            try:
                nutrients[key] = scale(optional_float(per_100g.get(key)), grams)
            except ValueError:
                nutrients[key] = None
    entry = FoodEntry(
        user_id=user.id,
        log_date=day,
        eaten_at=datetime.now(),
        meal_type=meal,
        name=name[:200],
        quantity_text=str(payload.get("quantity_text") or "")[:120],
        grams=grams,
        ingredients=str(payload.get("ingredients") or "")[:2000],
        product_code=str(payload.get("product_code") or "")[:40],
        nutrient_source=source,
        **nutrients,
    )
    Session.add(entry)
    Session.commit()
    return entry, None


def _remembered(user_id, key):
    if not key:
        return None
    found = _RECENT_UTTERANCES.get((user_id, key))
    if found is None:
        return None
    saved_at, entries = found
    if time.time() - saved_at > 600:
        _RECENT_UTTERANCES.pop((user_id, key), None)
        return None
    return entries


def _recent_same(user_id, day, meal, name, quantity_text):
    cutoff = datetime.now() - timedelta(seconds=15)
    rows = Session.query(FoodEntry).filter_by(user_id=user_id, log_date=day, meal_type=meal, name=name[:200]).all()
    return any(row.quantity_text == quantity_text and row.created_at and row.created_at >= cutoff for row in rows)


def _confirmed_name(user_id):
    result = (
        Session.query(MedicalTestResult)
        .filter_by(user_id=user_id, confirmed=True)
        .order_by(MedicalTestResult.id.desc())
        .first()
    )
    return result.test_name if result else None


def _food_json(entry):
    return {
        "id": entry.id,
        "date": entry.log_date.isoformat(),
        "eaten_at": entry.eaten_at.isoformat(timespec="minutes") if entry.eaten_at else None,
        "meal_type": entry.meal_type,
        "name": entry.name,
        "quantity_text": entry.quantity_text,
        "grams": entry.grams,
        "ingredients": entry.ingredients,
        "product_code": entry.product_code,
        "nutrient_source": entry.nutrient_source,
        "energy_kcal": entry.energy_kcal,
        "protein_g": entry.protein_g,
        "carbohydrate_g": entry.carbohydrate_g,
        "fat_g": entry.fat_g,
        "fibre_g": entry.fibre_g,
        "source_label": _source_label(entry),
    }


def _source_label(entry):
    if entry.nutrient_source != "database":
        return ""
    if (entry.product_code or "").startswith("usda:"):
        return "USDA FoodData Central"
    return "Open Food Facts"


def _water_json(entry):
    return {
        "id": entry.id,
        "date": entry.log_date.isoformat(),
        "logged_at": entry.logged_at.isoformat() if entry.logged_at else None,
        "amount_ml": entry.amount_ml,
        "beverage": entry.beverage,
        "source": entry.source,
    }


def _totals(entries):
    known = [item for item in entries if item.nutrient_source in {"database", "estimated"}]
    return {
        "entries": len(entries),
        "entries_with_database_nutrients": len(known),
        "entries_with_estimated_nutrients": len([item for item in entries if item.nutrient_source == "estimated"]),
        "energy_kcal": _sum(known, "energy_kcal"),
        "protein_g": _sum(known, "protein_g"),
        "carbohydrate_g": _sum(known, "carbohydrate_g"),
        "fat_g": _sum(known, "fat_g"),
        "fibre_g": _sum(known, "fibre_g"),
    }


def _sum(items, field):
    values = [getattr(item, field) for item in items if getattr(item, field) is not None]
    if not values:
        return None
    return round(sum(values), 1)


def _num(value, unit):
    if value is None:
        return f"not available {unit}"
    return f"{value:g} {unit}"
