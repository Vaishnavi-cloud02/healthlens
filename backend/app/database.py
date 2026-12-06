from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, scoped_session, sessionmaker

class Base(DeclarativeBase):
    pass


Session = scoped_session(sessionmaker(expire_on_commit=False))
engine = None


def init_database(database_url):
    """Bind MySQL when it is configured and reachable. Return a status dict."""
    global engine
    if not database_url:
        return {"state": "not_configured", "message": "DATABASE_URL is not set."}

    try:
        engine = create_engine(
            database_url,
            pool_pre_ping=True,
            pool_recycle=280,
            connect_args={"connect_timeout": 3},
        )
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
        Session.configure(bind=engine)
        from app import models  # noqa: F401

        Base.metadata.create_all(engine)
        _ensure_report_columns(engine)
        _ensure_health_connect_columns(engine)
    except Exception:
        Session.configure(bind=None)
        engine = None
        return {
            "state": "unavailable",
            "message": "MySQL is configured but could not be reached.",
        }

    return {"state": "connected", "message": "MySQL accepted a connection."}


def _ensure_health_connect_columns(bound_engine):
    """Add Health Connect columns that create_all does not add to an existing table."""
    from sqlalchemy import inspect

    inspector = inspect(bound_engine)
    if "health_devices" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("health_devices")}
    statements = []
    if "availability" not in columns:
        statements.append(
            "ALTER TABLE health_devices ADD COLUMN availability VARCHAR(40) NOT NULL DEFAULT 'unavailable'"
        )
    if "last_synced_at" not in columns:
        statements.append("ALTER TABLE health_devices ADD COLUMN last_synced_at DATETIME NULL")
    if not statements:
        return
    with bound_engine.begin() as connection:
        for statement in statements:
            connection.exec_driver_sql(statement)


def database_ready():
    return engine is not None


def _ensure_report_columns(bound_engine):
    """Add report columns that create_all does not add to a table that already exists."""
    from sqlalchemy import inspect

    inspector = inspect(bound_engine)
    if "medical_reports" not in inspector.get_table_names():
        return
    report_columns = {column["name"] for column in inspector.get_columns("medical_reports")}
    result_columns = {column["name"]: column for column in inspector.get_columns("medical_test_results")}
    statements = []
    if "file_hash" not in report_columns:
        statements.append("ALTER TABLE medical_reports ADD COLUMN file_hash VARCHAR(64) NULL")
    if "collection_date" not in report_columns:
        statements.append("ALTER TABLE medical_reports ADD COLUMN collection_date DATE NULL")
    if "generated_on" not in report_columns:
        statements.append("ALTER TABLE medical_reports ADD COLUMN generated_on DATE NULL")
    if "registered_on" not in report_columns:
        statements.append("ALTER TABLE medical_reports ADD COLUMN registered_on DATE NULL")
    if "result_status" not in result_columns:
        statements.append(
            "ALTER TABLE medical_test_results ADD COLUMN result_status VARCHAR(40) NOT NULL DEFAULT ''"
        )
    if "source_text" not in result_columns:
        statements.append("ALTER TABLE medical_test_results ADD COLUMN source_text TEXT NULL")
    if "confidence" not in result_columns:
        statements.append(
            "ALTER TABLE medical_test_results ADD COLUMN confidence VARCHAR(16) NOT NULL DEFAULT 'high'"
        )
    range_column = result_columns.get("range_text")
    if range_column is not None and getattr(range_column["type"], "length", 120) < 120:
        statements.append(
            "ALTER TABLE medical_test_results MODIFY COLUMN range_text VARCHAR(120) NOT NULL DEFAULT ''"
        )
    with bound_engine.begin() as connection:
        for statement in statements:
            connection.exec_driver_sql(statement)
        found = connection.exec_driver_sql(
            "SELECT COUNT(*) FROM information_schema.statistics "
            "WHERE table_schema = DATABASE() AND table_name = 'medical_reports' "
            "AND index_name = 'uq_reports_user_hash'"
        ).scalar()
        if not found:
            connection.exec_driver_sql(
                "CREATE UNIQUE INDEX uq_reports_user_hash ON medical_reports (user_id, file_hash)"
            )


def shutdown_session(_exception=None):
    Session.remove()
