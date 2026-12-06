from datetime import datetime

from app.database import Session
from app.http import parse_day
from app.models import DevicePermission, HealthDevice, WearableRecord
from app.services.activity import parse_moment

_TYPES = {
    "steps": {"unit": "count", "low": 0, "high": 150000},
    "heart_rate": {"unit": "bpm", "low": 30, "high": 220},
    "sleep": {"unit": "plugin_sum", "low": 0, "high": 100000},
    "calories": {"unit": "kcal", "low": 0, "high": 20000},
}
_PERMISSIONS = ("steps", "heart_rate", "sleep", "calories")
_STATES = {"granted", "denied", "not_requested"}


def apply_sync(user, payload, synced_at=None):
    availability = str(payload.get("availability") or "unavailable")
    if availability not in {"available", "unavailable", "not_installed"}:
        raise ValueError("Availability must be available, unavailable, or not_installed.")
    permissions = payload.get("permissions") if isinstance(payload.get("permissions"), dict) else {}
    for key, value in permissions.items():
        if key not in _PERMISSIONS or value not in _STATES:
            raise ValueError("Each permission must be steps, heart rate, sleep, or calories, and granted, denied, or not requested.")
    if payload.get("exercise") not in (None, "", "unsupported"):
        raise ValueError("Exercise sessions are not supported by this plugin on Android.")

    device = Session.query(HealthDevice).filter_by(user_id=user.id).one_or_none()
    if device is None:
        device = HealthDevice(user_id=user.id)
        Session.add(device)
    device.availability = availability
    device.source_name = "Android Health Connect" if availability == "available" else ""
    _save_permissions(user.id, permissions)

    granted = {key for key, value in permissions.items() if value == "granted"}
    if availability != "available" or not granted:
        device.status = "not_connected"
        Session.commit()
        return {
            "status": device.status,
            "availability": device.availability,
            "last_synced_at": _stamp(device.last_synced_at),
            "stored": 0,
            "updated": 0,
            "skipped_missing": 0,
            "message": _idle_message(availability, granted),
        }

    moment = synced_at or datetime.now()
    stored = 0
    updated = 0
    skipped = 0
    for item in payload.get("records") or []:
        if not isinstance(item, dict):
            skipped += 1
            continue
        kind = str(item.get("type") or "")
        if kind == "exercise":
            skipped += 1
            continue
        if kind not in granted:
            skipped += 1
            continue
        row, created = _upsert(user.id, kind, item, moment)
        if row is None:
            skipped += 1
            continue
        if created:
            stored += 1
        else:
            updated += 1
    device.status = "synced"
    device.last_synced_at = moment
    Session.commit()
    return {
        "status": device.status,
        "availability": device.availability,
        "last_synced_at": _stamp(device.last_synced_at),
        "stored": stored,
        "updated": updated,
        "skipped_missing": skipped,
        "message": "Health Connect was read. A watch is not marked connected from this alone.",
    }


def records_for_day(user_id, day):
    return (
        Session.query(WearableRecord)
        .filter_by(user_id=user_id, log_date=day, source="health_connect")
        .order_by(WearableRecord.started_at.asc())
        .all()
    )


def _save_permissions(user_id, permissions):
    for key in _PERMISSIONS:
        status = permissions.get(key, "not_requested")
        row = Session.query(DevicePermission).filter_by(user_id=user_id, data_type=key).one_or_none()
        if row is None:
            row = DevicePermission(user_id=user_id, data_type=key)
            Session.add(row)
        row.status = status


def _upsert(user_id, kind, item, synced_at):
    day = parse_day(item.get("date"))
    if day is None:
        return None, False
    value = _number(item.get("value"), _TYPES[kind]["low"], _TYPES[kind]["high"])
    started = parse_moment(item.get("started_at")) or datetime.combine(day, datetime.min.time())
    ended = parse_moment(item.get("ended_at"))
    if kind != "sleep" and value is None:
        return None, False
    unit = _TYPES[kind]["unit"]
    if kind == "sleep" and ended is not None and ended > started:
        value = int((ended - started).total_seconds() // 60)
        unit = "min"
    elif kind == "sleep" and value is None:
        return None, False
    elif kind == "sleep":
        unit = "plugin_sum"
    if value is None:
        return None, False
    external = str(item.get("external_id") or f"health_connect:{kind}:{started.isoformat()}:{ended.isoformat() if ended else ''}").strip()
    if not external or len(external) > 160:
        return None, False
    row = Session.query(WearableRecord).filter_by(user_id=user_id, external_id=external).one_or_none()
    created = row is None
    if created:
        row = WearableRecord(user_id=user_id, external_id=external, source="health_connect")
        Session.add(row)
    row.log_date = day
    row.record_type = kind
    row.value = value
    row.unit = unit
    row.started_at = started
    row.ended_at = ended
    row.synced_at = synced_at
    return row, created


def _number(value, low, high):
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number < low or number > high:
        return None
    return number


def _idle_message(availability, granted):
    if availability == "not_installed":
        return "Health Connect is not installed. No reading was stored."
    if availability == "unavailable":
        return "Health Connect is not available here. A browser cannot read it. No reading was stored."
    if not granted:
        return "Health Connect is available, but no requested permission was granted. No reading was stored."
    return "Health Connect was not read."


def _stamp(value):
    return value.strftime("%Y-%m-%dT%H:%M") if value else None
