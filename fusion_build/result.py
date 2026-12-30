"""Build a shared run-result document used by every export platform."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fusion_build import __version__
from fusion_build.active_learning import recommend_high_fidelity_run
from fusion_build.discrepancy import apply_ranks, attach_discrepancy_block
from fusion_build.families import run_family
from fusion_build.kernel import canonical_digest
from fusion_build.multifidelity import apply_multifidelity_correction
from fusion_build.rational import to_fraction
from fusion_build.schema import validate_run_result
from fusion_build.sensitivity import analyze_sensitivity, quantity_sensitivity_ranks
from fusion_build.uncertainty import propagate_composite_uncertainty

REPO_ROOT = Path(__file__).resolve().parent.parent


def git_commit() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        return out.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "UNKNOWN"


def input_hash(payload: Dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _gain(outputs: Dict[str, Any], key: str) -> Dict[str, Any]:
    item = outputs.get(key) or {"value": None, "unit": "1"}
    return {"value": item.get("value"), "unit": item.get("unit", "1")}


def _normalize_outputs(family_out: Dict[str, Any]) -> Dict[str, Any]:
    outputs = family_out.get("outputs") or {}
    if family_out["status"] == "DISABLED_UNTIL_VALIDATED":
        normalized = {
            "q_sci": {"value": None, "unit": "1"},
            "q_eng": {"value": None, "unit": "1"},
            "q_wall": {"value": None, "unit": "1"},
            "p_fus_mw": {"value": None, "unit": "MW"},
            "p_net_mw": {"value": None, "unit": "MW"},
            "tbr": {"value": None, "unit": "1"},
            "q_peak_mw_m2": {"value": None, "unit": "MW/m^2"},
            "startup_inventory_kg": {"value": None, "unit": "kg"},
            "capital_usd": {"value": None, "unit": "USD"},
            "ai_energy_gain_credit": {"value": "0", "unit": "1"},
        }
        return normalized
    return outputs


def build_run_result(
    *,
    family: str,
    parameters: Optional[Dict[str, Any]] = None,
    run_id: Optional[str] = None,
    created_at: Optional[str] = None,
    code_commit: Optional[str] = None,
) -> Dict[str, Any]:
    params = dict(parameters or {})
    family_out = run_family(family, params)
    outputs = _normalize_outputs(family_out)

    created = created_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    commit = code_commit or git_commit()
    rid = run_id or f"run-{family}-{input_hash({'family': family, 'parameters': params})[:12]}"
    in_hash = input_hash({"family": family, "parameters": params})
    plant_config = params.get("plant_config", family_out.get("plant_config") or "eu_demo_fixed")

    discrepancy = attach_discrepancy_block(family=family_out["family"], outputs=outputs)
    uncertainty = propagate_composite_uncertainty(
        family=family_out["family"],
        outputs=outputs,
        discrepancy=discrepancy,
        plant_config=plant_config if family_out["family"] == "tokamak" else "eu_demo_fixed",
    )
    sensitivity = analyze_sensitivity(
        family=family_out["family"],
        outputs=outputs,
        plant_config=plant_config if family_out["family"] == "tokamak" else "eu_demo_fixed",
    )
    ranks = quantity_sensitivity_ranks(sensitivity)
    apply_ranks(discrepancy, ranks)
    active = recommend_high_fidelity_run(
        family=family_out["family"],
        sensitivity=sensitivity,
        discrepancy=discrepancy,
    )
    q_eng_value = outputs.get("q_eng", {}).get("value")
    multifidelity = apply_multifidelity_correction(
        low_fidelity=0.0 if q_eng_value is None else float(to_fraction(q_eng_value)),
        high_fidelity=None,
        mode="additive",
    )

    result: Dict[str, Any] = {
        "schema": "fusion-build-run-result/0.2",
        "run_id": rid,
        "input_hash": in_hash,
        "code_version": __version__,
        "code_commit": commit,
        "family": family_out["family"],
        "family_id": family_out.get("family_id"),
        "status": family_out["status"],
        "reason": family_out.get("reason"),
        "maturity": family_out.get("maturity"),
        "pixel_graph": family_out.get("pixel_graph"),
        "outputs": outputs,
        "q_sci": _gain(outputs, "q_sci"),
        "q_eng": _gain(outputs, "q_eng"),
        "q_wall": _gain(outputs, "q_wall"),
        "evidence_label": family_out["evidence_label"],
        "tier": family_out["tier"],
        "created_at": created,
        "ai_energy_gain_credit": "0",
        "discrepancy": discrepancy,
        "uncertainty": uncertainty,
        "sensitivity": {
            "status": sensitivity["status"],
            "dominant_pixel": sensitivity["dominant_pixel"],
            "pixel_ranks": sensitivity["pixel_ranks"],
            "gain_quantity_ranks": sensitivity["gain_quantity_ranks"],
            "morris_method": None if sensitivity.get("morris") is None else sensitivity["morris"]["method"],
            "sobol_method": None if sensitivity.get("sobol") is None else sensitivity["sobol"]["method"],
            "notes": sensitivity["notes"],
        },
        "active_learning": active,
        "multifidelity": multifidelity,
        "calibration_status": discrepancy["calibration_status"],
    }
    unsigned = dict(result)
    result["receipt_sha256"] = canonical_digest(unsigned)
    validate_run_result(result)
    return result
