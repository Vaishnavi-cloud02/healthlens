from datetime import datetime, timedelta

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.database import Session
from app.http import current_user, error, parse_day
from app.models import ActivityRecord, ExerciseRecord, HeartRateRecord, SleepRecord, WearableRecord
from app.services.activity import minutes_between, parse_moment, summarize_day
from app.services.health_connect import apply_sync, records_for_day

activity_bp = Blueprint("activity", __name__)


@activity_bp.get("/activity")
@jwt_required()
def get_activity():
    user, failure = current_user()
    if failure:
        return failure
    day = parse_day(request.args.get("date"))
    if day is None:
        return error("Use a date in YYYY-MM-DD form.", 400)
    return jsonify(_payload(user.id, day))


@activity_bp.put("/activity/steps")
@jwt_required()
def save_steps():
    user, failure = current_user()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    day = parse_day(payload.get("date"))
    if day is None:
        return error("Use a date in YYYY-MM-DD form.", 400)
    try:
        steps = int(payload.get("steps"))
    except (TypeError, ValueError):
        return error("Enter a step count.", 400)
    if steps < 0 or steps > 150000:
        return error("Step count must be between 0 and 150000.", 400)
    row = (
        Session.query(ActivityRecord)
        .filter_by(user_id=user.id, recorded_on=day, source="manual")
        .one_or_none()
    )
    if row is None:
        row = ActivityRecord(user_id=user.id, recorded_on=day, source="manual")
        Session.add(row)
    row.steps = steps
    row.recorded_at = datetime.now()
    Session.commit()
    return jsonify(_payload(user.id, day))


@activity_bp.delete("/activity/steps")
@jwt_required()
def delete_steps():
    user, failure = current_user()
    if failure:
        return failure
    day = parse_day(request.args.get("date"))
    if day is None:
        return error("Use a date in YYYY-MM-DD form.", 400)
    Session.query(ActivityRecord).filter_by(user_id=user.id, recorded_on=day, source="manual").delete()
    Session.commit()
    return jsonify(_payload(user.id, day))


@activity_bp.post("/activity/sleep")
@jwt_required()
def save_sleep():
    user, failure = current_user()
    if failure:
        return failure
    started, ended, failure = _interval(16 * 60)
    if failure:
        return failure
    existing = (
        Session.query(SleepRecord)
        .filter_by(user_id=user.id, started_at=started, ended_at=ended, source="manual")
        .one_or_none()
    )
    if existing is None:
        Session.add(SleepRecord(user_id=user.id, started_at=started, ended_at=ended, source="manual"))
        Session.commit()
    return jsonify(_payload(user.id, ended.date()))


@activity_bp.delete("/activity/sleep/<int:record_id>")
@jwt_required()
def delete_sleep(record_id):
    return _delete(SleepRecord, record_id)


@activity_bp.post("/activity/exercise")
@jwt_required()
def save_exercise():
    user, failure = current_user()
    if failure:
        return failure
    started, ended, failure = _interval(8 * 60)
    if failure:
        return failure
    existing = (
        Session.query(ExerciseRecord)
        .filter_by(user_id=user.id, started_at=started, ended_at=ended, source="manual")
        .one_or_none()
    )
    if existing is None:
        Session.add(
            ExerciseRecord(
                user_id=user.id,
                started_at=started,
                ended_at=ended,
                minutes=minutes_between(started, ended),
                source="manual",
            )
        )
        Session.commit()
    return jsonify(_payload(user.id, started.date()))


@activity_bp.delete("/activity/exercise/<int:record_id>")
@jwt_required()
def delete_exercise(record_id):
    return _delete(ExerciseRecord, record_id)


@activity_bp.post("/activity/heart-rate")
@jwt_required()
def save_heart_rate():
    user, failure = current_user()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    moment = parse_moment(payload.get("recorded_at"))
    if moment is None:
        return error("Enter the time of the reading.", 400)
    try:
        bpm = int(payload.get("bpm"))
    except (TypeError, ValueError):
        return error("Enter a heart rate.", 400)
    if bpm < 30 or bpm > 220:
        return error("Heart rate must be between 30 and 220.", 400)
    Session.add(HeartRateRecord(user_id=user.id, recorded_at=moment, bpm=bpm, source="manual"))
    Session.commit()
    return jsonify(_payload(user.id, moment.date()))


@activity_bp.delete("/activity/heart-rate/<int:record_id>")
@jwt_required()
def delete_heart_rate(record_id):
    return _delete(HeartRateRecord, record_id)


def load_day(user_id, day):
    start = datetime.combine(day, datetime.min.time())
    end = start + timedelta(days=1)
    steps = Session.query(ActivityRecord).filter_by(user_id=user_id, recorded_on=day).all()
    wearables = records_for_day(user_id, day)
    for row in wearables:
        if row.record_type == "steps" and row.value is not None:
            steps.append(_StepsView(row))
    sleeps = (
        Session.query(SleepRecord)
        .filter(SleepRecord.user_id == user_id, SleepRecord.ended_at >= start, SleepRecord.ended_at < end)
        .order_by(SleepRecord.started_at.asc())
        .all()
    )
    exercises = (
        Session.query(ExerciseRecord)
        .filter(ExerciseRecord.user_id == user_id, ExerciseRecord.started_at >= start, ExerciseRecord.started_at < end)
        .order_by(ExerciseRecord.started_at.asc())
        .all()
    )
    hearts = (
        Session.query(HeartRateRecord)
        .filter(HeartRateRecord.user_id == user_id, HeartRateRecord.recorded_at >= start, HeartRateRecord.recorded_at < end)
        .order_by(HeartRateRecord.recorded_at.asc())
        .all()
    )
    calories = []
    for row in wearables:
        if row.record_type == "sleep" and row.unit == "min":
            sleeps.append(row)
        elif row.record_type == "heart_rate" and row.value is not None:
            hearts.append(_HeartView(row))
        elif row.record_type == "calories" and row.value is not None:
            calories.append(row.value)
    return steps, sleeps, exercises, hearts, (round(sum(calories), 1) if calories else None), wearables


def day_summary(user_id, day):
    steps, sleeps, exercises, hearts, calories, wearables = load_day(user_id, day)
    summary = summarize_day(steps, sleeps, exercises, hearts, calories_kcal=calories)
    summary["wearable"] = [_wearable_json(item) for item in wearables]
    summary["sleep"] = [_sleep_json(item) for item in sleeps]
    summary["exercise"] = [_exercise_json(item) for item in exercises]
    summary["heart_readings"] = [_heart_json(item) for item in hearts]
    return summary


def _payload(user_id, day):
    body = day_summary(user_id, day)
    body["date"] = day.isoformat()
    from app.models import HealthDevice

    device = Session.query(HealthDevice).filter_by(user_id=user_id).one_or_none()
    body["device_status"] = device.status if device else "not_connected"
    body["health_connect_availability"] = device.availability if device else "unavailable"
    body["last_synced_at"] = device.last_synced_at.strftime("%Y-%m-%dT%H:%M") if device and device.last_synced_at else None
    return body


@activity_bp.post("/activity/health-connect/sync")
@jwt_required()
def sync_health_connect():
    user, failure = current_user()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    try:
        result = apply_sync(user, payload)
    except ValueError as exc:
        return error(str(exc), 400)
    day = parse_day(payload.get("date"))
    if day is not None:
        result["activity"] = _payload(user.id, day)
    return jsonify(result)


@activity_bp.delete("/activity/health-connect/<int:record_id>")
@jwt_required()
def delete_health_connect(record_id):
    user, failure = current_user()
    if failure:
        return failure
    row = Session.get(WearableRecord, record_id)
    if row is None or row.user_id != user.id:
        return error("That record was not found.", 404)
    day = row.log_date
    Session.delete(row)
    Session.commit()
    return jsonify(_payload(user.id, day))


class _StepsView:
    def __init__(self, row):
        self.steps = int(row.value)
        self.source = "health_connect"


class _HeartView:
    def __init__(self, row):
        self.id = row.id
        self.recorded_at = row.started_at
        self.bpm = int(row.value)
        self.source = "health_connect"
        self.record_table = "wearable"


def _sleep_origin(row):
    return "wearable" if row.__class__.__name__ == "WearableRecord" else "sleep"


def _interval(limit_minutes):
    payload = request.get_json(silent=True) or {}
    started = parse_moment(payload.get("started_at"))
    ended = parse_moment(payload.get("ended_at"))
    if started is None or ended is None:
        return None, None, error("Enter a start and an end.", 400)
    if ended <= started:
        return None, None, error("The end must be after the start.", 400)
    if minutes_between(started, ended) > limit_minutes:
        return None, None, error("That duration is too long to save.", 400)
    return started, ended, None


def _delete(model, record_id):
    user, failure = current_user()
    if failure:
        return failure
    row = Session.get(model, record_id)
    if row is None or row.user_id != user.id:
        return error("That record was not found.", 404)
    moment = row.ended_at if hasattr(row, "ended_at") else row.recorded_at
    Session.delete(row)
    Session.commit()
    return jsonify(_payload(user.id, moment.date()))


def _sleep_json(row):
    return {
        "id": row.id,
        "started_at": _stamp(row.started_at),
        "ended_at": _stamp(row.ended_at),
        "minutes": minutes_between(row.started_at, row.ended_at),
        "source": row.source,
        "record_table": _sleep_origin(row),
    }


def _exercise_json(row):
    return {
        "id": row.id,
        "started_at": _stamp(row.started_at),
        "ended_at": _stamp(row.ended_at),
        "minutes": row.minutes if row.minutes is not None else minutes_between(row.started_at, row.ended_at),
        "source": row.source,
    }


def _wearable_json(row):
    return {
        "id": row.id,
        "type": row.record_type,
        "value": row.value,
        "unit": row.unit,
        "started_at": _stamp(row.started_at),
        "ended_at": _stamp(row.ended_at),
        "source": row.source,
        "record_table": "wearable",
    }


def _heart_json(row):
    return {
        "id": row.id,
        "recorded_at": _stamp(row.recorded_at),
        "bpm": row.bpm,
        "source": row.source,
        "record_table": getattr(row, "record_table", "heart"),
    }


def _stamp(value):
    return value.strftime("%Y-%m-%dT%H:%M") if value else None
