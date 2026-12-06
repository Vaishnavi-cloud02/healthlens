import re
from datetime import date
from pathlib import Path

_SKIP = {
    "page",
    "date",
    "age",
    "phone",
    "report",
    "sample",
    "patient",
    "name",
    "sex",
    "male",
    "female",
    "years",
    "year",
    "yrs",
    "dob",
    "address",
    "doctor",
    "lab",
    "laboratory",
    "collected",
    "printed",
    "registered",
    "registration",
    "reference",
    "referencerange",
    "normalrange",
    "range",
    "method",
    "interpretation",
    "comment",
    "comments",
    "note",
    "notes",
    "biologicalreference",
    "biologicalreferenceinterval",
    "id",
    "specimen",
    "history",
    "previous",
    "historical",
    "prior",
    "normal",
    "abnormal",
    "borderline",
    "high",
    "low",
    "healthy",
    "unhealthy",
    "prediabetes",
    "diabetes",
    "diabetic",
    "desirable",
    "optimal",
    "gdl",
    "mgdl",
    "millioncumm",
    "cumm",
}

_RANGE = re.compile(
    r"(?P<low>\d+(?:\.\d+)?)\s*(?:-|to)\s*(?P<high>\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
_ONE_SIDED = re.compile(r"(?P<sign>>=|<=|≥|≤|>|<)\s*(?P<bound>\d+(?:\.\d+)?)")
_UNIT = re.compile(
    r"(?:"
    r"10\s*\^\s*[0-9]+\s*/\s*(?:[\u00b5\u03bc]L|uL)"
    r"|mL/min/1\.73\s*m(?:2|\u00b2)"
    r"|million\s*/\s*cu\.?\s*mm|millions?\s*/\s*cmm|cells\s*/\s*cu\.?\s*mm|/\s*cu\.?\s*mm|cu\.?\s*mm"
    r"|mg/dL|g/dL|mmol/L|[\u00b5\u03bc]mol/L|umol/L|ng/mL|pg/mL|mIU/L|[\u00b5\u03bc]IU/mL|uIU/mL"
    r"|IU/L|U/L|million/cumm|mill/cumm|cells/[\u00b5\u03bc]L|fL|pg|%"
    r")",
    re.IGNORECASE,
)
_VALUE = re.compile(r"(?<![A-Za-z\d.])(\d{1,4}(?:\.\d{1,3})?)(?![A-Za-z\d.])")
_DATE_TOKEN = re.compile(r"\b(?:20\d{2}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]20\d{2})\b")
_STATUS = re.compile(r"\b(High|Low|Normal|Borderline|Abnormal|Upper limit)\b", re.IGNORECASE)
_MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}
_MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
_NAMED_DATE = re.compile(rf"\b(\d{{1,2}})\s+({_MONTH})\s+((?:19|20)\d{{2}})\b", re.IGNORECASE)
_NOISE = re.compile(
    r"\b(patient name|patient id|date of birth|age\s*/\s*sex|report id|sample type|barcode|order id|"
    r"referred|not for medical|fictional|synthetic|investigation report|report note|page\s+\d+)\b",
    re.IGNORECASE,
)
_TABLE_HEAD = re.compile(r"\btest\b.+\bresult\b.+\bunit\b", re.IGNORECASE)
_HISTORY = re.compile(r"\b(previous results?|historical results?|past results?|result history)\b", re.IGNORECASE)
_CURRENT = re.compile(r"\b(current report|this report|present results?)\b", re.IGNORECASE)
_RANGE_LABEL = re.compile(
    r"\b(reference range|normal range|biological reference interval|biological reference|ref\.?\s*range)\b",
    re.IGNORECASE,
)
_DATE_LABELS = (
    ("collection", r"(?:sample collected|collection date|collected on|collected)"),
    ("reported", r"(?:reported on|report date|reported date|generated on|printed on)"),
    ("registered", r"(?:registration date|registered on|reg\.?\s*date)"),
)


def normalize_key(name):
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower())


def text_is_usable(text):
    return sum(character.isalpha() for character in (text or "")) >= 12


def find_report_dates(text):
    """Read only dates that sit next to a collection, report, or registration label."""
    scoped = "\n".join(_lines_outside_history(text or ""))
    found = {}
    date_body = rf"(?:{_NAMED_DATE.pattern}|{_DATE_TOKEN.pattern})"
    for key, label in _DATE_LABELS:
        match = re.search(label + r"\s*[:\-]?\s*(" + date_body + ")", scoped, re.IGNORECASE)
        if not match:
            continue
        parsed = _parse_date_token(match.group(1))
        if parsed is not None:
            found[key] = parsed
    if "collection" not in found:
        sample = re.search(r"\bSample\s+(" + _NAMED_DATE.pattern + ")", scoped, re.IGNORECASE)
        if sample:
            parsed = _parse_date_token(sample.group(1))
            if parsed is not None:
                found["collection"] = parsed
    return found


def find_report_date(text):
    """Prefer the collection date, then the report date. Never guess from an unlabeled date."""
    found = find_report_dates(text)
    return found.get("collection") or found.get("reported")


def parse_results(text):
    found = []
    seen = set()
    in_history = False
    pending = None
    section = ""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if _HISTORY.search(line):
            in_history = True
            continue
        if _CURRENT.search(line):
            in_history = False
            if not _VALUE.search(line):
                continue
        if in_history or _is_noise(line):
            continue
        if _is_heading(line):
            label = _section_label(line)
            if label:
                section = label
            continue
        attached = _attach_range(line, found, pending)
        if attached:
            pending = None
            continue
        row = _parse_line(line)
        if row is None or row["test_key"] in seen or row["test_key"] in _SKIP:
            continue
        row["section"] = section
        found.append(row)
        seen.add(row["test_key"])
        pending = len(found) - 1 if row["range_low"] is None and row["range_high"] is None and not row["range_text"] else None
        if len(found) == 80:
            break
    return found


def document_facts(text):
    """Names and labeled dates printed on the report. Missing fields stay blank."""
    raw = text or ""
    patient = ""
    named = re.search(r"Patient Name\s*[:\-]?\s*(.+?)\s+Patient ID\b", raw, re.IGNORECASE)
    if named is None:
        named = re.search(r"Patient Name\s*[:\-]?\s*([A-Za-z][A-Za-z .()]{1,80})", raw, re.IGNORECASE)
    if named:
        patient = re.sub(r"\s+", " ", named.group(1)).strip(" :-")
    laboratory = ""
    for raw_line in raw.splitlines():
        compact = re.sub(r"\s+", " ", raw_line).strip()
        if re.search(r"laborator", compact, re.IGNORECASE) and "report" not in compact.lower() and len(compact) <= 80:
            laboratory = compact
            break
    return {"patient_name": patient, "laboratory_name": laboratory}


def section_for_lines(text):
    """Map each source line to the panel heading that precedes it."""
    current = ""
    found = {}
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line or _is_noise(line):
            continue
        if _is_heading(line):
            label = _section_label(line)
            if label:
                current = label
            continue
        if current:
            found.setdefault(line, current)
    return found


def bounds_from_text(text):
    normalized = _dashes(text or "")
    match = _RANGE.search(normalized)
    if not match:
        return None, None
    low = float(match.group("low"))
    high = float(match.group("high"))
    if low > high:
        return None, None
    return low, high


def read_document(path):
    suffix = Path(path).suffix.lower()
    if suffix == ".pdf":
        return _read_pdf(path)
    if suffix in {".jpg", ".jpeg", ".png"}:
        text, note = _ocr_image(path)
        return text, note
    return "", "This file was stored, but its text was not extracted."


def _read_pdf(path):
    digital = ""
    reader = ""
    try:
        digital = _pymupdf_text(path)
        reader = "PyMuPDF"
    except Exception:
        digital = ""
    if not text_is_usable(digital):
        try:
            digital = _pypdf_text(path)
            reader = "pypdf"
        except Exception:
            digital = digital or ""
    if text_is_usable(digital):
        return digital.strip(), f"Text was taken from the PDF with {reader}. Check it before confirming."
    ocr_text, ocr_note = _ocr_pdf(path)
    if text_is_usable(ocr_text):
        return ocr_text.strip(), ocr_note
    if digital.strip():
        return digital.strip(), "The PDF text was too short to use, and the scan was not readable. The original file is saved."
    return "", ocr_note or "This PDF could not be read. The original file is saved."


def _pymupdf_text(path):
    try:
        import pymupdf
    except Exception:
        import fitz as pymupdf

    document = pymupdf.open(path)
    try:
        parts = []
        for page in document:
            try:
                parts.append(page.get_text("text", sort=True) or "")
            except TypeError:
                parts.append(page.get_text("text") or "")
        return "\n".join(parts)
    finally:
        document.close()


def _pypdf_text(path):
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _tesseract_cmd():
    import shutil

    found = shutil.which("tesseract")
    if found:
        return found
    candidate = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if candidate.exists():
        return str(candidate)
    return None


def _ocr_image(path):
    command = _tesseract_cmd()
    if not command:
        return "", "Tesseract OCR is not installed, so this image was stored without extracted text."
    try:
        import pytesseract
        from PIL import Image

        pytesseract.pytesseract.tesseract_cmd = command
        text = pytesseract.image_to_string(Image.open(path)) or ""
    except Exception:
        return "", "Tesseract could not read this image. The original file is saved."
    cleaned = text.strip()
    if not text_is_usable(cleaned):
        return cleaned, "Tesseract read this image and found little or no text. The original file is saved."
    return cleaned, "Text was read from the image with Tesseract. Check it before confirming."


def _ocr_pdf(path):
    command = _tesseract_cmd()
    if not command:
        return "", "This PDF has little or no selectable text. Tesseract OCR is not installed, so a scan was not read."
    try:
        import pypdfium2 as pdfium
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = command
        document = pdfium.PdfDocument(str(path))
        pages = []
        for index in range(min(len(document), 12)):
            bitmap = document[index].render(scale=2)
            pages.append(pytesseract.image_to_string(bitmap.to_pil()) or "")
        document.close()
        text = "\n".join(pages).strip()
    except Exception:
        return "", "This PDF has little or no selectable text, and the scan could not be read. The original file is saved."
    if not text_is_usable(text):
        return text, "Tesseract read this scanned PDF and found little or no text. The original file is saved."
    return text, "Text was read from the scanned PDF with Tesseract. Check it before confirming."


def _lines_outside_history(text):
    kept = []
    in_history = False
    for raw_line in (text or "").splitlines():
        if _HISTORY.search(raw_line):
            in_history = True
            continue
        if _CURRENT.search(raw_line):
            in_history = False
        if not in_history:
            kept.append(raw_line)
    return kept


def _parse_date_token(token):
    named = _NAMED_DATE.fullmatch((token or "").strip())
    if named:
        month = _MONTHS.get(named.group(2).lower())
        if month is None:
            return None
        try:
            return date(int(named.group(3)), month, int(named.group(1)))
        except ValueError:
            return None
    iso = re.fullmatch(r"(20\d{2})-(\d{2})-(\d{2})", token)
    if iso:
        try:
            return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        except ValueError:
            return None
    match = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](20\d{2})", token)
    if not match:
        return None
    first = int(match.group(1))
    second = int(match.group(2))
    year = int(match.group(3))
    try:
        if first > 12 and second <= 12:
            return date(year, second, first)
        if second > 12 and first <= 12:
            return date(year, first, second)
    except ValueError:
        return None
    return None


def _dashes(text):
    return (
        text.replace("\u2010", "-")
        .replace("\u2011", "-")
        .replace("\u2012", "-")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2212", "-")
    )


def _name_before_number(line):
    name, _end = _name_span(_prepare(line))
    return name


def _name_span(cleaned):
    """Return the test name and the index where the measured value begins.

    A leading assay code such as 25-OH stays in the name. The next separate
    number is the result.
    """
    offset = 0
    prefix = re.match(r"\s*\d+\s*-\s*[A-Za-z0-9]+", cleaned)
    if prefix:
        offset = prefix.end()
    match = re.search(r"(?<![A-Za-z\d.])\d", cleaned[offset:])
    if not match:
        return "", 0
    value_at = offset + match.start()
    end = value_at
    unit = _UNIT.search(cleaned, offset)
    if unit and offset <= unit.start() < value_at:
        end = unit.start()
    name = re.sub(r"[\s:./\-]+$", "", cleaned[:end]).strip()
    return re.sub(r"\s+", " ", name), end


def _prepare(line):
    cleaned = _dashes(line)
    cleaned = _DATE_TOKEN.sub(" ", cleaned)
    cleaned = _NAMED_DATE.sub(" ", cleaned)
    cleaned = re.sub(
        r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\s*/\s*(?:19|20)\d{2}\b",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\bage\b\s*[:\-]?\s*\d+(?:\.\d+)?(?:\s*(?:years|yrs|y))?",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\b(?:previous|prior)\b\s*[:\-]?\s*\d+(?:\.\d+)?",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    return cleaned


def _attach_range(line, found, pending):
    if pending is None or not found:
        return False
    phrase = _range_phrase(line)
    if phrase is None:
        return False
    low, high, text = phrase
    row = found[pending]
    row["range_low"] = low
    row["range_high"] = high
    row["range_text"] = text
    if row["value"] is not None:
        row["confidence"] = "high"
    return True


def _range_phrase(line):
    """A line that is only a reference range, optionally with its label and unit."""
    cleaned = _prepare(line)
    without_label = _RANGE_LABEL.sub(" ", cleaned)
    without_unit = _UNIT.sub(" ", without_label)
    match = _RANGE.search(without_unit)
    if not match:
        return None
    leftover = re.sub(r"[\s:.\-]+", "", without_unit[: match.start()] + without_unit[match.end() :])
    if leftover:
        return None
    low = float(match.group("low"))
    high = float(match.group("high"))
    if low > high:
        return None
    original = _range_slice(line, match.group(0))
    return low, high, original


def _range_slice(original, normalized_span):
    cleaned = _dashes(original)
    match = _RANGE.search(cleaned)
    if not match:
        return normalized_span
    end = match.end()
    unit = _UNIT.search(original[end : end + 24])
    if unit and unit.start() <= 2:
        end = end + unit.end()
    return original[match.start() : end].strip()


def _is_noise(line):
    return bool(_NOISE.search(line) or _TABLE_HEAD.search(line))


def _is_heading(line):
    if _is_noise(line) or re.search(r"laborator", line, re.IGNORECASE):
        return False
    if _VALUE.search(_prepare(line)):
        return False
    letters = sum(character.isalpha() for character in line)
    return 3 <= letters <= 60 and len(line.strip()) <= 60


def _section_label(line):
    key = normalize_key(line)
    if "completebloodcount" in key or key == "cbc" or key.endswith("cbc"):
        return "CBC"
    if "bloodsugar" in key:
        return "Blood Sugar"
    if "lipid" in key:
        return "Lipid Profile"
    if "kidney" in key or "renal" in key:
        return "Kidney Function"
    if "liver" in key:
        return "Liver Function"
    if "vitamin" in key:
        return "Vitamin Profile"
    if "iron" in key:
        return "Iron Profile"
    if "thyroid" in key:
        return "Thyroid Profile"
    if "electrolyte" in key:
        return "Electrolytes"
    if "urine" in key:
        return "Urine Examination"
    label = re.sub(r"\s+", " ", line).strip()
    return label[:48]


def _rejected_name(name):
    letters = sum(character.isalpha() for character in name)
    if letters < 3:
        return True
    compact = re.sub(r"\s+", "", name)
    if _UNIT.fullmatch(compact):
        return True
    return bool(re.fullmatch(r"(healthy|unhealthy|pre[-\s]?diabetes|diabetes|diabetic|desirable|optimal)", name, re.IGNORECASE))


def _parse_line(line):
    cleaned = _prepare(line)
    name, name_end = _name_span(cleaned)
    key = normalize_key(name)
    if len(name) < 2 or key in _SKIP or _rejected_name(name):
        return None
    searchable = (" " * name_end) + cleaned[name_end:]
    unit_match = _UNIT.search(searchable)
    unit = unit_match.group(0) if unit_match else ""
    if unit_match:
        searchable = searchable[: unit_match.start()] + (" " * (unit_match.end() - unit_match.start())) + searchable[unit_match.end() :]
    low = high = None
    range_text = ""
    span = _RANGE.search(searchable)
    if span and float(span.group("low")) <= float(span.group("high")):
        low = float(span.group("low"))
        high = float(span.group("high"))
        range_text = _range_slice(line, span.group(0))
        searchable = searchable[: span.start()] + (" " * (span.end() - span.start())) + searchable[span.end() :]
    else:
        sided = _ONE_SIDED.search(searchable)
        if sided:
            bound = float(sided.group("bound"))
            sign = sided.group("sign")
            range_text = sided.group(0).strip()
            if sign in {"<", "<=", "≤"}:
                high = bound
            else:
                low = bound
            searchable = searchable[: sided.start()] + (" " * (sided.end() - sided.start())) + searchable[sided.end() :]
    numbers = []
    for match in _VALUE.finditer(searchable):
        token = match.group(1)
        number = float(token)
        if "." not in token and 1900 <= number <= 2100:
            continue
        numbers.append(number)
    status_match = _STATUS.search(cleaned[name_end:])
    result_status = status_match.group(1) if status_match else ""
    if len(numbers) == 1:
        value = numbers[0]
        confidence = "high"
    elif len(numbers) == 0 and (low is not None or high is not None):
        value = None
        confidence = "low"
    else:
        if not numbers:
            return None
        value = None
        confidence = "low"
    return {
        "test_name": name[:160],
        "test_key": key[:160],
        "value": value,
        "value_text": "" if value is None else f"{value:g}",
        "unit": unit[:40],
        "range_low": low,
        "range_high": high,
        "range_text": range_text[:120],
        "result_status": result_status[:40],
        "source_text": line[:500],
        "confidence": confidence,
        "source": "report_extraction",
    }
