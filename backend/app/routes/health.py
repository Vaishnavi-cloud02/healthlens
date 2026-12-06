from flask import Blueprint, current_app, jsonify

from app.db import database_status

health_bp = Blueprint("health", __name__)


@health_bp.get("/health")
def health():
    database = database_status(current_app.config["DATABASE_URL"])
    return jsonify(
        {
            "service": "healthlens",
            "status": "ok",
            "version": "0.1.0",
            "database": database,
        }
    )
