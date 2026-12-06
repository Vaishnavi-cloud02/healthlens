import os

from app.services.explain import range_position


def answer_from_records(question, bundle):
    text = question.lower()
    parts = []
    if any(word in text for word in ("report", "blood", "test", "explain", "result", "lab")):
        parts.append(_results(bundle["results"]))
    if any(word in text for word in ("compare", "previous", "trend", "history")):
        parts.append(_trends(bundle["trends"]))
    if any(word in text for word in ("food", "meal", "nutrition", "protein", "fibre", "fiber", "calorie")):
        parts.append(_food(bundle["analysis"]))
    if "water" in text or "drink" in text:
        parts.append(bundle["water_note"])
    if any(word in text for word in ("week", "step", "sleep", "exercise", "activity", "heart")):
        parts.append(bundle.get("activity_text") or "")
        parts.append(bundle["week_text"])
    if any(word in text for word in ("doctor", "question", "appointment")):
        parts.append(_questions(bundle["results"]))
    parts = [part for part in parts if part]
    if not parts:
        parts.append(
            "Ask about a saved report, a comparison, today's food, today's water, steps, sleep, or the week. "
            "HealthLens will answer from those records."
        )
    model_text = _local_model(question, "\n\n".join(parts))
    if model_text:
        parts.append("Local model, using only the records above: " + model_text.strip())
    else:
        parts.append("A local language model is not running, so this answer is assembled from your saved records.")
    parts.append("This is not a diagnosis or a prescription. Personal records and general notes are kept separate.")
    return "\n\n".join(parts)


def _results(results):
    if not results:
        return "No confirmed laboratory results are saved."
    lines = ["Confirmed results:"]
    for result in results[:8]:
        unit = f" {result.unit}" if result.unit else ""
        when = result.report.report_date.isoformat() if result.report and result.report.report_date else "date not on the report"
        position = range_position(result.value, result.range_low, result.range_high)
        where = {
            "within": "inside the printed range",
            "outside": "outside the printed range",
            "unknown": "no printed range to compare",
        }[position]
        lines.append(f"{result.test_name}: {result.value_text or result.value}{unit} on {when}; {where}.")
    return " ".join(lines)


def _trends(series):
    if not series:
        return "No confirmed result has been saved twice with the same unit, so there is nothing to compare."
    lines = ["Comparisons use the same test and the same unit:"]
    for item in series[:5]:
        points = item["points"]
        if len(points) < 2:
            continue
        latest = points[-1]
        previous = points[-2]
        change = ""
        if previous["value"] not in (None, 0) and latest["value"] is not None:
            percent = round((latest["value"] - previous["value"]) / previous["value"] * 100, 1)
            change = f" Change from the previous saved value: {percent}%."
        lines.append(
            f"{item['test_name']} ({item['unit'] or 'unit not recorded'}): "
            f"{previous['value']} on {previous['date']}, {latest['value']} on {latest['date']}.{change} "
            "A change is not described as better or worse."
        )
    return " ".join(lines)


def _food(analysis):
    if analysis["meals_logged"] == 0:
        return "No food is saved for the requested day. Missing meals are not treated as zero."
    totals = analysis["totals"]
    bits = [f"{analysis['meals_logged']} food entries are saved."]
    if analysis["meals_with_database_nutrients"] == 0:
        bits.append("None of them has a nutrient value from a food composition database, so no intake total is calculated.")
    else:
        bits.append(
            f"Nutrients could be totalled for {analysis['meals_with_database_nutrients']} entries. "
            f"Energy { _fmt(totals['energy_kcal'], 'kcal') }, protein { _fmt(totals['protein_g'], 'g') }, "
            f"carbohydrate { _fmt(totals['carbohydrate_g'], 'g') }, fat { _fmt(totals['fat_g'], 'g') }, "
            f"fibre { _fmt(totals['fibre_g'], 'g') }."
        )
        if analysis["meals_without_nutrients"]:
            bits.append(
                f"{analysis['meals_without_nutrients']} entries have no database nutrients and are left out of that total."
            )
    return " ".join(bits)


def _questions(results):
    outside = [result for result in results if range_position(result.value, result.range_low, result.range_high) == "outside"]
    if not outside:
        return "No confirmed result is sitting outside a printed range. You can still ask your clinician which results they want to review."
    names = ", ".join(result.test_name for result in outside[:6])
    return (
        f"Questions you could take to a clinician, based only on saved results outside a printed range ({names}): "
        "What does this mean with my symptoms? Does it need to be repeated? Should any food or medicine already prescribed be reviewed by you?"
    )


def _fmt(value, unit):
    if value is None:
        return f"not available ({unit})"
    return f"{value:g} {unit}"


def _local_model(question, context):
    model = os.environ.get("OLLAMA_MODEL", "").strip()
    if not model:
        return None
    base = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    try:
        import requests

        response = requests.post(
            f"{base}/api/chat",
            json={
                "model": model,
                "stream": False,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Answer only from the records in the user message. "
                            "If a fact is absent, say it is not in the saved records. "
                            "Do not diagnose, prescribe, or invent numbers."
                        ),
                    },
                    {"role": "user", "content": f"Records:\n{context}\n\nQuestion:\n{question}"},
                ],
            },
            timeout=90,
        )
        response.raise_for_status()
        return response.json().get("message", {}).get("content") or None
    except Exception:
        return None
