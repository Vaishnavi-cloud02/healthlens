import re

from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token, jwt_required
from werkzeug.security import check_password_hash, generate_password_hash

from app.database import Session
from app.http import current_user, database_error, error
from app.models import User, UserProfile

auth_bp = Blueprint("auth", __name__)
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@auth_bp.post("/register")
def register():
    failure = database_error()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    email = str(payload.get("email") or "").strip().lower()
    password = str(payload.get("password") or "")
    name = str(payload.get("name") or "").strip()
    if not _EMAIL.match(email):
        return error("Enter a valid email address.", 400)
    if len(password) < 8:
        return error("Use a password of at least 8 characters.", 400)
    if Session.query(User).filter_by(email=email).first():
        return error("An account with that email already exists.", 409)

    user = User(email=email, password_hash=generate_password_hash(password))
    Session.add(user)
    Session.flush()
    Session.add(UserProfile(user_id=user.id, name=name[:120]))
    Session.commit()
    return jsonify(_auth_body(user)), 201


@auth_bp.post("/login")
def login():
    failure = database_error()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    email = str(payload.get("email") or "").strip().lower()
    password = str(payload.get("password") or "")
    user = Session.query(User).filter_by(email=email).first()
    if user is None or not check_password_hash(user.password_hash, password):
        return error("The email or password is not correct.", 401)
    return jsonify(_auth_body(user))


@auth_bp.get("/me")
@jwt_required()
def me():
    user, failure = current_user()
    if failure:
        return failure
    return jsonify(_public_user(user))


@auth_bp.post("/password")
@jwt_required()
def change_password():
    user, failure = current_user()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    current = str(payload.get("current_password") or "")
    new_password = str(payload.get("new_password") or "")
    if not check_password_hash(user.password_hash, current):
        return error("The current password is not correct.", 400)
    if len(new_password) < 8:
        return error("Use a password of at least 8 characters.", 400)
    user.password_hash = generate_password_hash(new_password)
    Session.commit()
    return jsonify({"status": "ok"})


def _auth_body(user):
    return {
        "token": create_access_token(identity=str(user.id)),
        "user": _public_user(user),
    }


def _public_user(user):
    profile = user.profile
    return {
        "id": user.id,
        "email": user.email,
        "name": profile.name if profile else "",
    }
