from typing import Dict, Any


# Thresholds in multiples of verification scale interval (e) per OIML R76 / LM Rules 2011
CLASS_THRESHOLDS = {
    "I": (50000, 200000),
    "II": (5000, 20000),
    "III": (500, 2000),
    "IIII": (50, 200),
}


def calculate_mpe_g(
    accuracy_class: str,
    load_kg: float,
    scale_interval_e_g: float,
    in_service: bool = False,
) -> float:
    """Calculate Maximum Permissible Error (MPE) in grams."""
    cls = accuracy_class.upper().strip()
    if cls not in CLASS_THRESHOLDS:
        raise ValueError(f"Unsupported accuracy class: {accuracy_class}. Must be I, II, III, or IIII.")
    if scale_interval_e_g <= 0:
        raise ValueError("Scale interval e must be positive.")

    load_g = load_kg * 1000.0
    n_intervals = load_g / scale_interval_e_g
    t1, t2 = CLASS_THRESHOLDS[cls]

    if n_intervals <= t1:
        mpe_e = 0.5
    elif n_intervals <= t2:
        mpe_e = 1.0
    else:
        mpe_e = 1.5

    mpe_g = mpe_e * scale_interval_e_g
    return mpe_g * 2.0 if in_service else mpe_g


def evaluate_test_point(
    accuracy_class: str,
    load_kg: float,
    observed_kg: float,
    scale_interval_e_g: float,
    in_service: bool = False,
) -> Dict[str, Any]:
    """Evaluate a single test load against MPE."""
    mpe_g = calculate_mpe_g(accuracy_class, load_kg, scale_interval_e_g, in_service)
    error_g = round((observed_kg - load_kg) * 1000.0, 4)
    passed = abs(error_g) <= mpe_g
    return {
        "test_load_kg": load_kg,
        "observed_reading_kg": observed_kg,
        "error_g": error_g,
        "mpe_limit_g": round(mpe_g, 4),
        "passed": passed,
    }
