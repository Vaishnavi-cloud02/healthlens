import hashlib
import re
import uuid
from datetime import datetime
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request, send_from_directory
from flask_jwt_extended import jwt_required
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import secure_filename

from app.database import Session
from app.http import current_user, error, optional_float
from app.models import MedicalReport, MedicalTestResult
from app.services.assistant import _local_model
from app.services.explain import explain_result
from app.services.extract import (
    bounds_from_text,
    document_facts,
    find_report_dates,
    normalize_key,
    parse_results,
    read_document,
    section_for_lines,
    text_is_usable,
)

reports_bp = Blueprint("reports", __name__)
_CATEGORIES = {"Laboratory", "Imaging", "Clinical note", "Discharge", "Other"}
_ALLOWED = {".pdf", ".jpg", ".jpeg", ".png"}


@reports_bp.get("")
@jwt_required()
def list_reports():
    user, failure = current_user()
    if failure:
        return failure
    query = Session.query(MedicalReport).filter_by(user_id=user.id)
    category = (request.args.get("category") or "").strip()
    if category and category != "All":
        query = query.filter_by(category=category)
    term = (request.args.get("q") or "").strip().lower()
    reports = query.order_by(MedicalReport.created_at.desc()).all()
    for item in reports:
        _refresh_extraction(item)
    if term:
        reports = [
            item
            for item in reports
            if term in item.original_name.lower()
            or term in item.category.lower()
            or term in (item.extracted_text or "").lower()
        ]
    return jsonify({"reports": [_report_summary(item) for item in reports]})


@reports_bp.post("")
@jwt_required()
def upload_report():
    user, failure = current_user()
    if failure:
        return failure
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        return error("Choose a PDF or image.", 400)
    suffix = Path(upload.filename).suffix.lower()
    if suffix not in _ALLOWED:
        return error("Use a PDF, JPG, or PNG file.", 400)
    category = request.form.get("category") or "Laboratory"
    if category not in _CATEGORIES:
        return error("Choose a report category.", 400)

    folder = Path(current_app.config["UPLOAD_FOLDER"]) / str(user.id)
    folder.mkdir(parents=True, exist_ok=True)
    stored = f"{user.id}/{uuid.uuid4().hex}{suffix}"
    path = Path(current_app.config["UPLOAD_FOLDER"]) / stored
    upload.save(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    existing = (
        Session.query(MedicalReport)
        .filter_by(user_id=user.id, file_hash=digest)
        .order_by(MedicalReport.id.asc())
        .first()
    )
    if existing is not None:
        path.unlink(missing_ok=True)
        body = _report_detail(existing)
        body["duplicate"] = True
        body["message"] = "This file was already uploaded. The saved report was opened and was not replaced."
        return jsonify(body), 200

    text, note = read_document(path)
    dates = find_report_dates(text) if text else {}
    usable = text_is_usable(text)
    rows = parse_results(text) if usable else []
    if not usable:
        status = "extraction_failed"
    elif not rows or any(row["confidence"] != "high" or row["value"] is None for row in rows):
        status = "needs_review"
    else:
        status = "extracted"
    report = MedicalReport(
        user_id=user.id,
        original_name=secure_filename(upload.filename) or f"report{suffix}",
        stored_name=stored,
        category=category,
        report_date=dates.get("collection") or dates.get("reported"),
        collection_date=dates.get("collection"),
        generated_on=dates.get("reported"),
        registered_on=dates.get("registered"),
        file_hash=digest,
        media_type=upload.mimetype or "",
        status=status,
        extracted_text=text,
        extraction_note=note,
    )
    Session.add(report)
    try:
        Session.flush()
    except IntegrityError:
        Session.rollback()
        path.unlink(missing_ok=True)
        existing = Session.query(MedicalReport).filter_by(user_id=user.id, file_hash=digest).first()
        if existing is None:
            return error("This file could not be saved.", 409)
        body = _report_detail(existing)
        body["duplicate"] = True
        body["message"] = "This file was already uploaded. The saved report was opened and was not replaced."
        return jsonify(body), 200
    for item in rows:
        item.pop("section", None)
        Session.add(MedicalTestResult(user_id=user.id, report_id=report.id, confirmed=False, **item))
    Session.commit()
    return jsonify(_report_detail(report)), 201


@reports_bp.get("/<int:report_id>")
@jwt_required()
def get_report(report_id):
    user, failure = current_user()
    if failure:
        return failure
    report = _owned(user.id, report_id)
    if report is None:
        return error("That report was not found.", 404)
    _refresh_extraction(report)
    return jsonify(_report_detail(report))


@reports_bp.get("/<int:report_id>/file")
@jwt_required()
def download_report(report_id):
    user, failure = current_user()
    if failure:
        return failure
    report = _owned(user.id, report_id)
    if report is None:
        return error("That report was not found.", 404)
    directory = Path(current_app.config["UPLOAD_FOLDER"])
    return send_from_directory(directory, report.stored_name, as_attachment=True, download_name=report.original_name)


@reports_bp.delete("/<int:report_id>")
@jwt_required()
def delete_report(report_id):
    user, failure = current_user()
    if failure:
        return failure
    report = _owned(user.id, report_id)
    if report is None:
        return error("That report was not found.", 404)
    path = Path(current_app.config["UPLOAD_FOLDER"]) / report.stored_name
    Session.delete(report)
    Session.commit()
    if path.exists():
        path.unlink()
    return jsonify({"status": "ok"})


@reports_bp.post("/<int:report_id>/results")
@jwt_required()
def add_result(report_id):
    user, failure = current_user()
    if failure:
        return failure
    report = _owned(user.id, report_id)
    if report is None:
        return error("That report was not found.", 404)
    try:
        result = _result_from_payload(user.id, report.id, request.get_json(silent=True) or {}, source="manual")
    except ValueError as exc:
        return error(str(exc), 400)
    Session.add(result)
    report.status = "needs_review"
    Session.commit()
    return jsonify(_result_json(result, _section_for_result(report, result))), 201


@reports_bp.put("/<int:report_id>/results/<int:result_id>")
@jwt_required()
def edit_result(report_id, result_id):
    user, failure = current_user()
    if failure:
        return failure
    result = _owned_result(user.id, report_id, result_id)
    if result is None:
        return error("That result was not found.", 404)
    payload = request.get_json(silent=True) or {}
    try:
        updated = _result_from_payload(user.id, report_id, payload, source=result.source)
    except ValueError as exc:
        return error(str(exc), 400)
    changed = _result_changed(result, updated)
    result.test_name = updated.test_name
    result.test_key = updated.test_key
    result.value = updated.value
    result.value_text = updated.value_text
    result.unit = updated.unit
    result.range_low = updated.range_low
    result.range_high = updated.range_high
    result.range_text = updated.range_text
    result.result_status = updated.result_status
    result.confidence = "low" if updated.value is None else "high"
    result.confirmed = False
    if changed and result.source == "report_extraction":
        result.source = "edited"
    if result.report.status == "confirmed":
        result.report.status = "needs_review"
    Session.commit()
    return jsonify(_result_json(result, _section_for_result(result.report, result)))


@reports_bp.delete("/<int:report_id>/results/<int:result_id>")
@jwt_required()
def delete_result(report_id, result_id):
    user, failure = current_user()
    if failure:
        return failure
    result = _owned_result(user.id, report_id, result_id)
    if result is None:
        return error("That result was not found.", 404)
    Session.delete(result)
    Session.commit()
    return jsonify({"status": "ok"})


@reports_bp.post("/<int:report_id>/confirm")
@jwt_required()
def confirm_report(report_id):
    user, failure = current_user()
    if failure:
        return failure
    report = _owned(user.id, report_id)
    if report is None:
        return error("That report was not found.", 404)
    missing = [result.test_name for result in report.results if result.value is None]
    if missing:
        return error("Enter a result for every line before confirming all. Missing: " + ", ".join(missing), 400)
    for result in report.results:
        result.confirmed = True
    report.status = "confirmed"
    Session.commit()
    return jsonify(_report_detail(report))


@reports_bp.post("/<int:report_id>/results/<int:result_id>/confirm")
@jwt_required()
def confirm_result(report_id, result_id):
    user, failure = current_user()
    if failure:
        return failure
    result = _owned_result(user.id, report_id, result_id)
    if result is None:
        return error("That result was not found.", 404)
    if result.value is None:
        return error("Enter the result value before confirming this line.", 400)
    result.confirmed = True
    result.confidence = "high"
    if result.report.results and all(item.confirmed for item in result.report.results):
        result.report.status = "confirmed"
    elif any(item.confirmed for item in result.report.results):
        result.report.status = "needs_review"
    Session.commit()
    return jsonify(_report_detail(result.report))


@reports_bp.put("/<int:report_id>")
@jwt_required()
def update_report(report_id):
    user, failure = current_user()
    if failure:
        return failure
    report = _owned(user.id, report_id)
    if report is None:
        return error("That report was not found.", 404)
    payload = request.get_json(silent=True) or {}
    try:
        for key in ("report_date", "collection_date", "generated_on", "registered_on"):
            if key in payload:
                setattr(report, key, _optional_date(payload.get(key)))
    except ValueError as exc:
        return error(str(exc), 400)
    Session.commit()
    return jsonify(_report_detail(report))


@reports_bp.post("/<int:report_id>/explain")
@jwt_required()
def explain_report(report_id):
    user, failure = current_user()
    if failure:
        return failure
    report = _owned(user.id, report_id)
    if report is None:
        return error("That report was not found.", 404)
    confirmed = [item for item in report.results if item.confirmed and item.value is not None]
    if not confirmed:
        return error(
            "Confirm at least one result before asking the local model. Unconfirmed lines are not sent as facts.",
            400,
        )
    pending = len(report.results) - len(confirmed)
    when = report.report_date.isoformat() if report.report_date else "date not found"
    notes = [explain_result(item)["text"] for item in confirmed]
    if pending:
        notes.append(
            f"{pending} line(s) are still unconfirmed and were not sent to the model."
        )
    checked = f"Report date: {when}.\n" + "\n".join(notes)
    model_text = _local_model(
        "Explain these confirmed laboratory lines in plain language. Use only the notes. "
        "Say what each test measures and how the confirmed value sits against the printed range. "
        "Do not diagnose, prescribe, or add a number, unit, or range that is not in the notes. "
        "Say when information is missing.",
        checked,
    )
    if model_text:
        text = model_text.strip() + "\n\nChecked notes:\n" + checked
    else:
        text = checked + "\n\nA local language model is not running, so this is the checked note only."
    return jsonify({"text": text, "model_used": bool(model_text)})


def _owned(user_id, report_id):
    report = Session.get(MedicalReport, report_id)
    if report is None or report.user_id != user_id:
        return None
    return report


def _owned_result(user_id, report_id, result_id):
    result = Session.get(MedicalTestResult, result_id)
    if result is None or result.user_id != user_id or result.report_id != report_id:
        return None
    return result


def _result_from_payload(user_id, report_id, payload, source):
    name = str(payload.get("test_name") or "").strip()
    if len(name) < 2:
        raise ValueError("Enter the test name.")
    value = optional_float(payload.get("value"))
    low = optional_float(payload.get("range_low"))
    high = optional_float(payload.get("range_high"))
    range_text = str(payload.get("range_text") or "").strip()[:120]
    parsed_low, parsed_high = bounds_from_text(range_text)
    if low is None:
        low = parsed_low
    if high is None:
        high = parsed_high
    if low is not None and high is not None and low > high:
        raise ValueError("The reference range low is higher than the high. Check the range.")
    if not range_text and low is not None and high is not None:
        range_text = f"{low:g}-{high:g}"
    text = "" if value is None else f"{value:g}"
    return MedicalTestResult(
        user_id=user_id,
        report_id=report_id,
        test_name=name[:160],
        test_key=normalize_key(name),
        value=value,
        value_text=text,
        unit=str(payload.get("unit") or "").strip()[:40],
        range_low=low,
        range_high=high,
        range_text=range_text,
        result_status=str(payload.get("result_status") or "").strip()[:40],
        confidence="low" if value is None else "high",
        confirmed=False,
        source=source,
    )


def _report_summary(report):
    facts = document_facts(report.extracted_text or "")
    confirmed = sum(1 for item in report.results if item.confirmed)
    return {
        "id": report.id,
        "name": report.original_name,
        "display_name": _display_name(report, facts),
        "patient_name": facts["patient_name"],
        "laboratory_name": facts["laboratory_name"],
        "category": report.category,
        "status": report.status,
        "report_date": report.report_date.isoformat() if report.report_date else None,
        "collection_date": report.collection_date.isoformat() if report.collection_date else None,
        "generated_on": report.generated_on.isoformat() if report.generated_on else None,
        "registered_on": report.registered_on.isoformat() if report.registered_on else None,
        "created_at": report.created_at.isoformat() if report.created_at else None,
        "page_count": _page_count(report),
        "result_count": len(report.results),
        "confirmed_count": confirmed,
        "review_count": len(report.results) - confirmed,
    }


def _report_detail(report):
    body = _report_summary(report)
    body.update(
        {
            "media_type": report.media_type or "",
            "extracted_text": report.extracted_text,
            "extraction_note": report.extraction_note,
            "results": [_result_json(item, _section_for_result(report, item)) for item in report.results],
        }
    )
    return body


def _section_for_result(report, result):
    sections = section_for_lines(report.extracted_text or "")
    return sections.get((result.source_text or "").strip(), "")


def _page_count(report):
    found = [int(number) for number in re.findall(r"\bPage\s+(\d+)\b", report.extracted_text or "", flags=re.IGNORECASE)]
    if found:
        return max(found)
    path = Path(current_app.config["UPLOAD_FOLDER"]) / (report.stored_name or "")
    if path.suffix.lower() != ".pdf" or not path.exists():
        return None
    try:
        import pymupdf

        with pymupdf.open(path) as document:
            return document.page_count
    except Exception:
        return None


def _display_name(report, facts):
    when = report.report_date.isoformat() if report.report_date else ""
    if facts["patient_name"] and when:
        return f"{facts['patient_name']} · {when}"
    if facts["patient_name"]:
        return facts["patient_name"]
    stem = Path(report.original_name).stem.replace("_", " ").strip()
    return stem[:80] or "Report"


def _refresh_extraction(report):
    """Replace an unconfirmed extraction when the parser can now read the saved text."""
    if any(item.confirmed or item.source != "report_extraction" for item in report.results):
        return
    text = report.extracted_text or ""
    if not text_is_usable(text):
        return
    rows = parse_results(text)
    if not rows:
        return
    current = [(item.test_key, item.value, item.unit or "", item.range_text or "") for item in report.results]
    fresh = [(item["test_key"], item["value"], item["unit"] or "", item["range_text"] or "") for item in rows]
    dates = find_report_dates(text)
    dates_missing = report.report_date is None and (dates.get("collection") or dates.get("reported"))
    if current == fresh and not dates_missing:
        return
    for item in list(report.results):
        Session.delete(item)
    Session.flush()
    for item in rows:
        item.pop("section", None)
        Session.add(MedicalTestResult(user_id=report.user_id, report_id=report.id, confirmed=False, **item))
    if report.collection_date is None:
        report.collection_date = dates.get("collection")
    if report.generated_on is None:
        report.generated_on = dates.get("reported")
    if report.registered_on is None:
        report.registered_on = dates.get("registered")
    if report.report_date is None:
        report.report_date = dates.get("collection") or dates.get("reported")
    report.status = "needs_review" if any(row["confidence"] != "high" or row["value"] is None for row in rows) else "extracted"
    Session.commit()
    Session.refresh(report)


def _result_changed(result, updated):
    return not (
        result.test_name == updated.test_name
        and _same_number(result.value, updated.value)
        and (result.unit or "") == (updated.unit or "")
        and (result.range_text or "") == (updated.range_text or "")
        and (result.result_status or "") == (updated.result_status or "")
    )


def _same_number(left, right):
    if left is None and right is None:
        return True
    if left is None or right is None:
        return False
    return abs(float(left) - float(right)) < 0.0001


def _result_json(result, section=""):
    explanation = explain_result(result)
    return {
        "id": result.id,
        "test_name": result.test_name,
        "value": result.value,
        "unit": result.unit,
        "range_low": result.range_low,
        "range_high": result.range_high,
        "range_text": result.range_text or "",
        "result_status": result.result_status or "",
        "source_text": result.source_text or "",
        "confidence": result.confidence or "high",
        "verification_status": _verification_status(result),
        "confirmed": result.confirmed,
        "source": result.source,
        "section": section,
        "position": explanation["position"],
        "explanation": explanation["text"],
        "question": explanation["question"],
    }


def _verification_status(result):
    if result.confirmed:
        return "confirmed"
    if result.value is None or (result.confidence or "") == "low":
        return "needs_review"
    if result.source == "edited":
        return "edited"
    if result.source == "manual":
        return "edited"
    return "extracted"


def _optional_date(value):
    if value in (None, "", "null"):
        return None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("Use a date in YYYY-MM-DD form.") from None
