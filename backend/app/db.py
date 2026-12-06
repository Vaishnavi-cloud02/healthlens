from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool


def database_status(database_url):
    """Try a short MySQL connection. Never include the URL or password in the result."""
    if not database_url:
        return {
            "state": "not_configured",
            "message": "DATABASE_URL is not set.",
        }

    try:
        engine = create_engine(
            database_url,
            poolclass=NullPool,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 3},
        )
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        engine.dispose()
    except Exception:
        return {
            "state": "unavailable",
            "message": "MySQL is configured but could not be reached.",
        }

    return {
        "state": "connected",
        "message": "MySQL accepted a connection.",
    }
