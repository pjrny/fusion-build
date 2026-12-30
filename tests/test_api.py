"""Headless API and CLI parity. No live cloud calls."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from fusion_build.api import app
from fusion_build.workbench import main as workbench_main


client = TestClient(app)


def test_list_families_and_packs():
    families = client.get("/families")
    assert families.status_code == 200
    body = families.json()
    assert body["count"] == 10
    slugs = {row["slug"] for row in body["families"]}
    assert "tokamak" in slugs
    assert "frc" in slugs
    packs = client.get("/packs")
    assert packs.status_code == 200
    assert packs.json()["count"] == 10
    tokamak = client.get("/packs/tokamak").json()
    roles = [s["role"] for s in tokamak["subsystems"]]
    assert roles == [
        "core_plasma",
        "heating",
        "magnets_driver",
        "blanket_tritium",
        "exhaust_divertor",
        "balance_of_plant",
        "controls",
    ]


def test_run_result_and_sensitivity_keep_gains_separate():
    created = client.post(
        "/runs",
        json={
            "family": "tokamak",
            "parameters": {"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed"},
            "run_id": "api-tok-675",
            "created_at": "2026-12-30T00:00:00Z",
        },
    )
    assert created.status_code == 200
    result = created.json()
    assert result["q_sci"]["value"] == "1000"
    assert result["q_eng"]["value"] != result["q_sci"]["value"]
    assert result["q_wall"]["value"] != result["q_eng"]["value"]
    assert result["discrepancy"]["gains"]["q_sci"]["delta"]["half_width"] > 0
    fetched = client.get("/runs/api-tok-675")
    assert fetched.status_code == 200
    assert fetched.json()["receipt_sha256"] == result["receipt_sha256"]
    sens = client.get("/runs/api-tok-675/sensitivity")
    assert sens.status_code == 200
    payload = sens.json()
    assert payload["q_sci"]["value"] == "1000"
    assert payload["sensitivity"]["pixel_ranks"]["q_sci"]
    assert payload["calibration_status"] == "UNVALIDATED"


def test_tools_endpoint_returns_146():
    response = client.get("/tools")
    assert response.status_code == 200
    assert response.json()["count"] == 146


def test_cli_matches_api_receipt(tmp_path: Path, capsys):
    store = tmp_path / "runs.json"
    rc = workbench_main(
        [
            "--store",
            str(store),
            "run",
            "--family",
            "tokamak",
            "--p-fus-mw",
            "675",
            "--q-sci",
            "1000",
            "--plant-config",
            "eu_demo_fixed",
            "--run-id",
            "cli-tok-675",
            "--created-at",
            "2026-12-30T00:00:00Z",
            "--code-commit",
            "testdeadbeef",
        ]
    )
    assert rc == 0
    cli_result = json.loads(capsys.readouterr().out)
    api_result = client.post(
        "/runs",
        json={
            "family": "tokamak",
            "parameters": {"p_fus_mw": "675", "q_sci": "1000", "plant_config": "eu_demo_fixed"},
            "run_id": "cli-tok-675",
            "created_at": "2026-12-30T00:00:00Z",
        },
    ).json()
    # API uses live git commit unless overridden; compare headline gains and deltas.
    assert cli_result["q_sci"] == api_result["q_sci"]
    assert cli_result["q_eng"] == api_result["q_eng"]
    assert cli_result["q_wall"] == api_result["q_wall"]
    assert cli_result["discrepancy"]["gains"]["q_sci"]["delta"] == api_result["discrepancy"]["gains"]["q_sci"]["delta"]

    rc = workbench_main(["--store", str(store), "sensitivity", "--run-id", "cli-tok-675"])
    assert rc == 0
    sens = json.loads(capsys.readouterr().out)
    assert sens["calibration_status"] == "UNVALIDATED"
    assert sens["q_sci"]["value"] != sens["q_eng"]["value"]
