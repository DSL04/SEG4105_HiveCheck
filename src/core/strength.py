"""Estimate colony strength from simulated sensor readings."""

CONTRACT_MIN_FRAMES = 8.0  # Minimum strength required by the contract.
EMPTY_HIVE_KG = 18.0      # Estimated mass of boxes, frames and comb.
KG_PER_FRAME = 0.9        # Approximate mass per covered frame.
BROOD_TEMP_C = 34.5       # Reference brood temperature.


def estimate_frames(weight_kg: float, temp_c: float, sound_db: float) -> float:
    """Return a heuristic estimate of frames, not a trained ML prediction."""
    # Estimate covered frames from the mass above an empty hive.
    weight_part = max(weight_kg - EMPTY_HIVE_KG, 0) / KG_PER_FRAME
    # Reduce the estimate when temperature differs from the brood reference.
    temp_factor = max(0.0, 1 - abs(temp_c - BROOD_TEMP_C) / 10)
    # Normalize sound intensity to a factor between zero and one.
    sound_factor = min(max((sound_db - 30) / 30, 0.0), 1.0)
    # Combine the three sensor signals using fixed heuristic weights.
    frames = weight_part * (0.6 + 0.25 * temp_factor + 0.15 * sound_factor)
    return round(min(max(frames, 0.0), 20.0), 1)  # Limit estimates to 0-20 frames.


def meets_contract(frames: float) -> bool:
    return frames >= CONTRACT_MIN_FRAMES  # Exactly eight frames passes.


def status(frames: float) -> str:
    return "OK" if meets_contract(frames) else "ALERT"  # Flag every low reading.
