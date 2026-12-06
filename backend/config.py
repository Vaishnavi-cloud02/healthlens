import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _origins(value):
    return [origin.strip() for origin in value.split(",") if origin.strip()]


class Config:
    """Local settings. Secrets come from the environment, never from source code."""

    SECRET_KEY = os.environ.get("SECRET_KEY") or "development-only-not-for-production"
    DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1"
    PORT = int(os.environ.get("PORT", "5000"))
    DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
    UPLOAD_FOLDER = str(BASE_DIR / "uploads")
    CORS_ORIGINS = _origins(
        os.environ.get(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,https://localhost,capacitor://localhost",
        )
    )
