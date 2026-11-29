"""SQLite storage for accounts, hives and validated sensor readings."""
import random
import sqlite3
from datetime import datetime
from threading import RLock

from src.core.auth import hash_password
from src.core.strength import CONTRACT_MIN_FRAMES
from src.data.pipeline import (
    INTERVAL,
    historical_readings,
    simulate_reading,
    validate_reading,
)

# Account ownership is stored separately from the time-series readings.
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('grower', 'beekeeper')),
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hives (
    id TEXT PRIMARY KEY NOT NULL,
    owner_id INTEGER NOT NULL REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS readings (
    hive_id TEXT NOT NULL REFERENCES hives(id),
    taken_at TEXT NOT NULL,
    weight_kg REAL NOT NULL CHECK (weight_kg BETWEEN 0 AND 100),
    temp_c REAL NOT NULL CHECK (temp_c BETWEEN -40 AND 60),
    sound_db REAL NOT NULL CHECK (sound_db BETWEEN 0 AND 120),
    frames REAL NOT NULL CHECK (frames BETWEEN 0 AND 20),
    PRIMARY KEY (hive_id, taken_at)
);
"""

DEMO_USERS = (
    (1, "grower", "Rideau Valley Orchards", "grower"),
    (2, "beekeeper_a", "Beekeeper A", "beekeeper"),
    (3, "beekeeper_b", "Beekeeper B", "beekeeper"),
    (4, "beekeeper_c", "Beekeeper C", "beekeeper"),
)
# These accounts are for local demonstrations only, not production access.
DEMO_PASSWORD = "HiveCheck2027!"  # nosec B105


class ReadingRepository:
    def __init__(self, path=":memory:"):
        self.lock = RLock()  # Serialize access to the shared SQLite connection.
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row  # Return rows with named fields.
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        fields = {row["name"] for row in self.conn.execute("PRAGMA table_info(readings)")}
        if "frames" not in fields:
            self.conn.close()
            raise ValueError("Use a new HIVECHECK_DB path for the Phase 2 schema.")

    def close(self):
        with self.lock:
            self.conn.close()  # Release the database file.

    def _store(self, readings):
        # Validate each row before loading the batch in the active transaction.
        self.conn.executemany(
            "INSERT INTO readings VALUES (?, ?, ?, ?, ?, ?)",
            (validate_reading(reading) for reading in readings),
        )

    def ingest(self, readings):
        with self.lock, self.conn:
            self._store(readings)  # Roll back the whole batch on invalid input.

    def seed_demo_data(self, hives=200, days=7):
        with self.lock, self.conn:
            if self.conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                return  # Preserve existing accounts and readings on restart.
            self.conn.executemany(
                "INSERT INTO users VALUES (?, ?, ?, ?, ?)",
                ((*user, hash_password(DEMO_PASSWORD)) for user in DEMO_USERS),
            )
            hive_ids = [f"H{number:03d}" for number in range(1, hives + 1)]
            self.conn.executemany(
                "INSERT INTO hives VALUES (?, ?)",
                ((hive_id, 2 + index % 3) for index, hive_id in enumerate(hive_ids)),
            )  # Distribute the hives across the three beekeepers.
            self._store(historical_readings(hive_ids, days))

    def find_user(self, username):
        with self.lock:
            return self.conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

    def get_user(self, user_id):
        with self.lock:
            return self.conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    def latest_per_hive(self, owner_id=None):
        # A grower passes None; a beekeeper passes their own account ID.
        with self.lock:
            return self.conn.execute(
                """WITH summary AS (
                       SELECT r.hive_id, MIN(r.taken_at) AS first_at,
                              MAX(r.taken_at) AS last_at, COUNT(*) AS reading_count,
                              SUM(r.frames < ?) AS low_count, AVG(r.frames) AS avg_frames
                       FROM readings r JOIN hives h ON h.id = r.hive_id
                       WHERE (? IS NULL OR h.owner_id = ?)
                       GROUP BY r.hive_id
                   )
                   SELECT r.*, u.name AS beekeeper, s.first_at, s.reading_count,
                          s.low_count, s.avg_frames
                   FROM summary s JOIN readings r
                     ON r.hive_id = s.hive_id AND r.taken_at = s.last_at
                   JOIN hives h ON h.id = r.hive_id
                   JOIN users u ON u.id = h.owner_id
                   ORDER BY r.hive_id""",
                (CONTRACT_MIN_FRAMES, owner_id, owner_id),
            ).fetchall()

    def history(self, hive_id, owner_id=None):
        # Apply the ownership condition even when a hive ID is entered directly.
        with self.lock:
            return self.conn.execute(
                """SELECT r.*, u.name AS beekeeper FROM readings r
                   JOIN hives h ON h.id = r.hive_id
                   JOIN users u ON u.id = h.owner_id
                   WHERE r.hive_id = ? AND (? IS NULL OR h.owner_id = ?)
                   ORDER BY r.taken_at""",
                (hive_id, owner_id, owner_id),
            ).fetchall()

    def advance_simulation(self):
        # Generate one more reading per hive on the simulated clock.
        with self.lock, self.conn:
            hive_ids = [row[0] for row in self.conn.execute("SELECT id FROM hives ORDER BY id")]
            last = self.conn.execute("SELECT MAX(taken_at) FROM readings").fetchone()[0]
            next_time = datetime.fromisoformat(last) + INTERVAL
            # Seed the simulator with the new timestamp for reproducible readings.
            rng = random.Random(next_time.isoformat())  # nosec B311
            self._store(simulate_reading(hive_id, next_time, rng) for hive_id in hive_ids)
            return next_time.isoformat(timespec="seconds")
