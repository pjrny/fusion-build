"""Headless workbench HTTP API. Local only; no cloud calls.

Default bind: 0.0.0.0:8790
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from fusion_build.composites import all_composite_definitions, composite_definition
from fusion_build.families import list_family_status, run_family
from fusion_build.result import build_run_result
from fusion_build.tools import load_tools

app = FastAPI(
    title="Fusion Build Workbench API",
    version="0.2.0",
    description=(
        "Headless API for family packs, composite runs, discrepancy bands, "
        "and sensitivity ranks. Q_sci, Q_eng, and Q_wall stay separate."
    ),
)

_RUNS: Dict[str, Dict[str, Any]] = {}


class RunRequest(BaseModel):
    family: str = "tokamak"
    parameters: Dict[str, Any] = Field(default_factory=dict)
    run_id: Optional[str] = None
    created_at: Optional[str] = None


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "service": "fusion-build-workbench"}


@app.get("/families")
def list_families() -> Dict[str, Any]:
    packs = list_family_status()
    return {
        "count": len(packs),
        "families": [
            {
                "slug": slug,
                "id": pack["id"],
                "name": pack["name"],
                "maturity": pack["maturity"],
                "enabled": pack["enabled"],
                "status": pack["status"],
                "tool_count": pack["tool_count"],
                "notes": pack["notes"],
            }
            for slug, pack in packs.items()
        ],
    }


@app.get("/families/{slug}")
def get_family(slug: str) -> Dict[str, Any]:
    packs = list_family_status()
    if slug not in packs:
        raise HTTPException(status_code=404, detail=f"Unknown family {slug}")
    return packs[slug]


@app.get("/packs")
def list_packs() -> Dict[str, Any]:
    return {
        "count": 10,
        "packs": [definition.to_dict() for definition in all_composite_definitions()],
    }


@app.get("/packs/{slug}")
def get_pack(slug: str) -> Dict[str, Any]:
    try:
        return composite_definition(slug).to_dict()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/tools")
def list_tools() -> Dict[str, Any]:
    tools = [tool.to_dict() for tool in load_tools()]
    return {"count": len(tools), "tools": tools}


@app.post("/runs")
def create_run(request: RunRequest) -> Dict[str, Any]:
    try:
        result = build_run_result(
            family=request.family,
            parameters=request.parameters,
            run_id=request.run_id,
            created_at=request.created_at,
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _RUNS[result["run_id"]] = result
    return result


@app.get("/runs/{run_id}")
def get_run(run_id: str) -> Dict[str, Any]:
    result = _RUNS.get(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Unknown run {run_id}")
    return result


@app.get("/runs/{run_id}/sensitivity")
def get_sensitivity(run_id: str) -> Dict[str, Any]:
    result = _RUNS.get(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Unknown run {run_id}")
    return {
        "run_id": run_id,
        "q_sci": result["q_sci"],
        "q_eng": result["q_eng"],
        "q_wall": result["q_wall"],
        "sensitivity": result["sensitivity"],
        "discrepancy_gains": result["discrepancy"]["gains"],
        "calibration_status": result["calibration_status"],
        "active_learning": result["active_learning"],
    }


@app.get("/preview/{family}")
def preview_family(family: str) -> Dict[str, Any]:
    """Run a family without storing, for CLI/API parity checks."""
    try:
        return run_family(family, {})
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def main() -> None:
    import uvicorn

    uvicorn.run("fusion_build.api:app", host="0.0.0.0", port=8790, reload=False)


if __name__ == "__main__":
    main()
