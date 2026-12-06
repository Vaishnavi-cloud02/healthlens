from datetime import timedelta
from pathlib import Path

from flask import Flask, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from werkzeug.exceptions import HTTPException

from app.database import init_database, shutdown_session
from app.routes.activity import activity_bp
from app.routes.auth import auth_bp
from app.routes.daily import daily_bp
from app.routes.guidance import guidance_bp
from app.routes.health import health_bp
from app.routes.profile import profile_bp
from app.routes.reports import reports_bp
from config import Config

_HTTP_MESSAGES = {
    400: "The request could not be understood.",
    404: "Not found.",
    405: "That method is not available.",
    503: "The database is not available.",
}


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
    app.config["JWT_SECRET_KEY"] = app.config["SECRET_KEY"]
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=12)
    JWTManager(app)
    app.extensions["db_status"] = init_database(app.config["DATABASE_URL"])
    app.teardown_appcontext(shutdown_session)

    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})
    app.register_blueprint(health_bp, url_prefix="/api")
    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(profile_bp, url_prefix="/api/profile")
    app.register_blueprint(reports_bp, url_prefix="/api/reports")
    app.register_blueprint(daily_bp, url_prefix="/api")
    app.register_blueprint(activity_bp, url_prefix="/api")
    app.register_blueprint(guidance_bp, url_prefix="/api")

    @app.get("/")
    def index():
        return jsonify(
            {
                "service": "healthlens",
                "message": "HealthLens API is running.",
            }
        )

    @app.errorhandler(HTTPException)
    def http_error(error):
        message = _HTTP_MESSAGES.get(error.code, "Request failed.")
        return jsonify({"status": "error", "message": message}), error.code

    @app.errorhandler(Exception)
    def unexpected_error(error):
        if isinstance(error, HTTPException):
            return http_error(error)
        app.logger.exception("Unhandled API error")
        return jsonify(
            {
                "status": "error",
                "message": "The service could not complete that request.",
            }
        ), 500

    return app
