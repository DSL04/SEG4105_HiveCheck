"""Tests for account hashing and the generated compliance reports."""
import csv
import io
import unittest

from pypdf import PdfReader

from src.core.auth import hash_password, verify_password
from src.core.reports import csv_report, pdf_report
from src.core.strength import estimate_frames, meets_contract


class CoreTests(unittest.TestCase):
    def test_password_hashing(self):
        # Identical passwords use different salts and still verify correctly.
        first = hash_password("example-password")
        second = hash_password("example-password")
        self.assertNotEqual(first, second)
        self.assertNotIn("example-password", first)
        self.assertTrue(verify_password("example-password", first))
        self.assertFalse(verify_password("incorrect", first))

    def test_estimator_limits_and_contract_boundary(self):
        # Estimates are bounded and the contract is inclusive at eight frames.
        self.assertEqual(estimate_frames(0, -40, 0), 0.0)
        self.assertEqual(estimate_frames(100, 34.5, 120), 20.0)
        self.assertFalse(meets_contract(7.9))
        self.assertTrue(meets_contract(8.0))

    def test_report_values(self):
        # Both formats must describe the same simulated observations.
        hive = {"hive_id": "H001", "beekeeper": "Beekeeper A",
                "first_at": "2027-05-01T00:00:00", "taken_at": "2027-05-01T00:15:00",
                "frames": 7.9, "avg_frames": 8.2, "reading_count": 2, "low_count": 1}
        rows = list(csv.DictReader(io.StringIO(csv_report([hive]))))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["Hive"], "H001")
        self.assertEqual(rows[0]["Below 8"], "1")
        self.assertEqual(rows[0]["Latest status"], "ALERT")
        self.assertEqual(rows[0]["Avg frames"], "8.2")
        pdf = PdfReader(io.BytesIO(pdf_report([hive])))
        text = "\n".join(page.extract_text() for page in pdf.pages)
        for expected in ("H001", "Beekeeper A", "7.9", "8.2", "ALERT"):
            self.assertIn(expected, text)
