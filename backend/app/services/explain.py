_NOTES = {
    "hemoglobin": "Hemoglobin is the protein in red blood cells that carries oxygen.",
    "hb": "Hemoglobin is the protein in red blood cells that carries oxygen.",
    "glucose": "Glucose is the amount of sugar measured in the blood sample.",
    "fastingglucose": "Fasting glucose is the blood sugar measured after a period without food, as defined by the laboratory.",
    "hba1c": "HbA1c reflects the share of hemoglobin that has glucose attached. Laboratories use it as a longer-term glucose marker.",
    "cholesterol": "Total cholesterol is a blood measurement of cholesterol carried in the circulation.",
    "hdl": "HDL cholesterol is one fraction of blood cholesterol reported by the laboratory.",
    "ldl": "LDL cholesterol is one fraction of blood cholesterol reported by the laboratory.",
    "triglycerides": "Triglycerides are a type of fat measured in the blood sample.",
    "tsh": "TSH is a signal from the pituitary gland that is related to thyroid activity.",
    "creatinine": "Creatinine is a waste product measured in blood and used by laboratories when they look at kidney filtration.",
    "vitaminb12": "Vitamin B12 is a vitamin measured in the blood sample.",
    "vitamind": "Vitamin D is reported by laboratories from a blood measurement, often as 25-hydroxyvitamin D.",
    "platelets": "Platelets are the blood cells involved in clotting. The count is what the laboratory measured.",
    "wbc": "The white blood cell count is the laboratory's count of those cells in the sample.",
    "rbc": "The red blood cell count is the laboratory's count of those cells in the sample.",
}

_ALIASES = {
    "hb": "hemoglobin",
    "hba1c": "hba1c",
    "glycatedhemoglobin": "hba1c",
    "tsh": "tsh",
    "hdlcholesterol": "hdl",
    "ldlcholesterol": "ldl",
    "totalcholesterol": "cholesterol",
    "b12": "vitaminb12",
    "vitamind25oh": "vitamind",
    "plateletcount": "platelets",
    "leucocytes": "wbc",
    "leukocytes": "wbc",
    "haemoglobin": "hemoglobin",
    "glucosefasting": "fastingglucose",
    "fastingbloodsugar": "fastingglucose",
    "rbccount": "rbc",
    "redbloodcellcount": "rbc",
    "serumcreatinine": "creatinine",
}


def range_position(value, low, high):
    if value is None or low is None or high is None:
        return "unknown"
    if low <= value <= high:
        return "within"
    return "outside"


def explain_result(result):
    key = _ALIASES.get(result.test_key, result.test_key)
    measures = _NOTES.get(key) or _NOTES.get(result.test_key)
    if not result.confirmed or result.value is None:
        return {
            "position": "unknown",
            "measures": measures or "",
            "text": (
                "Preliminary only. This line is not confirmed, so it is not treated as a verified measurement."
            ),
            "question": "What does this result mean for me, and does it need to be repeated?",
        }
    position = range_position(result.value, result.range_low, result.range_high)
    value_bit = result.value_text or ("not recorded" if result.value is None else str(result.value))
    unit = f" {result.unit}" if result.unit else ""
    lines = [f"Confirmed value: {result.test_name} {value_bit}{unit}."]
    if not result.unit:
        lines.append("No unit was recorded with this result.")
    if result.range_low is not None and result.range_high is not None:
        lines.append(
            f"The range printed with this result is {result.range_low:g}–{result.range_high:g}{unit}."
        )
        if position == "within":
            lines.append("That recorded value sits inside the printed range.")
        else:
            lines.append("That recorded value sits outside the printed range.")
    else:
        lines.append("No reference range was printed with this result, so HealthLens does not compare it with one.")
    if measures:
        lines.append(measures)
    else:
        lines.append("HealthLens does not have a checked plain-language note for this test name.")
    lines.append(
        "Laboratory ranges differ between laboratories. One result does not confirm a disease. "
        "HealthLens does not diagnose, prescribe, or suggest a medicine change. "
        "A clinician can interpret this with the rest of your history."
    )
    return {
        "position": position,
        "measures": measures or "",
        "text": " ".join(lines),
        "question": "What does this result mean for me, and does it need to be repeated?",
    }
