from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.database import Session
from app.http import current_user, error, optional_float
from app.models import UserProfile

profile_bp = Blueprint("profile", __name__)
_PREFERENCES = {"", "vegetarian", "non-vegetarian", "vegan"}


@profile_bp.get("")
@jwt_required()
def get_profile():
    user, failure = current_user()
    if failure:
        return failure
    return jsonify(_profile_json(user))


@profile_bp.put("")
@jwt_required()
def update_profile():
    user, failure = current_user()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    profile = user.profile or UserProfile(user_id=user.id)
    if user.profile is None:
        Session.add(profile)

    preference = str(payload.get("dietary_preference", profile.dietary_preference) or "").strip().lower()
    if preference not in _PREFERENCES:
        return error("Dietary preference must be vegetarian, non-vegetarian, vegan, or blank.", 400)

    try:
        age = _optional_int(payload.get("age", profile.age), 1, 120, "Age")
        height = _optional_number(payload.get("height_cm", profile.height_cm), 50, 250, "Height")
        weight = _optional_number(payload.get("weight_kg", profile.weight_kg), 2, 400, "Weight")
        target = _optional_int(payload.get("water_target_ml", profile.water_target_ml), 250, 6000, "Water target")
    except ValueError as exc:
        return error(str(exc), 400)

    profile.name = str(payload.get("name", profile.name) or "").strip()[:120]
    profile.age = age
    profile.height_cm = height
    profile.weight_kg = weight
    profile.dietary_preference = preference
    profile.food_likes = str(payload.get("food_likes", profile.food_likes) or "")[:2000]
    profile.food_dislikes = str(payload.get("food_dislikes", profile.food_dislikes) or "")[:2000]
    profile.allergies = str(payload.get("allergies", profile.allergies) or "")[:2000]
    profile.conditions = str(payload.get("conditions", profile.conditions) or "")[:2000]
    profile.dietary_restrictions = str(payload.get("dietary_restrictions", profile.dietary_restrictions) or "")[:2000]
    profile.health_goals = str(payload.get("health_goals", profile.health_goals) or "")[:2000]
    profile.language = str(payload.get("language", profile.language) or "")[:40]
    profile.time_zone = str(payload.get("time_zone", profile.time_zone) or "")[:80]
    profile.water_target_ml = target
    Session.commit()
    return jsonify(_profile_json(user))


def _profile_json(user):
    profile = user.profile
    if profile is None:
        return {"email": user.email}
    return {
        "email": user.email,
        "name": profile.name,
        "age": profile.age,
        "height_cm": profile.height_cm,
        "weight_kg": profile.weight_kg,
        "dietary_preference": profile.dietary_preference,
        "food_likes": profile.food_likes,
        "food_dislikes": profile.food_dislikes,
        "allergies": profile.allergies,
        "conditions": profile.conditions,
        "dietary_restrictions": profile.dietary_restrictions,
        "health_goals": profile.health_goals,
        "language": profile.language,
        "time_zone": profile.time_zone,
        "water_target_ml": profile.water_target_ml,
    }


def _optional_int(value, low, high, label):
    if value is None or value == "":
        return None
    number = int(value)
    if number < low or number > high:
        raise ValueError(f"{label} must be between {low} and {high}.")
    return number


def _optional_number(value, low, high, label):
    if value is None or value == "":
        return None
    number = optional_float(value)
    if number < low or number > high:
        raise ValueError(f"{label} must be between {low} and {high}.")
    return number
