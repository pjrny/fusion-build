"""Write one run result to GitHub JSON, Supabase SQL, HF layout, and a hub envelope.

No network calls. Supabase and Hugging Face artifacts are files only.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from fusion_build.kernel import canonical_digest
from fusion_build.schema import validate_run_result

REPO_ROOT = Path(__file__).resolve().parent.parent


def _gain_delta(result: Dict[str, Any], gain: str) -> Dict[str, Any]:
    band = ((result.get("discrepancy") or {}).get("gains") or {}).get(gain) or {}
    return {
        "delta": band.get("delta"),
        "bounds": band.get("bounds"),
        "calibration_status": band.get("calibration_status"),
    }


def _canonical_numbers(result: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "run_id": result["run_id"],
        "q_sci": result["q_sci"],
        "q_eng": result["q_eng"],
        "q_wall": result["q_wall"],
        "receipt_sha256": result["receipt_sha256"],
        "outputs": result["outputs"],
        "evidence_label": result["evidence_label"],
        "status": result["status"],
        "delta_coordinates": (result.get("discrepancy") or {}).get("delta_coordinates"),
        "q_sci_delta": _gain_delta(result, "q_sci"),
        "q_eng_delta": _gain_delta(result, "q_eng"),
        "q_wall_delta": _gain_delta(result, "q_wall"),
    }


def github_json_path(result: Dict[str, Any], root: Optional[Path] = None) -> Path:
    base = Path(root) if root is not None else REPO_ROOT
    return base / "results" / f"{result['run_id']}.json"


def write_github_json(result: Dict[str, Any], root: Optional[Path] = None) -> Path:
    validate_run_result(result)
    path = github_json_path(result, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def supabase_row(result: Dict[str, Any]) -> Dict[str, Any]:
    """Row payload matching supabase/migrations/0001_init.sql. Does not connect."""
    return {
        "runs": {
            "run_id": result["run_id"],
            "input_hash": result["input_hash"],
            "code_version": result["code_version"],
            "code_commit": result["code_commit"],
            "family": result["family"],
            "status": result["status"],
            "created_at": result["created_at"],
        },
        "results": {
            "run_id": result["run_id"],
            "q_sci": result["q_sci"]["value"],
            "q_eng": result["q_eng"]["value"],
            "q_wall": result["q_wall"]["value"],
            "evidence_label": result["evidence_label"],
            "outputs": result["outputs"],
            "discrepancy": {
                "delta_coordinates": (result.get("discrepancy") or {}).get("delta_coordinates"),
                "gains": (result.get("discrepancy") or {}).get("gains"),
            },
        },
        "receipts": {
            "run_id": result["run_id"],
            "receipt_sha256": result["receipt_sha256"],
        },
        "pixels": {
            "run_id": result["run_id"],
            "pixel_graph": result["pixel_graph"],
        },
    }


def write_supabase_sql(result: Dict[str, Any], root: Optional[Path] = None) -> Path:
    base = Path(root) if root is not None else REPO_ROOT
    path = base / "results" / "supabase" / f"{result['run_id']}.sql"
    path.parent.mkdir(parents=True, exist_ok=True)
    row = supabase_row(result)
    outputs_json = json.dumps(row["results"]["outputs"], sort_keys=True).replace("'", "''")
    graph_json = json.dumps(row["pixels"]["pixel_graph"], sort_keys=True).replace("'", "''")

    def lit(value: Any) -> str:
        if value is None:
            return "NULL"
        return "'" + str(value).replace("'", "''") + "'"

    sql = f"""-- Generated ledger row. Do not apply without operator approval.
INSERT INTO runs (run_id, input_hash, code_version, code_commit, family, status, created_at)
VALUES ({lit(row['runs']['run_id'])}, {lit(row['runs']['input_hash'])}, {lit(row['runs']['code_version'])}, {lit(row['runs']['code_commit'])}, {lit(row['runs']['family'])}, {lit(row['runs']['status'])}, {lit(row['runs']['created_at'])});
INSERT INTO results (run_id, q_sci, q_eng, q_wall, evidence_label, outputs)
VALUES ({lit(row['results']['run_id'])}, {lit(row['results']['q_sci'])}, {lit(row['results']['q_eng'])}, {lit(row['results']['q_wall'])}, {lit(row['results']['evidence_label'])}, '{outputs_json}'::jsonb);
INSERT INTO receipts (run_id, receipt_sha256)
VALUES ({lit(row['receipts']['run_id'])}, {lit(row['receipts']['receipt_sha256'])});
INSERT INTO pixels (run_id, pixel_graph)
VALUES ({lit(row['pixels']['run_id'])}, '{graph_json}'::jsonb);
"""
    path.write_text(sql, encoding="utf-8")
    sidecar = path.with_suffix(".json")
    sidecar.write_text(json.dumps(row, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def write_hf_layout(result: Dict[str, Any], root: Optional[Path] = None) -> Path:
    """JSONL always; Parquet only if pyarrow is installed. Does not upload."""
    base = Path(root) if root is not None else REPO_ROOT
    data_dir = base / "hf" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "run_id": result["run_id"],
        "family": result["family"],
        "status": result["status"],
        "q_sci": result["q_sci"]["value"],
        "q_eng": result["q_eng"]["value"],
        "q_wall": result["q_wall"]["value"],
        "evidence_label": result["evidence_label"],
        "receipt_sha256": result["receipt_sha256"],
        "created_at": result["created_at"],
        "outputs": result["outputs"],
        "delta_coordinates": (result.get("discrepancy") or {}).get("delta_coordinates"),
        "q_sci_delta": _gain_delta(result, "q_sci"),
        "q_eng_delta": _gain_delta(result, "q_eng"),
        "q_wall_delta": _gain_delta(result, "q_wall"),
    }
    jsonl_path = data_dir / "runs.jsonl"
    existing = []
    if jsonl_path.exists():
        existing = [
            json.loads(line)
            for line in jsonl_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    existing = [row for row in existing if row.get("run_id") != result["run_id"]]
    existing.append(record)
    existing.sort(key=lambda row: row["run_id"])
    jsonl_path.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in existing),
        encoding="utf-8",
    )
    _maybe_write_parquet(existing, data_dir / "runs.parquet")
    return jsonl_path


def _maybe_write_parquet(rows: list, path: Path) -> None:
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        return
    table = pa.Table.from_pylist(
        [
            {
                "run_id": r["run_id"],
                "family": r["family"],
                "status": r["status"],
                "q_sci": r["q_sci"],
                "q_eng": r["q_eng"],
                "q_wall": r["q_wall"],
                "evidence_label": r["evidence_label"],
                "receipt_sha256": r["receipt_sha256"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    )
    pq.write_table(table, path)


def hub_envelope(result: Dict[str, Any]) -> Dict[str, Any]:
    """Compact Cloudflare hub result envelope. Does not call the hub."""
    return {
        "message_id": f"msg-{result['run_id']}",
        "idempotency_key": result["run_id"],
        "correlation_id": result["run_id"],
        "kind": "fusion.job.result",
        "project": "general",
        "channel": "fusion-sim",
        "from_agent": "fusion-node1",
        "payload": {
            "solver_pack": "tier0_exact_kernel",
            "fusion_family": result["family"],
            "status": result["status"],
            "receipt_sha256": result["receipt_sha256"],
            "q_sci": result["q_sci"]["value"],
            "q_eng": result["q_eng"]["value"],
            "q_wall": result["q_wall"]["value"],
            "evidence_label": result["evidence_label"],
            "delta_coordinates": (result.get("discrepancy") or {}).get("delta_coordinates"),
            "q_sci_delta": _gain_delta(result, "q_sci"),
            "q_eng_delta": _gain_delta(result, "q_eng"),
            "q_wall_delta": _gain_delta(result, "q_wall"),
        },
    }


def write_hub_envelope(result: Dict[str, Any], root: Optional[Path] = None) -> Path:
    base = Path(root) if root is not None else REPO_ROOT
    path = base / "results" / "hub" / f"{result['run_id']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    envelope = hub_envelope(result)
    path.write_text(json.dumps(envelope, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def export_all(result: Dict[str, Any], root: Optional[Path] = None) -> Dict[str, Any]:
    github = write_github_json(result, root)
    supabase = write_supabase_sql(result, root)
    hf = write_hf_layout(result, root)
    hub = write_hub_envelope(result, root)
    return {
        "github": str(github),
        "supabase": str(supabase),
        "huggingface": str(hf),
        "cloudflare_hub": str(hub),
        "numbers": _canonical_numbers(result),
        "receipt_sha256": result["receipt_sha256"],
        "numbers_digest": canonical_digest(_canonical_numbers(result)),
    }


def load_export_numbers(root: Path, run_id: str) -> Dict[str, Dict[str, Any]]:
    """Reload the four exports and extract the comparable headline numbers."""
    github = json.loads((root / "results" / f"{run_id}.json").read_text(encoding="utf-8"))
    supabase = json.loads(
        (root / "results" / "supabase" / f"{run_id}.json").read_text(encoding="utf-8")
    )
    hf_rows = [
        json.loads(line)
        for line in (root / "hf" / "data" / "runs.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    hf = next(row for row in hf_rows if row["run_id"] == run_id)
    hub = json.loads((root / "results" / "hub" / f"{run_id}.json").read_text(encoding="utf-8"))
    return {
        "github": {
            "q_sci": github["q_sci"]["value"],
            "q_eng": github["q_eng"]["value"],
            "q_wall": github["q_wall"]["value"],
            "receipt_sha256": github["receipt_sha256"],
        },
        "supabase": {
            "q_sci": supabase["results"]["q_sci"],
            "q_eng": supabase["results"]["q_eng"],
            "q_wall": supabase["results"]["q_wall"],
            "receipt_sha256": supabase["receipts"]["receipt_sha256"],
        },
        "huggingface": {
            "q_sci": hf["q_sci"],
            "q_eng": hf["q_eng"],
            "q_wall": hf["q_wall"],
            "receipt_sha256": hf["receipt_sha256"],
        },
        "cloudflare_hub": {
            "q_sci": hub["payload"]["q_sci"],
            "q_eng": hub["payload"]["q_eng"],
            "q_wall": hub["payload"]["q_wall"],
            "receipt_sha256": hub["payload"]["receipt_sha256"],
        },
    }
