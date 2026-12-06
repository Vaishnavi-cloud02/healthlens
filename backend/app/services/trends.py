def build_series(results):
    grouped = {}
    for result in results:
        if not result.confirmed or result.value is None:
            continue
        key = (result.test_key, (result.unit or "").strip().lower())
        grouped.setdefault(key, []).append(result)

    series = []
    for (test_key, _unit), items in grouped.items():
        items.sort(key=lambda item: ((item.report.report_date or item.created_at.date()), item.id))
        points = []
        for item in items:
            points.append(
                {
                    "date": item.report.report_date.isoformat() if item.report and item.report.report_date else None,
                    "value": item.value,
                    "range_low": item.range_low,
                    "range_high": item.range_high,
                    "report_id": item.report_id,
                }
            )
        change = None
        comparable = [point for point in points if point["date"] and point["value"] is not None]
        if len(comparable) >= 2 and comparable[-2]["value"] not in (None, 0):
            change = round((comparable[-1]["value"] - comparable[-2]["value"]) / comparable[-2]["value"] * 100, 1)
        series.append(
            {
                "test_key": test_key,
                "test_name": items[-1].test_name,
                "unit": items[-1].unit,
                "points": points,
                "change_percent": change if len(comparable) >= 2 else None,
            }
        )
    series.sort(key=lambda item: item["test_name"].lower())
    return series
