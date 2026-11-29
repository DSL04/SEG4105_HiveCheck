"""Smoke checks for the main user flows."""
import csv
import io
import unittest

from app import create_app
from src.data.repository import DEMO_PASSWORD


class AppSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Share one isolated, fully populated demo database for these checks.
        cls.app = create_app({"TESTING": True, "DATABASE": ":memory:"})

    @classmethod
    def tearDownClass(cls):
        cls.app.config["REPO"].close()

    def setUp(self):
        self.client = self.app.test_client()  # Start with a fresh session.

    def token(self):
        with self.client.session_transaction() as session:
            return session["csrf_token"]

    def login(self, username, password=DEMO_PASSWORD):
        self.client.get("/login")  # Initialize the form token.
        return self.client.post("/login", data={
            "username": username, "password": password, "csrf_token": self.token(),
        }, follow_redirects=True)

    def test_public_and_protected_routes(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/assets/style.css").status_code, 200)
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertEqual(self.client.get("/api/hives").status_code, 401)
        self.assertEqual(self.client.get("/reports/csv").status_code, 302)
        self.assertEqual(self.client.get("/hives/H001").status_code, 302)

    def test_login_and_logout(self):
        # Reject incorrect credentials and missing form tokens.
        self.assertIn(b"Invalid username or password", self.login("grower", "wrong").data)
        self.assertEqual(self.client.post("/login").status_code, 400)
        self.assertEqual(self.login("grower").status_code, 200)
        self.assertEqual(len(self.client.get("/api/hives").get_json()), 200)
        self.assertEqual(self.client.post("/logout", data={"csrf_token": self.token()}).status_code, 302)
        self.assertEqual(self.client.get("/api/hives").status_code, 401)

    def test_beekeeper_scope(self):
        # Test each account with both its own hive and another owner's hive.
        cases = (("beekeeper_a", "Beekeeper A", "H001", "H002", 67),
                 ("beekeeper_b", "Beekeeper B", "H002", "H003", 67),
                 ("beekeeper_c", "Beekeeper C", "H003", "H001", 66))
        for username, keeper, own, other, count in cases:
            with self.subTest(username=username):
                self.client = self.app.test_client()
                page = self.login(username)
                self.assertNotIn(b"Simulate next 15 minutes", page.data)
                hives = self.client.get("/api/hives").get_json()
                self.assertEqual(len(hives), count)
                self.assertTrue(all(h["beekeeper"] == keeper for h in hives))
                self.assertEqual(self.client.get(f"/hives/{own}").status_code, 200)
                self.assertEqual(self.client.get(f"/hives/{other}").status_code, 404)
                csv_file = self.client.get("/reports/csv")
                rows = list(csv.DictReader(io.StringIO(csv_file.get_data(as_text=True))))
                self.assertEqual(len(rows), count)
                self.assertTrue(all(row["Beekeeper"] == keeper for row in rows))
                pdf_file = self.client.get("/reports/pdf")
                self.assertEqual(pdf_file.mimetype, "application/pdf")
                self.assertTrue(pdf_file.data.startswith(b"%PDF"))
                self.assertEqual(self.client.post("/simulate", data={"csrf_token": self.token()}).status_code, 403)

    def test_grower_simulation_and_exports(self):
        self.login("grower")
        before = self.client.get("/api/hives").get_json()
        self.assertIn(b"Showing 1 of 200 hives", self.client.get("/?q=H001").data)
        self.assertEqual(self.client.post("/simulate", data={"csrf_token": self.token()}).status_code, 302)
        after = self.client.get("/api/hives").get_json()
        self.assertEqual(after[0]["reading_count"], before[0]["reading_count"] + 1)
        self.assertGreater(after[0]["taken_at"], before[0]["taken_at"])
        self.assertEqual(self.client.get("/reports/csv").status_code, 200)
        self.assertTrue(self.client.get("/reports/pdf").data.startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
