import unittest

from app import create_app


class HealthTest(unittest.TestCase):
    def setUp(self):
        self.client = create_app().test_client()

    def test_service_root(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["service"], "healthlens")

    def test_health_reports_database_without_secrets(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["service"], "healthlens")
        self.assertIn(body["database"]["state"], {"not_configured", "connected", "unavailable"})
        self.assertNotIn("password", response.get_data(as_text=True).lower())

    def test_unknown_route_is_json(self):
        response = self.client.get("/api/does-not-exist")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["status"], "error")


if __name__ == "__main__":
    unittest.main()
