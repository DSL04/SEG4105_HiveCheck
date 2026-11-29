"""Tests for the simulated sensor pipeline and SQLite persistence."""
import sqlite3
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from src.core.strength import estimate_frames
from src.data.pipeline import START, historical_readings, validate_reading
from src.data.repository import ReadingRepository


class PipelineTests(unittest.TestCase):
    def test_normalization_and_estimation(self):
        # Numeric strings are normalized before the estimate is stored.
        row = validate_reading(("H001", "2027-05-01T00:15", "28", "34.5", "45"))
        self.assertEqual(row[:5], ("H001", "2027-05-01T00:15:00", 28.0, 34.5, 45.0))
        self.assertEqual(row[5], estimate_frames(28, 34.5, 45))

    def test_invalid_readings(self):
        base = ["H001", "2027-05-01T00:00:00", 28, 34.5, 45]
        cases = [(0, ""), (0, None), (1, "invalid"), (1, "2027-05-01T00:07:00"),
                 (1, "2027-05-01T00:00:01"), (1, "2027-05-01T00:00:00+00:00"),
                 (2, -1), (2, 101), (3, 61), (3, -41), (4, 121), (4, -1),
                 (2, float("nan")), (3, float("inf")), (4, "invalid")]
        for index, value in cases:
            with self.subTest(index=index, value=value):
                row = base.copy()  # Change one field at a time.
                row[index] = value
                with self.assertRaises(ValueError):
                    validate_reading(row)

    def test_historical_intervals_and_reproducibility(self):
        # A single simulated day contains 96 readings per hive.
        rows = list(historical_readings(["H001", "H002"], days=1))
        self.assertEqual(len(rows), 192)
        self.assertEqual(rows, list(historical_readings(["H001", "H002"], days=1)))
        times = [datetime.fromisoformat(row[1]) for row in rows if row[0] == "H001"]
        self.assertEqual(times, [START + timedelta(minutes=15 * i) for i in range(96)])


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        # A small independent database makes each test repeatable.
        self.repo = ReadingRepository()
        self.addCleanup(self.repo.close)
        self.repo.seed_demo_data(hives=3, days=1)

    def test_summary_and_ownership(self):
        rows = self.repo.latest_per_hive()
        self.assertEqual(len(rows), 3)
        for row in rows:
            history = self.repo.history(row["hive_id"])
            self.assertEqual(row["reading_count"], 96)
            self.assertEqual(row["first_at"], history[0]["taken_at"])
            self.assertEqual(row["taken_at"], history[-1]["taken_at"])
            self.assertEqual(row["low_count"], sum(item["frames"] < 8 for item in history))
            self.assertAlmostEqual(row["avg_frames"], sum(item["frames"] for item in history) / 96)
        # A beekeeper can query only the hive assigned to their account.
        self.assertEqual([r["hive_id"] for r in self.repo.latest_per_hive(2)], ["H001"])
        self.assertEqual(len(self.repo.history("H001", 2)), 96)
        self.assertEqual(self.repo.history("H002", 2), [])
        self.assertIsNone(self.repo.find_user("missing"))
        self.assertIsNone(self.repo.get_user(999))

    def test_ingest_rolls_back_invalid_batch(self):
        good = ("H001", "2027-05-02T00:00:00", 28, 34.5, 45)
        bad = ("H002", "2027-05-02T00:00:00", -1, 34.5, 45)
        # The valid row must also be rolled back when the batch fails.
        with self.assertRaises(ValueError):
            self.repo.ingest([good, bad])
        self.assertEqual(len(self.repo.history("H001")), 96)
        self.repo.ingest([good])
        self.assertEqual(len(self.repo.history("H001")), 97)

    def test_duplicate_and_foreign_key_constraints(self):
        # The primary key rejects an existing hive/timestamp pair.
        duplicate = ("H001", "2027-05-01T00:00:00", 28, 34.5, 45)
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.ingest([duplicate])
        unknown = ("H999", "2027-05-02T00:00:00", 28, 34.5, 45)
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.ingest([unknown])
        self.assertEqual(len(self.repo.history("H001")), 96)
        self.assertEqual(self.repo.history("H999"), [])

    def test_advance_and_reseed(self):
        # Advance one interval without duplicating the initial dataset.
        timestamp = self.repo.advance_simulation()
        self.assertEqual(timestamp, "2027-05-02T00:00:00")
        self.repo.seed_demo_data(hives=3, days=1)
        for row in self.repo.latest_per_hive():
            self.assertEqual(row["taken_at"], timestamp)
            self.assertEqual(row["reading_count"], 97)

    def test_file_persistence(self):
        # Reopening the SQLite file must retain accounts and sensor history.
        with TemporaryDirectory() as folder:
            path = str(Path(folder) / "hives.db")
            first = ReadingRepository(path)
            try:
                first.seed_demo_data(hives=3, days=1)
                timestamp = first.advance_simulation()
                original_hash = first.get_user(1)["password_hash"]
            finally:
                first.close()
            second = ReadingRepository(path)
            try:
                second.seed_demo_data(hives=3, days=1)
                self.assertEqual(second.get_user(1)["password_hash"], original_hash)
                self.assertEqual(second.latest_per_hive()[0]["taken_at"], timestamp)
                self.assertEqual(len(second.history("H001")), 97)
            finally:
                second.close()

    def test_old_schema_is_rejected(self):
        # Lab 8's reading table has no stored strength column.
        with TemporaryDirectory() as folder:
            path = str(Path(folder) / "old.db")
            conn = sqlite3.connect(path)
            try:
                conn.execute("CREATE TABLE readings (hive_id TEXT)")
                conn.commit()
            finally:
                conn.close()
            with self.assertRaisesRegex(ValueError, "new HIVECHECK_DB path"):
                ReadingRepository(path)


class FullScaleSimulationTests(unittest.TestCase):
    def test_seven_days_for_all_hives(self):
        # Verify the default dataset at the full proposed scale.
        repo = ReadingRepository()
        self.addCleanup(repo.close)
        repo.seed_demo_data()
        rows = repo.latest_per_hive()
        self.assertEqual(len(rows), 200)
        self.assertEqual(sum(row["reading_count"] for row in rows), 134400)
        self.assertEqual([len(repo.latest_per_hive(owner)) for owner in (2, 3, 4)], [67, 67, 66])
        expected = [(START + timedelta(minutes=15 * i)).isoformat(timespec="seconds")
                    for i in range(672)]
        # Every hive must report at all 672 expected timestamps.
        for row in rows:
            history = repo.history(row["hive_id"])
            self.assertEqual([reading["taken_at"] for reading in history], expected)
        repo.seed_demo_data()
        self.assertEqual(sum(row["reading_count"] for row in repo.latest_per_hive()), 134400)
