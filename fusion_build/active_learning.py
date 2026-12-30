"""Recommend where a high-fidelity run would shrink composite delta most."""

from __future__ import annotations

from typing import Any, Dict, List

from fusion_build.calibration import default_evidence_source
from fusion_build.pixel import COMPOSITE_CHILDREN
from fusion_build.sensitivity import PIXEL_FACTOR_HALF_WIDTH


def recommend_high_fidelity_run(
    *,
    family: str,
    sensitivity: Dict[str, Any],
    discrepancy: Dict[str, Any],
) -> Dict[str, Any]:
    """Score pixels by current delta width times composite sensitivity.

    The recommendation names the source a later calibration would use. It
    does not launch a solver and does not invent a residual.
    """
    scores: List[Dict[str, Any]] = []
    pixel_ranks = (sensitivity.get("pixel_ranks") or {}).get("q_eng") or {}
    morris = ((sensitivity.get("morris") or {}).get("mu_star") or {}).get("q_eng") or {}
    sobol = ((sensitivity.get("sobol") or {}).get("first_order") or {}).get("q_eng") or {}

    for pixel in COMPOSITE_CHILDREN:
        width = PIXEL_FACTOR_HALF_WIDTH[pixel]
        effect = float(sobol.get(pixel) or 0.0) + float(morris.get(pixel) or 0.0)
        # Unmodeled pixels have no Tier-0 Q_eng coupling; still recommend them
        # when their owned outputs are UNKNOWN, because that is where evidence
        # is thinnest.
        unmodeled_bonus = 0.0
        if pixel in {"magnets_driver", "exhaust_divertor", "blanket_tritium"}:
            unmodeled_bonus = width
        score = width * (effect + 0.05) + unmodeled_bonus
        source = default_evidence_source(family, pixel, "q_sci" if pixel == "core_plasma" else "q_eng")
        scores.append(
            {
                "pixel": pixel,
                "score": score,
                "delta_half_width": width,
                "q_eng_rank": pixel_ranks.get(pixel),
                "evidence_source": source,
                "reason": (
                    f"A high-fidelity or experimental comparison on {pixel} "
                    f"would shrink that pixel's delta (half-width {width})."
                ),
            }
        )
    scores.sort(key=lambda row: row["score"], reverse=True)
    top = scores[0] if scores else None
    return {
        "status": "TODO",
        "recommended_pixel": None if top is None else top["pixel"],
        "recommended_source": None if top is None else top["evidence_source"],
        "ranking": scores,
        "notes": (
            "Active-learning helper only. It recommends the next comparison; "
            "it does not run TORAX, PROCESS, or ingest shots."
        ),
        "calibration_status": discrepancy.get("calibration_status", "UNVALIDATED"),
    }
