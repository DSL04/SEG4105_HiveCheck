"""Generate, validate and transform simulated hive readings."""
import math
import random
from datetime import datetime, timedelta

from src.core.strength import estimate_frames

INTERVAL = timedelta(minutes=15)  # Sensor reporting frequency.
START = datetime(2027, 5, 1)  # Start of the simulated pollination period.


def simulate_reading(hive_id, taken_at, rng):
    # Give each hive a stable baseline with a small variation per reading.
    baseline = random.Random(int(hive_id[1:]) + 4105).uniform(23, 32)  # nosec B311
    return (
        hive_id,
        taken_at.isoformat(timespec="seconds"),
        round(baseline + rng.uniform(-0.7, 0.7), 2),
        round(rng.uniform(31, 36), 1),
        round(rng.uniform(35, 55), 1),
    )


def validate_reading(reading):
    """Normalize one input row and calculate its stored strength estimate."""
    hive_id, timestamp, weight, temperature, sound = reading
    if not isinstance(hive_id, str) or not hive_id:
        raise ValueError("A hive ID is required.")
    taken_at = datetime.fromisoformat(timestamp)  # Reject invalid timestamps.
    if (taken_at.tzinfo is not None or taken_at.minute % 15
            or taken_at.second or taken_at.microsecond):
        raise ValueError("Readings must use the simulated 15-minute clock.")
    values = tuple(float(value) for value in (weight, temperature, sound))
    weight, temperature, sound = values  # Convert raw values to numbers.
    limits = ((0, 100), (-40, 60), (0, 120))
    if not all(math.isfinite(v) and low <= v <= high
               for v, (low, high) in zip(values, limits)):
        raise ValueError("Sensor value outside the accepted range.")
    frames = estimate_frames(weight, temperature, sound)  # Transform the data.
    return (hive_id, taken_at.isoformat(timespec="seconds"), *values, frames)


def historical_readings(hive_ids, days=7, seed=4105):
    # Reproducible simulation data does not require a cryptographic generator.
    rng = random.Random(seed)  # nosec B311
    for step in range(days * 96):  # There are 96 intervals per day.
        taken_at = START + step * INTERVAL
        for hive_id in hive_ids:
            yield simulate_reading(hive_id, taken_at, rng)
