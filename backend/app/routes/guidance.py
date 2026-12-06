from datetime import timedelta

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.database import Session
from app.http import current_user, error, parse_day
from app.models import (
    ChatMessage,
    ChatSession,
    FoodEntry,
    FoodRecommendation,
    MedicalReport,
    MedicalTestResult,
    NotificationSetting,
    NutritionSource,
    RecommendationFeedback,
    WaterEntry,
    WeeklyInsight,
    utcnow,
)
from app.routes.activity import day_summary
from app.services.activity import clock_minutes, describe_day, describe_week, week_figures
from app.services.assistant import answer_from_records
from app.services.recommendations import analyse, split_terms, suggest, water_note
from app.services.extract import document_facts
from app.services.trends import build_series

guidance_bp = Blueprint("guidance", __name__)
_DATA_TYPES = ("steps", "heart_rate", "sleep", "calories")


def _dashboard_report(item):
    facts = document_facts(item.extracted_text or "")
    when = item.report_date.isoformat() if item.report_date else ""
    if facts["patient_name"] and when:
        title = f"{facts['patient_name']} · {when}"
    elif facts["patient_name"]:
        title = facts["patient_name"]
    else:
        title = item.original_name
    return {
        "id": item.id,
        "name": item.original_name,
        "display_name": title,
        "category": item.category,
        "status": item.status,
        "report_date": when or None,
    }


@guidance_bp.get("/dashboard")
@jwt_required()
def dashboard():
    user, failure = current_user()
    if failure:
        return failure
    day = parse_day(request.args.get("date"))
    if day is None:
        return error("Use a date in YYYY-MM-DD form.", 400)
    reports = (
        Session.query(MedicalReport).filter_by(user_id=user.id).order_by(MedicalReport.created_at.desc()).limit(5).all()
    )
    results = (
        Session.query(MedicalTestResult)
        .filter_by(user_id=user.id, confirmed=True)
        .order_by(MedicalTestResult.created_at.desc())
        .limit(5)
        .all()
    )
    foods = Session.query(FoodEntry).filter_by(user_id=user.id, log_date=day).all()
    waters = Session.query(WaterEntry).filter_by(user_id=user.id, log_date=day).all()
    from app.models import DailyCheckin

    checkin = Session.query(DailyCheckin).filter_by(user_id=user.id, log_date=day).one_or_none()
    activity = day_summary(user.id, day)
    return jsonify(
        {
            "date": day.isoformat(),
            "reports": [_dashboard_report(item) for item in reports],
            "results": [
                {
                    "test_name": item.test_name,
                    "value": item.value,
                    "unit": item.unit,
                    "report_date": item.report.report_date.isoformat() if item.report and item.report.report_date else None,
                }
                for item in results
            ],
            "food_count": len(foods),
            "water_ml": sum(item.amount_ml for item in waters) if waters else None,
            "checkin_submitted": checkin is not None,
            "device": _device_body(user)["status"],
            "steps": activity["steps"],
            "steps_source": activity.get("steps_source"),
            "steps_manual": activity.get("steps_manual"),
            "steps_health_connect": activity.get("steps_health_connect"),
            "calories_kcal": activity.get("calories_kcal"),
            "sleep_minutes": activity["sleep_minutes"],
            "exercise_minutes": activity["exercise_minutes"],
        }
    )


@guidance_bp.get("/trends")
@jwt_required()
def trends():
    user, failure = current_user()
    if failure:
        return failure
    results = Session.query(MedicalTestResult).filter_by(user_id=user.id, confirmed=True).all()
    return jsonify({"series": build_series(results)})


@guidance_bp.get("/recommendations")
@jwt_required()
def recommendations():
    user, failure = current_user()
    if failure:
        return failure
    day = parse_day(request.args.get("date"))
    if day is None:
        return error("Use a date in YYYY-MM-DD form.", 400)
    if user.profile is None:
        return error("Save a profile before asking for suggestions.", 400)
    foods = Session.query(FoodEntry).filter_by(user_id=user.id, log_date=day).all()
    waters = Session.query(WaterEntry).filter_by(user_id=user.id, log_date=day).all()
    _refresh(user, day, foods, waters)
    rows = (
        Session.query(FoodRecommendation)
        .filter_by(user_id=user.id, log_date=day)
        .order_by(FoodRecommendation.id.asc())
        .all()
    )
    return jsonify(
        {
            "date": day.isoformat(),
            "analysis": analyse(user.profile, foods, waters),
            "water_note": water_note(user.profile, waters),
            "activity_note": _activity_note(day_summary(user.id, day)),
            "recommendations": [_recommendation_json(item) for item in rows if item.status != "dismissed"],
        }
    )


@guidance_bp.post("/recommendations/<int:recommendation_id>/feedback")
@jwt_required()
def feedback(recommendation_id):
    user, failure = current_user()
    if failure:
        return failure
    row = Session.get(FoodRecommendation, recommendation_id)
    if row is None or row.user_id != user.id:
        return error("That suggestion was not found.", 404)
    action = str((request.get_json(silent=True) or {}).get("action") or "")
    if action not in {"useful", "dismiss", "save", "dislike"}:
        return error("Choose useful, dismiss, save, or dislike.", 400)
    row.status = "dismissed" if action in {"dismiss", "dislike"} else "saved" if action == "save" else "useful"
    if action == "dislike" and user.profile is not None:
        current = user.profile.food_dislikes or ""
        if row.title.lower() not in current.lower():
            user.profile.food_dislikes = f"{current}, {row.title}".strip(", ")[:2000]
    Session.add(
        RecommendationFeedback(
            user_id=user.id,
            recommendation_id=row.id,
            action=action,
            food_name=row.title,
        )
    )
    Session.commit()
    return jsonify(_recommendation_json(row))


@guidance_bp.get("/insights")
@jwt_required()
def insights():
    user, failure = current_user()
    if failure:
        return failure
    today = parse_day(request.args.get("date")) or utcnow().date()
    start = today - timedelta(days=6)
    days = [start + timedelta(days=offset) for offset in range(7)]
    food_days = []
    water_totals = []
    for day in days:
        foods = Session.query(FoodEntry).filter_by(user_id=user.id, log_date=day).count()
        waters = Session.query(WaterEntry).filter_by(user_id=user.id, log_date=day).all()
        if foods:
            food_days.append(foods)
        if waters:
            water_totals.append(sum(item.amount_ml for item in waters))
    water_average = round(sum(water_totals) / len(water_totals)) if water_totals else None
    figures = week_figures([day_summary(user.id, day) for day in days])
    body = (
        f"From {start.isoformat()} to {today.isoformat()}. "
        f"Food was logged on {len(food_days)} days, and days with no log are left out. "
        f"Water was recorded on {len(water_totals)} days"
        + (f", averaging {water_average} ml on those days." if water_average is not None else ".")
        + " "
        + figures["steps_text"]
        + " "
        + figures["sleep_text"]
        + " "
        + figures["exercise_text"]
        + " "
        + figures["calories_text"]
        + " Typed values and Health Connect values stay separate."
    )
    existing = (
        Session.query(WeeklyInsight)
        .filter_by(user_id=user.id, period_start=start, period_end=today)
        .order_by(WeeklyInsight.id.desc())
        .first()
    )
    if existing is None:
        Session.add(WeeklyInsight(user_id=user.id, period_start=start, period_end=today, body=body))
    else:
        existing.body = body
    Session.commit()
    return jsonify(
        {
            "start": start.isoformat(),
            "end": today.isoformat(),
            "food_logged_days": len(food_days),
            "water_recorded_days": len(water_totals),
            "average_water_ml": water_average,
            "steps": figures["steps"],
            "sleep": figures["sleep"],
            "exercise": figures["exercise"],
            "steps_text": figures["steps_text"],
            "sleep_text": figures["sleep_text"],
            "exercise_text": figures["exercise_text"],
            "calories_text": figures["calories_text"],
            "text": body,
        }
    )


@guidance_bp.get("/assistant/messages")
@jwt_required()
def list_messages():
    user, failure = current_user()
    if failure:
        return failure
    session = _session_for(user.id)
    messages = Session.query(ChatMessage).filter_by(session_id=session.id).order_by(ChatMessage.id.asc()).all()
    return jsonify({"messages": [_message_json(item) for item in messages]})


@guidance_bp.post("/assistant/messages")
@jwt_required()
def send_message():
    user, failure = current_user()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    question = str(payload.get("message") or "").strip()
    if len(question) < 2:
        return error("Enter a question.", 400)
    if user.profile is None:
        return error("Save a profile before using the assistant.", 400)
    day = parse_day(payload.get("date")) or utcnow().date()
    session = _session_for(user.id)
    Session.add(ChatMessage(session_id=session.id, user_id=user.id, role="user", body=question[:2000]))
    results = Session.query(MedicalTestResult).filter_by(user_id=user.id, confirmed=True).all()
    foods = Session.query(FoodEntry).filter_by(user_id=user.id, log_date=day).all()
    waters = Session.query(WaterEntry).filter_by(user_id=user.id, log_date=day).all()
    reply = answer_from_records(
        question,
        {
            "results": results,
            "trends": build_series(results),
            "analysis": analyse(user.profile, foods, waters),
            "water_note": water_note(user.profile, waters),
            "week_text": _week_sentence(user.id, day),
            "activity_text": describe_day(day_summary(user.id, day)),
        },
    )
    message = ChatMessage(session_id=session.id, user_id=user.id, role="assistant", body=reply)
    Session.add(message)
    Session.commit()
    return jsonify(_message_json(message))


@guidance_bp.get("/devices")
@jwt_required()
def devices():
    user, failure = current_user()
    if failure:
        return failure
    return jsonify(_device_body(user))


@guidance_bp.post("/devices/connect")
@jwt_required()
def connect_device():
    user, failure = current_user()
    if failure:
        return failure
    body = _device_body(user)
    body["message"] = (
        "Health Connect is not available in this browser. No permission was requested and no reading was stored."
    )
    return jsonify(body)


@guidance_bp.get("/notifications")
@jwt_required()
def get_notifications():
    user, failure = current_user()
    if failure:
        return failure
    setting = Session.query(NotificationSetting).filter_by(user_id=user.id).one_or_none()
    return jsonify(_notification_json(setting))


@guidance_bp.put("/notifications")
@jwt_required()
def update_notifications():
    user, failure = current_user()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    notify_time = str(payload.get("notify_time") or "21:00")[:5]
    if len(notify_time) != 5 or notify_time[2] != ":":
        return error("Use a time like 21:00.", 400)
    setting = Session.query(NotificationSetting).filter_by(user_id=user.id).one_or_none()
    if setting is None:
        setting = NotificationSetting(user_id=user.id)
        Session.add(setting)
    quiet_start = str(payload.get("quiet_start") or "")[:5]
    quiet_end = str(payload.get("quiet_end") or "")[:5]
    if (quiet_start or quiet_end) and (clock_minutes(quiet_start) is None or clock_minutes(quiet_end) is None):
        return error("Quiet hours need a start and an end, like 22:00 and 07:00.", 400)
    setting.enabled = bool(payload.get("enabled"))
    setting.notify_time = notify_time
    setting.quiet_start = quiet_start
    setting.quiet_end = quiet_end
    Session.commit()
    return jsonify(_notification_json(setting))


def _refresh(user, day, foods, waters):
    Session.query(FoodRecommendation).filter_by(user_id=user.id, log_date=day, status="active").delete(
        synchronize_session=False
    )
    feedback = Session.query(RecommendationFeedback).filter_by(user_id=user.id).all()
    kept = (
        Session.query(FoodRecommendation)
        .filter_by(user_id=user.id, log_date=day)
        .filter(FoodRecommendation.status != "active")
        .all()
    )
    blocked_titles = {item.food_name.lower() for item in feedback if item.action in {"dismiss", "dislike"} and item.food_name}
    blocked_titles.update(item.title.lower() for item in kept)
    blocked_terms = split_terms(user.profile.allergies) + split_terms(user.profile.food_dislikes)
    blocked_terms += [item.food_name.lower() for item in feedback if item.action == "dislike" and item.food_name]
    context = f"{user.profile.conditions} {user.profile.dietary_restrictions}".lower()
    precaution = (
        "This looks at today only. It is one possible food idea, not a pattern over several days, "
        "and not a medical finding."
    )
    if any(word in context for word in ("diabet", "kidney", "ckd", "dialysis")):
        precaution += " A prescribed diet takes priority. A dietitian or clinician can review it."
    for idea in suggest(user.profile, foods, waters, blocked_titles, blocked_terms):
        source = _source_from(idea.get("source"))
        Session.add(
            FoodRecommendation(
                user_id=user.id,
                log_date=day,
                title=idea["title"],
                reason=idea["reason"],
                gap=idea["gap"],
                details=idea["details"],
                nutrition_note=idea["nutrition_note"],
                precaution=precaution,
                source_id=source.id if source else None,
                status="active",
            )
        )
    Session.commit()


def _source_from(payload):
    if not payload or not payload.get("url"):
        return None
    source = Session.query(NutritionSource).filter_by(url=payload["url"]).one_or_none()
    if source:
        return source
    source = NutritionSource(
        organization=payload.get("organization") or "",
        title=(payload.get("title") or "")[:255],
        url=payload["url"],
        published_on="",
        accessed_on=utcnow().date().isoformat(),
        relevant_text=payload.get("relevant_text") or "",
        limitation=payload.get("limitation") or "",
    )
    Session.add(source)
    Session.flush()
    return source


def _recommendation_json(row):
    source = row.source
    return {
        "id": row.id,
        "title": row.title,
        "reason": row.reason,
        "gap": row.gap,
        "details": row.details,
        "nutrition_note": row.nutrition_note,
        "precaution": row.precaution,
        "status": row.status,
        "source": None
        if source is None
        else {
            "organization": source.organization,
            "title": source.title,
            "url": source.url,
            "published_on": source.published_on,
            "accessed_on": source.accessed_on,
            "relevant_text": source.relevant_text,
            "limitation": source.limitation,
        },
    }


def _session_for(user_id):
    session = Session.query(ChatSession).filter_by(user_id=user_id).order_by(ChatSession.id.desc()).first()
    if session is None:
        session = ChatSession(user_id=user_id)
        Session.add(session)
        Session.flush()
    return session


def _message_json(message):
    return {
        "id": message.id,
        "role": message.role,
        "body": message.body,
        "created_at": message.created_at.isoformat() if message.created_at else None,
    }


def _week_sentence(user_id, today):
    start = today - timedelta(days=6)
    food_days = 0
    water_days = 0
    summaries = []
    for offset in range(7):
        day = start + timedelta(days=offset)
        if Session.query(FoodEntry).filter_by(user_id=user_id, log_date=day).count():
            food_days += 1
        if Session.query(WaterEntry).filter_by(user_id=user_id, log_date=day).count():
            water_days += 1
        summaries.append(day_summary(user_id, day))
    figures = week_figures(summaries)
    return (
        f"From {start.isoformat()} to {today.isoformat()}, food was logged on {food_days} days and water on {water_days} days. "
        "Days without a log are excluded. "
        + describe_week(start, today, figures)
    )


def _device_body(user):
    from app.models import DevicePermission, HealthDevice

    row = Session.query(HealthDevice).filter_by(user_id=user.id).one_or_none()
    saved = {
        item.data_type: item.status
        for item in Session.query(DevicePermission).filter_by(user_id=user.id).all()
    }
    permissions = [
        {"data_type": item, "status": saved.get(item, "not_requested"), "supported": True} for item in _DATA_TYPES
    ]
    permissions.append(
        {
            "data_type": "exercise",
            "status": "unsupported",
            "supported": False,
        }
    )
    return {
        "status": row.status if row else "not_connected",
        "availability": row.availability if row else "unavailable",
        "source_name": row.source_name if row else "",
        "last_synced_at": row.last_synced_at.strftime("%Y-%m-%dT%H:%M") if row and row.last_synced_at else None,
        "permissions": permissions,
    }


def _activity_note(activity):
    parts = []
    if activity.get("steps_health_connect") is not None:
        parts.append(f"Health Connect steps for this day: {activity['steps_health_connect']}.")
    if activity.get("steps_manual") is not None:
        parts.append(f"Steps you typed: {activity['steps_manual']}.")
    if activity.get("calories_kcal") is not None:
        parts.append(f"Health Connect calories: {activity['calories_kcal']} kcal.")
    if not parts:
        return "No Health Connect activity is saved for this day, so meal suggestions are not based on a watch."
    return (
        " ".join(parts)
        + " These figures are not used to diagnose a condition or to prescribe a meal. One heart-rate value is not a medical finding."
    )


def _notification_json(setting):
    if setting is None:
        return {
            "enabled": False,
            "notify_time": "21:00",
            "quiet_start": "",
            "quiet_end": "",
            "delivery": "Turn the reminder on and keep the Python service running. Windows shows it once, even if the browser is closed.",
        }
    return {
        "enabled": setting.enabled,
        "notify_time": setting.notify_time,
        "quiet_start": setting.quiet_start,
        "quiet_end": setting.quiet_end,
        "delivery": "The Python service shows one Windows reminder at this time if today's check-in is not submitted. Closing the browser does not cancel it. Closing the Python window does.",
    }
