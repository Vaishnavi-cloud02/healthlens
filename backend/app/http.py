from datetime import datetime

from flask import jsonify
from flask_jwt_extended import get_jwt_identity

from app.database import Session, database_ready
from app.models import User


def error(message, status):
    return jsonify({"status": "error", "message": message}), status


def current_user():
    if not database_ready():
        return None, error("The database is not available.", 503)
    identity = get_jwt_identity()
    try:
        user_id = int(identity)
    except (TypeError, ValueError):
        return None, error("Sign in again.", 401)
    user = Session.get(User, user_id)
    if user is None:
        return None, error("Sign in again.", 401)
    return user, None


def parse_day(value):
    if not value:
        return datetime.now().date()
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def optional_float(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Enter a number.") from exc


def database_error():
    if database_ready():
        return None
    return error("The database is not available.", 503)
