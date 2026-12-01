"""Smoke checks for the main user flows."""
import csv
import io
import re
import unittest
from datetime import datetime, timedelta
from html import unescape
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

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
        self.assertIn("Showing 1–1 of 1 matching hives".encode(), self.client.get("/?q=H001").data)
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
        self.assertIn(f"Showing 1–{min(alerts, 25)} of {alerts} matching hives".encode(), page)
        self.assertIn(b"No matching hives", self.client.get("/?q=missing-hive").data)
        self.assertIn("Showing 1–25 of 67 matching hives".encode(), self.client.get("/?q=Beekeeper+A").data)
        # The detail page contains the history graph and recent sensor values.
        detail = self.client.get("/hives/H001")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b"Strength history", detail.data)
        self.assertIn(b"Latest 12 sensor readings", detail.data)
        self.assertIn(b"<polyline", detail.data)
        self.assertEqual(self.client.get("/hives/H999").status_code, 404)
        self.assertEqual(self.client.get("/reports/json").status_code, 404)

    @staticmethod
    def dashboard_ids(response):
        return re.findall(r'href="/hives/(H\d+)"', response.get_data(as_text=True))

    def test_dashboard_pagination(self):
        self.login("grower")
        first = self.client.get("/")
        second = self.client.get("/?page=2")
        self.assertEqual(self.dashboard_ids(first), [f"H{i:03d}" for i in range(1, 26)])
        self.assertEqual(self.dashboard_ids(second), [f"H{i:03d}" for i in range(26, 51)])
        self.assertIn("Showing 26–50 of 200 matching hives", second.get_data(as_text=True))
        self.assertIn(b'aria-current="page"', second.data)
        self.assertEqual(len(self.dashboard_ids(self.client.get("/?per_page=50"))), 50)
        self.assertEqual(len(self.dashboard_ids(self.client.get("/?per_page=100"))), 100)
        self.assertEqual(self.dashboard_ids(self.client.get("/?page=999")),
                         [f"H{i:03d}" for i in range(176, 201)])
        for params in ("page=oops", "page=0", "page=-2", "per_page=oops",
                       "per_page=0", "per_page=500"):
            with self.subTest(params=params):
                self.assertEqual(self.dashboard_ids(self.client.get(f"/?{params}")),
                                 self.dashboard_ids(first))
        # Dashboard pagination does not limit the API or either report format.
        self.assertEqual(len(self.client.get("/api/hives?page=2&per_page=25").json), 200)
        rows = list(csv.DictReader(io.StringIO(
            self.client.get("/reports/csv?page=2").get_data(as_text=True))))
        self.assertEqual(len(rows), 200)
        with self.client.get("/reports/pdf?page=2") as response:
            text = "\n".join(page.extract_text() for page in
                             PdfReader(io.BytesIO(response.data)).pages)
        self.assertIn("H001", text)
        self.assertIn("H200", text)

    def test_pagination_with_filters_and_ownership(self):
        self.login("grower")
        hives = self.client.get("/api/hives").json
        expected = [h["hive_id"] for h in hives
                    if h["beekeeper"] == "Beekeeper A" and h["status"] == "OK"]
        response = self.client.get("/?q=Beekeeper+A&status=OK&per_page=25&page=1")
        self.assertEqual(self.dashboard_ids(response), expected[:25])
        links = re.findall(r'href="([^"]+)"', response.get_data(as_text=True))
        navigation = [parse_qs(urlsplit(unescape(link)).query)
                      for link in links if "page=" in link]
        self.assertGreater(len(expected), 25)
        self.assertTrue(navigation)
        for params in navigation:
            self.assertEqual(params["q"], ["beekeeper a"])
            self.assertEqual(params["status"], ["OK"])
            self.assertEqual(params["per_page"], ["25"])
        second = self.client.get("/?q=Beekeeper+A&status=OK&per_page=25&page=2")
        self.assertEqual(self.dashboard_ids(second), expected[25:50])
        # Filter submissions omit the current page and therefore start at one.
        self.assertNotIn(b'name="page"', response.data)
        self.assertIn(b'Total hives<strong>200</strong>', response.data)
        empty = self.client.get("/?q=missing-hive&page=99")
        self.assertIn("Showing 0–0 of 0 matching hives", empty.get_data(as_text=True))
        self.assertNotIn(b'aria-label="Hive table pages"', empty.data)
        for username in ("beekeeper_a", "beekeeper_b", "beekeeper_c"):
            self.client = self.app.test_client()
            self.login(username)
            authorized = [h["hive_id"] for h in self.client.get("/api/hives").json]
            last = self.client.get("/?page=3")
            self.assertEqual(self.dashboard_ids(last), authorized[50:])
            self.assertIn(f"Showing 51–{len(authorized)} of {len(authorized)} matching hives",
                          last.get_data(as_text=True))

    def test_dashboard_sorting(self):
        self.login("grower")
        fixtures = [{"hive_id": f"H{i:03d}", "beekeeper": "Beekeeper A",
                     "frames": float(i % 11), "taken_at": f"2027-05-{1 + i % 7:02d}T00:00:00",
                     "meets_contract": i % 11 >= 8, "status": "OK" if i % 11 >= 8 else "ALERT"}
                    for i in range(1, 61)]
        with patch("src.ui.routes.hive_summaries", return_value=fixtures):
            for sort, field, reverse in (("hive_asc", "hive_id", False),
                                         ("hive_desc", "hive_id", True),
                                         ("frames_asc", "frames", False),
                                         ("frames_desc", "frames", True),
                                         ("newest", "taken_at", True),
                                         ("oldest", "taken_at", False)):
                with self.subTest(sort=sort):
                    expected = sorted(fixtures, key=lambda h: h[field], reverse=reverse)
                    response = self.client.get(f"/?sort={sort}&page=2")
                    self.assertEqual(self.dashboard_ids(response),
                                     [h["hive_id"] for h in expected[25:50]])
                    links = re.findall(r'href="([^"]+)"', response.get_data(as_text=True))
                    navigation = [parse_qs(urlsplit(unescape(link)).query)
                                  for link in links if "page=" in link]
                    self.assertTrue(all(params["sort"] == [sort] for params in navigation))
            filtered = [h for h in fixtures if h["status"] == "OK"]
            expected = sorted(filtered, key=lambda h: h["frames"])
            page = self.client.get("/?sort=frames_asc&status=OK&q=Beekeeper+A")
            self.assertEqual(self.dashboard_ids(page), [h["hive_id"] for h in expected[:25]])
            self.assertEqual(self.dashboard_ids(self.client.get("/?sort=invalid")),
                             [h["hive_id"] for h in fixtures[:25]])
        self.client = self.app.test_client()
        self.login("beekeeper_a")
        hives = self.client.get("/api/hives").json
        expected = sorted(hives, key=lambda h: h["frames"])
        self.assertEqual(self.dashboard_ids(self.client.get("/?sort=frames_asc")),
                         [h["hive_id"] for h in expected[:25]])

    def test_hive_history_ranges_and_csv(self):
        self.assertEqual(self.client.get("/hives/H001/history.csv").status_code, 302)
        self.login("grower")
        full = self.app.config["REPO"].history("H001")
        latest_time = datetime.fromisoformat(full[-1]["taken_at"])
        for window, hours in (("all", None), ("24h", 24), ("3d", 72), ("invalid", None)):
            with self.subTest(window=window):
                expected = [row for row in full if hours is None or
                            datetime.fromisoformat(row["taken_at"]) >=
                            latest_time - timedelta(hours=hours)]
                detail = self.client.get(f"/hives/H001?range={window}")
                text = detail.get_data(as_text=True)
                self.assertIn(f"{len(expected)} readings in this range", text)
                points = re.search(r'<polyline points="([^"]+)"', text).group(1).split()
                self.assertEqual(len(points), len(expected))
                self.assertTrue(points[0].startswith("40.0,"))
                self.assertTrue(points[-1].startswith("720.0,"))
                normalized = window if window != "invalid" else "all"
                self.assertIn(f'/history.csv?range={normalized}', text)
                with self.client.get(f"/hives/H001/history.csv?range={window}") as response:
                    self.assertEqual(response.mimetype, "text/csv")
                    self.assertIn(f"hivecheck-H001-history-{normalized}.csv",
                                  response.headers["Content-Disposition"])
                    rows = list(csv.DictReader(io.StringIO(response.get_data(as_text=True))))
                self.assertEqual(len(rows), len(expected))
                for row, reading in zip(rows, expected):
                    self.assertEqual(row["Hive"], "H001")
                    self.assertEqual(row["Beekeeper"], "Beekeeper A")
                    self.assertEqual(row["Time"], reading["taken_at"])
                    self.assertEqual(float(row["Weight (kg)"]), reading["weight_kg"])
                    self.assertEqual(float(row["Temperature (C)"]), reading["temp_c"])
                    self.assertEqual(float(row["Sound (dB)"]), reading["sound_db"])
                    self.assertEqual(float(row["Estimated frames"]), reading["frames"])
                    self.assertEqual(row["Status"], "OK" if reading["frames"] >= 8 else "ALERT")
        # Short histories still render when the selected window exceeds the data.
        with patch.object(self.app.config["REPO"], "history", return_value=[full[-1]]):
            text = self.client.get("/hives/H001?range=24h").get_data(as_text=True)
            self.assertIn("1 readings in this range", text)
            self.assertIn('<polyline points="40.0,', text)
        for username, own, other in (("beekeeper_a", "H001", "H002"),
                                      ("beekeeper_b", "H002", "H003"),
                                      ("beekeeper_c", "H003", "H001")):
            self.client = self.app.test_client()
            self.login(username)
            for suffix in ("?range=24h", "/history.csv?range=3d"):
                self.assertEqual(self.client.get(f"/hives/{own}{suffix}").status_code, 200)
                self.assertEqual(self.client.get(f"/hives/{other}{suffix}").status_code, 404)
                self.assertEqual(self.client.get(f"/hives/H999{suffix}").status_code, 404)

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
