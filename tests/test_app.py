"""Smoke checks for the main user flows."""
import csv
import io
import unittest
from datetime import datetime, timedelta

from pypdf import PdfReader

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
        # Close the streamed file response to release the CSS file handle.
        with self.client.get("/assets/style.css") as response:
            self.assertEqual(response.status_code, 200)
            self.assertIn(b".metric", response.data)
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
                # Read every PDF page to check ownership, not just the file signature.
                with self.client.get("/reports/pdf") as pdf_file:
                    self.assertEqual(pdf_file.mimetype, "application/pdf")
                    text = "\n".join(page.extract_text() for page in
                                     PdfReader(io.BytesIO(pdf_file.data)).pages)
                self.assertIn(own, text)
                self.assertNotIn(other, text)
                self.assertIn(keeper, text)
                for name in ("Beekeeper A", "Beekeeper B", "Beekeeper C"):
                    if name != keeper:
                        self.assertNotIn(name, text)
                self.assertEqual(self.client.post("/simulate", data={"csrf_token": self.token()}).status_code, 403)

    def test_grower_simulation_and_exports(self):
        self.login("grower")
        before = self.client.get("/api/hives").get_json()
        self.assertIn(b"Showing 1 of 200 hives", self.client.get("/?q=H001").data)
        self.assertEqual(self.client.post("/simulate", data={"csrf_token": self.token()}).status_code, 302)
        after = self.client.get("/api/hives").get_json()
        # Verify the clock and reading count advance for every hive.
        self.assertEqual(len(after), len(before))
        for old, new in zip(before, after):
            self.assertEqual(old["hive_id"], new["hive_id"])
            self.assertEqual(new["reading_count"], old["reading_count"] + 1)
            self.assertEqual(datetime.fromisoformat(new["taken_at"])
                             - datetime.fromisoformat(old["taken_at"]), timedelta(minutes=15))
        self.assertEqual(self.client.get("/reports/csv").status_code, 200)
        self.assertTrue(self.client.get("/reports/pdf").data.startswith(b"%PDF"))

    def test_dashboard_filters_and_history(self):
        self.login("grower")
        hives = self.client.get("/api/hives").get_json()
        # Derive the expected alert count from the current simulated dataset.
        alerts = sum(hive["frames"] < 8 for hive in hives)
        page = self.client.get("/?status=ALERT").data
        self.assertIn(f"Showing {alerts} of 200 hives".encode(), page)
        self.assertIn(b"No matching hives", self.client.get("/?q=missing-hive").data)
        self.assertIn(b"Showing 67 of 200 hives", self.client.get("/?q=Beekeeper+A").data)
        # The detail page contains the history graph and recent sensor values.
        detail = self.client.get("/hives/H001")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b"Strength history", detail.data)
        self.assertIn(b"Latest 12 sensor readings", detail.data)
        self.assertIn(b"<polyline", detail.data)
        self.assertEqual(self.client.get("/hives/H999").status_code, 404)
        self.assertEqual(self.client.get("/reports/json").status_code, 404)

    def test_brand_assets(self):
        for filename in ("logo-full.png", "logo-small.png"):
            with self.client.get(f"/assets/{filename}") as response:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "image/png")
                self.assertTrue(response.data.startswith(b"\x89PNG"))
        for page in (self.client.get("/login"), self.login("grower"),
                     self.client.get("/hives/H001")):
            self.assertIn(b'/assets/logo-full.png', page.data)
            self.assertIn(b'alt="HiveCheck"', page.data)

    def test_csrf_rejection_does_not_change_data(self):
        self.login("grower")
        before = self.client.get("/api/hives").get_json()
        # A forged or missing token must not advance the clock or sign out.
        self.assertEqual(self.client.post("/simulate", data={"csrf_token": "wrong"}).status_code, 400)
        self.assertEqual(self.client.post("/logout").status_code, 400)
        self.assertEqual(self.client.get("/api/hives").get_json(), before)

    def test_unknown_account_and_session(self):
        # Unknown accounts get the same error as a wrong password.
        page = self.login("unknown")
        self.assertIn(b"Invalid username or password", page.data)
        self.assertEqual(self.client.get("/api/hives").status_code, 401)
        with self.client.session_transaction() as session:
            session["user_id"] = 9999
        self.assertEqual(self.client.get("/api/hives").status_code, 401)


if __name__ == "__main__":
    unittest.main()
