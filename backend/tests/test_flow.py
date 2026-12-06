import io
import unittest
import uuid

from pypdf import PdfReader

from app import create_app
from app.services.extract import parse_results


def _pdf_bytes():
    stream = (
        b"BT /F1 12 Tf 50 720 Td (Collected 2026-11-20) Tj "
        b"0 -20 Td (Hemoglobin 13.2 g/dL 12.0-15.5) Tj ET"
    )
    parts = []

    def add(body):
        parts.append(body)
        return len(parts)

    add(b"<< /Type /Catalog /Pages 2 0 R >>")
    add(b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>")
    add(
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"
    )
    add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, body in enumerate(parts, start=1):
        offsets.append(len(out))
        out.extend(f"{index} 0 obj\n".encode())
        out.extend(body)
        out.extend(b"\nendobj\n")
    xref = len(out)
    out.extend(f"xref\n0 {len(parts) + 1}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode())
    out.extend(
        f"trailer << /Size {len(parts) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    )
    return bytes(out)


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()
        self.email = f"flow-{uuid.uuid4().hex[:10]}@healthlens.local"
        created = self.client.post(
            "/api/auth/register",
            json={"name": "Flow", "email": self.email, "password": "local-pass"},
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        self.token = created.get_json()["token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def test_pdf_text_is_readable(self):
        data = _pdf_bytes()
        text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
        self.assertIn("Hemoglobin", text)
        self.assertTrue(parse_results(text))

    def test_saved_records_stay_with_the_account(self):
        profile = self.client.put(
            "/api/profile",
            headers=self.headers,
            json={
                "name": "Flow",
                "dietary_preference": "vegetarian",
                "water_target_ml": 1800,
                "allergies": "",
            },
        )
        self.assertEqual(profile.status_code, 200, profile.get_data(as_text=True))
        self.assertEqual(profile.get_json()["water_target_ml"], 1800)

        upload = self.client.post(
            "/api/reports",
            headers=self.headers,
            data={"category": "Laboratory", "file": (io.BytesIO(_pdf_bytes()), "lab.pdf")},
            content_type="multipart/form-data",
        )
        self.assertEqual(upload.status_code, 201, upload.get_data(as_text=True))
        report = upload.get_json()
        self.assertIn("Hemoglobin", report["extracted_text"])
        self.assertEqual(report["report_date"], "2026-11-20")
        self.assertEqual(len(report["results"]), 1)
        self.assertFalse(report["results"][0]["confirmed"])

        confirmed = self.client.post(f"/api/reports/{report['id']}/confirm", headers=self.headers)
        self.assertEqual(confirmed.status_code, 200)
        self.assertTrue(confirmed.get_json()["results"][0]["confirmed"])

        trends = self.client.get("/api/trends", headers=self.headers)
        self.assertEqual(trends.status_code, 200)
        self.assertEqual(trends.get_json()["series"][0]["test_name"], "Hemoglobin")

        food = self.client.post(
            "/api/food",
            headers=self.headers,
            json={"name": "Cooked rice", "meal_type": "lunch", "date": "2026-12-02"},
        )
        self.assertEqual(food.status_code, 201, food.get_data(as_text=True))
        self.assertIsNone(food.get_json()["energy_kcal"])

        water = self.client.post(
            "/api/water",
            headers=self.headers,
            json={"date": "2026-12-02", "amount_ml": 250, "beverage": "water"},
        )
        self.assertEqual(water.status_code, 201)

        checkin = self.client.post("/api/checkins", headers=self.headers, json={"date": "2026-12-02"})
        self.assertEqual(checkin.status_code, 200)
        self.assertTrue(checkin.get_json()["submitted"])
        self.assertIsNone(checkin.get_json()["steps"])

        ideas = self.client.get("/api/recommendations", headers=self.headers, query_string={"date": "2026-12-02"})
        self.assertEqual(ideas.status_code, 200, ideas.get_data(as_text=True))

        insight = self.client.get("/api/insights", headers=self.headers, query_string={"date": "2026-12-02"})
        self.assertEqual(insight.status_code, 200)
        self.assertIsNone(insight.get_json()["steps"])
        again = self.client.get("/api/insights", headers=self.headers, query_string={"date": "2026-12-02"})
        self.assertEqual(again.get_json()["text"], insight.get_json()["text"])

        answer = self.client.post(
            "/api/assistant/messages",
            headers=self.headers,
            json={"message": "What did I log today?", "date": "2026-12-02"},
        )
        self.assertEqual(answer.status_code, 200, answer.get_data(as_text=True))
        self.assertIn("not a diagnosis", answer.get_json()["body"].lower())

        device = self.client.post("/api/devices/connect", headers=self.headers)
        self.assertEqual(device.get_json()["status"], "not_connected")

        other = self.client.post(
            "/api/auth/register",
            json={"name": "Other", "email": f"other-{uuid.uuid4().hex[:8]}@healthlens.local", "password": "local-pass"},
        )
        other_headers = {"Authorization": f"Bearer {other.get_json()['token']}"}
        hidden = self.client.get("/api/reports", headers=other_headers)
        self.assertEqual(hidden.get_json()["reports"], [])

    def test_unreadable_image_is_stored_without_invented_text(self):
        png = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
            b"\x00\x00\x00\x03\x00\x01\x00\x05\xfe\xd4\xef\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        upload = self.client.post(
            "/api/reports",
            headers=self.headers,
            data={"category": "Laboratory", "file": (io.BytesIO(png), "scan.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(upload.status_code, 201, upload.get_data(as_text=True))
        body = upload.get_json()
        self.assertEqual(body["extracted_text"], "")
        self.assertIn("Tesseract", body["extraction_note"])
        self.assertEqual(body["results"], [])
        self.assertEqual(body["status"], "extraction_failed")

    def test_the_same_file_is_not_saved_twice(self):
        payload = {"category": "Laboratory", "file": (io.BytesIO(_pdf_bytes()), "lab.pdf")}
        first = self.client.post(
            "/api/reports",
            headers=self.headers,
            data=payload,
            content_type="multipart/form-data",
        )
        self.assertEqual(first.status_code, 201, first.get_data(as_text=True))
        early = self.client.post(
            f"/api/reports/{first.get_json()['id']}/explain",
            headers=self.headers,
        )
        self.assertEqual(early.status_code, 400)
        confirmed = self.client.post(
            f"/api/reports/{first.get_json()['id']}/confirm",
            headers=self.headers,
        )
        self.assertEqual(confirmed.status_code, 200)
        second = self.client.post(
            "/api/reports",
            headers=self.headers,
            data={"category": "Laboratory", "file": (io.BytesIO(_pdf_bytes()), "lab.pdf")},
            content_type="multipart/form-data",
        )
        self.assertEqual(second.status_code, 200, second.get_data(as_text=True))
        self.assertTrue(second.get_json()["duplicate"])
        self.assertEqual(second.get_json()["id"], first.get_json()["id"])
        self.assertEqual(second.get_json()["status"], "confirmed")
        self.assertTrue(second.get_json()["results"][0]["confirmed"])
        listed = self.client.get("/api/reports", headers=self.headers)
        self.assertEqual(len(listed.get_json()["reports"]), 1)

    def test_recommendation_counts_feedback_and_restrictions(self):
        profile = self.client.put(
            "/api/profile",
            headers=self.headers,
            json={"name": "Flow", "dietary_preference": "vegetarian", "food_likes": "palak", "allergies": ""},
        )
        self.assertEqual(profile.status_code, 200, profile.get_data(as_text=True))
        food = self.client.post(
            "/api/food",
            headers=self.headers,
            json={"name": "2 roti-dall", "meal_type": "lunch", "date": "2026-12-04"},
        )
        self.assertEqual(food.status_code, 201, food.get_data(as_text=True))
        listed = self.client.get("/api/recommendations", headers=self.headers, query_string={"date": "2026-12-04"})
        self.assertEqual(listed.status_code, 200, listed.get_data(as_text=True))
        body = listed.get_json()
        self.assertEqual(body["analysis"]["food_entries"], 1)
        self.assertEqual(body["analysis"]["foods_named"], ["roti", "dall"])
        self.assertIn("Add a weight in grams", body["analysis"]["summary"])
        self.assertIsNone(body["analysis"]["totals"]["protein_g"])
        titles = [item["title"] for item in body["recommendations"]]
        self.assertIn("Palak dal", titles)
        self.assertNotIn("A vegetable side", titles)
        card = next(item for item in body["recommendations"] if item["title"] == "Palak dal")
        self.assertIn("USDA", card["source"]["organization"])
        self.assertNotIn("preference not set", card["reason"])

        saved = self.client.post(
            f"/api/recommendations/{card['id']}/feedback",
            headers=self.headers,
            json={"action": "save"},
        )
        self.assertEqual(saved.status_code, 200)
        again = self.client.get("/api/recommendations", headers=self.headers, query_string={"date": "2026-12-04"})
        kept = [item for item in again.get_json()["recommendations"] if item["title"] == "Palak dal"]
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["status"], "saved")

        disliked = self.client.post(
            f"/api/recommendations/{kept[0]['id']}/feedback",
            headers=self.headers,
            json={"action": "dislike"},
        )
        self.assertEqual(disliked.status_code, 200)
        hidden = self.client.get("/api/recommendations", headers=self.headers, query_string={"date": "2026-12-04"})
        hidden_titles = [item["title"] for item in hidden.get_json()["recommendations"]]
        self.assertNotIn("Palak dal", hidden_titles)


    def test_health_connect_sync_does_not_invent_a_connection(self):
        day = "2026-12-03"
        browser = self.client.post("/api/devices/connect", headers=self.headers)
        self.assertEqual(browser.status_code, 200)
        self.assertEqual(browser.get_json()["status"], "not_connected")
        self.assertIn("browser", browser.get_json()["message"].lower())

        blocked = self.client.post(
            "/api/activity/health-connect/sync",
            headers=self.headers,
            json={"date": day, "availability": "available", "permissions": _granted(), "exercise": "run"},
        )
        self.assertEqual(blocked.status_code, 400)

        missing_app = self.client.post(
            "/api/activity/health-connect/sync",
            headers=self.headers,
            json={"date": day, "availability": "not_installed", "permissions": _none(), "records": []},
        )
        self.assertEqual(missing_app.get_json()["status"], "not_connected")
        self.assertEqual(missing_app.get_json()["stored"], 0)
        self.assertIsNone(missing_app.get_json()["last_synced_at"])

        denied = self.client.post(
            "/api/activity/health-connect/sync",
            headers=self.headers,
            json={"date": day, "availability": "available", "permissions": _denied(), "records": [{"type": "steps", "value": 10, "date": day, "external_id": "hc-denied"}]},
        )
        self.assertEqual(denied.get_json()["status"], "not_connected")
        self.assertEqual(denied.get_json()["stored"], 0)
        self.assertIsNone(denied.get_json()["last_synced_at"])
        untouched = self.client.get("/api/activity", headers=self.headers, query_string={"date": day})
        self.assertEqual(untouched.get_json()["wearable"], [])

        empty = self.client.post(
            "/api/activity/health-connect/sync",
            headers=self.headers,
            json={"date": day, "availability": "available", "permissions": _granted(), "records": []},
        )
        self.assertEqual(empty.status_code, 200, empty.get_data(as_text=True))
        self.assertEqual(empty.get_json()["status"], "synced")
        self.assertEqual(empty.get_json()["stored"], 0)
        self.assertIsNone(empty.get_json()["activity"]["steps"])
        self.assertIsNotNone(empty.get_json()["last_synced_at"])

        payload = {
            "date": day,
            "availability": "available",
            "permissions": _granted(),
            "records": [
                {"type": "steps", "value": 8421, "date": day, "started_at": "2026-12-02T18:30:00Z", "ended_at": "2026-12-03T18:30:00Z", "external_id": "hc-steps"},
                {"type": "heart_rate", "value": 72, "date": day, "started_at": "2026-12-03T08:00:00", "external_id": "hc-heart"},
                {"type": "sleep", "date": day, "started_at": "2026-12-03T00:00:00", "ended_at": "2026-12-03T08:00:00", "external_id": "hc-sleep"},
                {"type": "calories", "value": 310.5, "date": day, "started_at": "2026-12-03T00:00:00", "external_id": "hc-calories"},
                {"type": "heart_rate", "date": day, "external_id": "hc-heart-blank"},
                {"type": "sleep", "date": day, "external_id": "hc-sleep-blank"},
            ],
        }
        first = self.client.post("/api/activity/health-connect/sync", headers=self.headers, json=payload)
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        self.assertEqual(first.get_json()["stored"], 4)
        self.assertGreaterEqual(first.get_json()["skipped_missing"], 2)
        activity = first.get_json()["activity"]
        self.assertEqual(activity["steps"], 8421)
        self.assertEqual(activity["steps_source"], "health_connect")
        self.assertEqual(activity["sleep_minutes"], 480)
        self.assertEqual(activity["heart_rate"], [72])
        self.assertEqual(activity["calories_kcal"], 310.5)
        self.assertEqual(len(activity["wearable"]), 4)
        self.assertTrue(all(item["source"] == "health_connect" for item in activity["wearable"]))

        other_day = self.client.get("/api/activity", headers=self.headers, query_string={"date": "2026-12-02"})
        self.assertEqual(other_day.get_json()["wearable"], [])

        second = self.client.post("/api/activity/health-connect/sync", headers=self.headers, json=payload)
        self.assertEqual(second.get_json()["stored"], 0)
        self.assertEqual(second.get_json()["updated"], 4)
        self.assertEqual(len(second.get_json()["activity"]["wearable"]), 4)

        typed = self.client.put("/api/activity/steps", headers=self.headers, json={"date": day, "steps": 1000})
        self.assertEqual(typed.get_json()["steps"], 1000)
        self.assertEqual(typed.get_json()["steps_source"], "manual")
        self.assertEqual(typed.get_json()["steps_health_connect"], 8421)

        partial = self.client.post(
            "/api/activity/health-connect/sync",
            headers=self.headers,
            json={
                "date": day,
                "availability": "available",
                "permissions": {"steps": "granted", "heart_rate": "denied", "sleep": "not_requested", "calories": "not_requested"},
                "records": [
                    {"type": "steps", "value": 8421, "date": day, "external_id": "hc-steps"},
                    {"type": "heart_rate", "value": 90, "date": day, "started_at": "2026-12-03T09:00:00", "external_id": "hc-heart-extra"},
                ],
            },
        )
        self.assertEqual(partial.get_json()["stored"], 0)
        self.assertEqual(len(partial.get_json()["activity"]["wearable"]), 4)
        self.assertNotIn(90, partial.get_json()["activity"]["heart_rate"])

        revoked = self.client.post(
            "/api/activity/health-connect/sync",
            headers=self.headers,
            json={"date": day, "availability": "available", "permissions": _denied(), "records": []},
        )
        self.assertEqual(revoked.get_json()["status"], "not_connected")
        self.assertEqual(revoked.get_json()["stored"], 0)
        still = self.client.get("/api/activity", headers=self.headers, query_string={"date": day})
        self.assertEqual(len(still.get_json()["wearable"]), 4)
        self.assertIsNotNone(still.get_json()["last_synced_at"])

        profile = self.client.put(
            "/api/profile",
            headers=self.headers,
            json={"name": "Flow", "dietary_preference": "vegetarian", "water_target_ml": 1800, "allergies": ""},
        )
        self.assertEqual(profile.status_code, 200)
        ideas = self.client.get("/api/recommendations", headers=self.headers, query_string={"date": day})
        self.assertIn("8421", ideas.get_json()["activity_note"])
        self.assertIn("not a medical finding", ideas.get_json()["activity_note"])


def _granted():
    return {"steps": "granted", "heart_rate": "granted", "sleep": "granted", "calories": "granted"}


def _denied():
    return {"steps": "denied", "heart_rate": "denied", "sleep": "denied", "calories": "denied"}


def _none():
    return {"steps": "not_requested", "heart_rate": "not_requested", "sleep": "not_requested", "calories": "not_requested"}


if __name__ == "__main__":
    unittest.main()
