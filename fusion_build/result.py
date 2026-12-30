"""Build a shared run-result document used by every export platform."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fusion_build import __version__
from fusion_build.families import run_family
from fusion_build.kernel import canonical_digest
from fusion_build.schema import validate_run_result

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
    outputs = family_out.get("outputs") or {}
    # Disabled families return a compact null map without units; normalize.
    if family_out["status"] == "DISABLED_UNTIL_VALIDATED":
        outputs = {
            "q_sci": {"value": None, "unit": "1"},
            "q_eng": {"value": None, "unit": "1"},
            "q_wall": {"value": None, "unit": "1"},
            "p_fus_mw": {"value": None, "unit": "MW"},
            "p_net_mw": {"value": None, "unit": "MW"},
        }

    created = created_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    commit = code_commit or git_commit()
    rid = run_id or f"run-{family}-{input_hash({'family': family, 'parameters': params})[:12]}"
    in_hash = input_hash({"family": family, "parameters": params})

    result: Dict[str, Any] = {
        "schema": "fusion-build-run-result/0.1",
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
    }
    unsigned = dict(result)
    result["receipt_sha256"] = canonical_digest(unsigned)
    validate_run_result(result)
    return result
