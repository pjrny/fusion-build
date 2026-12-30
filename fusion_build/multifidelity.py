"""Multi-fidelity correction hook: additive, multiplicative, or co-kriging.

Without paired high-fidelity runs the hook stays unfitted. Tests may pass
clearly labelled synthetic pairs. Real pairs remain TODO.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Sequence

CORRECTION_MODES = ("additive", "multiplicative", "co_kriging")


def additive_correction(low: float, high: float) -> float:
    return high - low


def multiplicative_correction(low: float, high: float) -> float:
    if low == 0:
        raise ValueError("Multiplicative correction is undefined at low-fidelity 0")
    return high / low


def apply_multifidelity_correction(
    *,
    low_fidelity: float,
    high_fidelity: Optional[float] = None,
    mode: str = "additive",
    paired_low: Optional[Sequence[float]] = None,
    paired_high: Optional[Sequence[float]] = None,
    synthetic: bool = False,
) -> Dict[str, Any]:
    if mode not in CORRECTION_MODES:
        raise ValueError(f"Unknown multi-fidelity mode {mode!r}")

    if high_fidelity is None and not paired_low:
        return {
            "mode": mode,
            "fitted": False,
            "status": "TODO",
            "corrected": None,
            "rho": None,
            "delta": None,
            "notes": (
                "No high-fidelity pair ingested. Hook is ready; correction stays null. "
                "Do not invent a high-fidelity value."
            ),
        }

    label = "SYNTHETIC_TEST_ONLY" if synthetic else "TODO"
    if mode == "additive":
        if high_fidelity is None:
            raise ValueError("Additive correction needs a high-fidelity value")
        delta = additive_correction(low_fidelity, high_fidelity)
        return {
            "mode": mode,
            "fitted": True,
            "status": label,
            "corrected": low_fidelity + delta,
            "rho": 1.0,
            "delta": delta,
            "notes": "Additive Kennedy-O'Hagan correction y_hi ≈ y_lo + delta.",
        }
    if mode == "multiplicative":
        if high_fidelity is None:
            raise ValueError("Multiplicative correction needs a high-fidelity value")
        rho = multiplicative_correction(low_fidelity, high_fidelity)
        return {
            "mode": mode,
            "fitted": True,
            "status": label,
            "corrected": rho * low_fidelity,
            "rho": rho,
            "delta": 0.0,
            "notes": "Multiplicative correction y_hi ≈ rho * y_lo.",
        }

    # co-kriging hook: estimate rho from paired means when pairs exist.
    if not paired_low or not paired_high or len(paired_low) != len(paired_high):
        return {
            "mode": "co_kriging",
            "fitted": False,
            "status": "TODO",
            "corrected": None,
            "rho": None,
            "delta": None,
            "notes": "Co-kriging hook needs paired low/high runs. None ingested.",
        }
    mean_low = sum(paired_low) / len(paired_low)
    mean_high = sum(paired_high) / len(paired_high)
    rho = 1.0 if mean_low == 0 else mean_high / mean_low
    residuals = [h - rho * l for l, h in zip(paired_low, paired_high)]
    delta = sum(residuals) / len(residuals)
    corrected = rho * low_fidelity + delta
    return {
        "mode": "co_kriging",
        "fitted": True,
        "status": label,
        "corrected": corrected,
        "rho": rho,
        "delta": delta,
        "n_pairs": len(paired_low),
        "notes": (
            "Simple co-kriging / Kennedy-O'Hagan hook: y_hi ≈ rho * y_lo + delta. "
            "Not a full Gaussian-process fit."
        ),
    }
