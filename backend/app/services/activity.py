from datetime import datetime


def parse_moment(value):
    if not isinstance(value, str):
        return None
    text = value.strip().replace("Z", "")
    if len(text) >= 19 and text[10] == "T":
        text = text[:19]
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text[:19] if fmt.endswith("%S") else text[:16], fmt)
        except ValueError:
            continue
    return None


def minutes_between(started, ended):
    return int((ended - started).total_seconds() // 60)


def summarize_day(activities, sleeps, exercises, heart_rates, calories_kcal=None):
    manual = [row for row in activities if getattr(row, "source", "") == "manual" and row.steps is not None]
    device = [row for row in activities if getattr(row, "source", "") == "health_connect" and row.steps is not None]
    other = [
        row
        for row in activities
        if row.steps is not None and getattr(row, "source", "") not in {"manual", "health_connect"}
    ]
    if manual:
        chosen = manual[-1]
        steps_source = "manual"
    elif device:
        chosen = device[-1]
        steps_source = "health_connect"
    elif other:
        chosen = other[-1]
        steps_source = getattr(chosen, "source", None) or "saved"
    else:
        chosen = None
        steps_source = None
    sleep_minutes = []
    for row in sleeps:
        sleep_minutes.append(row.minutes if getattr(row, "minutes", None) else minutes_between(row.started_at, row.ended_at))
    exercise_minutes = []
    for row in exercises:
        exercise_minutes.append(row.minutes if row.minutes is not None else minutes_between(row.started_at, row.ended_at))
    return {
        "steps": None if chosen is None else int(chosen.steps),
        "steps_source": steps_source,
        "steps_manual": None if not manual else int(manual[-1].steps),
        "steps_health_connect": None if not device else int(device[-1].steps),
        "calories_kcal": calories_kcal,
        "sleep_minutes": sum(sleep_minutes) if sleep_minutes else None,
        "sleep_sessions": len(sleeps),
        "exercise_minutes": sum(exercise_minutes) if exercise_minutes else None,
        "exercise_sessions": len(exercises),
        "heart_rate": [int(row.bpm) for row in heart_rates] if heart_rates else None,
    }


def describe_day(summary):
    parts = []
    if summary["steps"] is None:
        parts.append("Steps were not recorded.")
    else:
        if summary.get("steps_source") == "health_connect":
            parts.append(f"Steps recorded: {summary['steps']}. Source: Health Connect.")
        elif summary.get("steps_source") == "manual":
            parts.append(f"Steps recorded: {summary['steps']}. This was entered in HealthLens, not read from a device.")
        else:
            parts.append(f"Steps recorded: {summary['steps']}.")
        if summary.get("steps_manual") is not None and summary.get("steps_health_connect") is not None:
            parts.append(
                f"Health Connect also has {summary['steps_health_connect']} steps, kept separate from the typed count."
            )
    if summary["sleep_minutes"] is None:
        parts.append("Sleep was not recorded.")
    else:
        parts.append(
            f"Sleep recorded: {summary['sleep_minutes']} minutes across {summary['sleep_sessions']} session(s). "
            "A session that crosses midnight is counted on the day it ended."
        )
    if summary["exercise_minutes"] is None:
        parts.append("Exercise was not recorded.")
    else:
        parts.append(f"Exercise recorded: {summary['exercise_minutes']} minutes. Source is the entry you saved. This Android plugin cannot read exercise sessions.")
    if not summary["heart_rate"]:
        parts.append("Heart rate was not recorded.")
    else:
        shown = ", ".join(str(value) for value in summary["heart_rate"][:6])
        parts.append(f"Heart rate readings saved: {shown} bpm. A reading is not a diagnosis.")
    if summary.get("calories_kcal") is None:
        parts.append("Calories from Health Connect were not recorded.")
    else:
        parts.append(f"Calories from Health Connect: {summary['calories_kcal']} kcal.")
    return " ".join(parts)


def week_figures(day_summaries):
    steps = [item["steps"] for item in day_summaries if item["steps"] is not None]
    sleep = [item["sleep_minutes"] for item in day_summaries if item["sleep_minutes"] is not None]
    exercise = [item["exercise_minutes"] for item in day_summaries if item["exercise_minutes"] is not None]
    calories = [item.get("calories_kcal") for item in day_summaries if item.get("calories_kcal") is not None]
    return {
        "steps": round(sum(steps) / len(steps)) if steps else None,
        "steps_days": len(steps),
        "sleep": round(sum(sleep) / len(sleep)) if sleep else None,
        "sleep_days": len(sleep),
        "exercise": sum(exercise) if exercise else None,
        "exercise_days": len(exercise),
        "steps_text": _average_text("steps", steps, "steps"),
        "sleep_text": _average_text("sleep", sleep, "minutes"),
        "exercise_text": _total_text(exercise),
        "calories_text": _calories_text(calories),
    }


def describe_week(start, end, figures):
    return (
        f"From {start.isoformat()} to {end.isoformat()}. "
        f"{figures['steps_text']} {figures['sleep_text']} {figures['exercise_text']} {figures.get('calories_text', '')} "
        "Typed values and Health Connect values stay separate. A heart-rate number is not a diagnosis."
    )


def _average_text(label, values, unit):
    if not values:
        return f"Not enough recorded days to average {label}."
    average = round(sum(values) / len(values))
    return f"Average {label} {average} {unit} across {len(values)} recorded day(s). Days without a record are left out."


def _calories_text(values):
    if not values:
        return "No Health Connect calorie total is saved for the recorded days."
    return f"Health Connect calories averaged {round(sum(values) / len(values))} kcal across {len(values)} day(s) with a total."


def _total_text(values):
    if not values:
        return "Not enough recorded days to total exercise."
    return f"Exercise totalled {sum(values)} minutes across {len(values)} day(s) with a session."


def clock_minutes(value):
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":":
        return None
    hour, minute = value.split(":")
    if not (hour.isdigit() and minute.isdigit()):
        return None
    hour_i = int(hour)
    minute_i = int(minute)
    if hour_i > 23 or minute_i > 59:
        return None
    return hour_i * 60 + minute_i


def in_quiet_hours(now_minutes, quiet_start, quiet_end):
    start = clock_minutes(quiet_start)
    end = clock_minutes(quiet_end)
    if start is None or end is None or start == end:
        return False
    if start < end:
        return start <= now_minutes < end
    return now_minutes >= start or now_minutes < end


def reminder_is_due(now_minutes, notify_time, quiet_start, quiet_end):
    notify = clock_minutes(notify_time)
    if notify is None or now_minutes < notify:
        return False
    return not in_quiet_hours(now_minutes, quiet_start, quiet_end)


def local_now(time_zone):
    if time_zone:
        try:
            from zoneinfo import ZoneInfo

            return datetime.now(ZoneInfo(time_zone))
        except Exception:
            pass
    return datetime.now().astimezone()
