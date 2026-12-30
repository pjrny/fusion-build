"""Hub request validation, ACK/result envelopes, and idempotent replay."""

from __future__ import annotations

import json
from pathlib import Path

from fusion_build.hub import DedupeStore, HubError, handle_request
from fusion_build.run import main as run_main


def _request(**overrides):
    req = {
        "request_id": "req-tok675-001",
        "requester": "voidcity",
        "family": "tokamak",
        "parameters": {"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed"},
        "idempotency_key": "idemp-tok675-001",
        "created_at": "2026-12-30T00:00:00Z",
    }
    req.update(overrides)
    return req


def test_request_runs_tier0_and_acks():
    store = DedupeStore()
    ack, result, hub_result = handle_request(
        _request(), store, created_at="2026-12-30T00:00:00Z", code_commit="testdeadbeef"
    )
    assert ack["kind"] == "fusion.job.ack"
    assert ack["status"] == "ACK"
    assert result["q_sci"]["value"] == "1000"
    assert hub_result["kind"] == "fusion.job.result"
    assert hub_result["payload"]["receipt_sha256"] == result["receipt_sha256"]
    assert hub_result["payload"]["q_sci"] == result["q_sci"]["value"]
    assert hub_result["payload"]["q_eng"] == result["q_eng"]["value"]
    assert hub_result["payload"]["q_wall"] == result["q_wall"]["value"]


def test_replay_does_not_rerun_and_returns_same_receipt():
    store = DedupeStore()
    ack1, result1, hub1 = handle_request(
        _request(), store, created_at="2026-12-30T00:00:00Z", code_commit="testdeadbeef"
    )
    ack2, result2, hub2 = handle_request(
        _request(), store, created_at="2026-12-30T00:00:00Z", code_commit="testdeadbeef"
    )
    assert ack1["status"] == "ACK"
    # Second call is a store hit: same result object contents, no second compute.
    assert result2["receipt_sha256"] == result1["receipt_sha256"]
    assert hub2["payload"]["receipt_sha256"] == hub1["payload"]["receipt_sha256"]
    assert ack2["idempotency_key"] == ack1["idempotency_key"]


def test_blind_marker_rejected():
    store = DedupeStore()
    try:
        handle_request(_request(requester="vault"), store)
        assert False, "expected rejection"
    except HubError as exc:
        assert "BLIND" in str(exc)


def test_cli_emits_ack_and_result(tmp_path: Path):
    req_path = tmp_path / "req.json"
    req_path.write_text(json.dumps(_request()), encoding="utf-8")
    out = tmp_path / "out"
    store = tmp_path / "store.json"
    rc = run_main(
        ["--request", str(req_path), "--out", str(out), "--store", str(store)]
    )
    assert rc == 0
    ack = json.loads((out / "req-tok675-001.ack.json").read_text(encoding="utf-8"))
    result = json.loads((out / "req-tok675-001.result.json").read_text(encoding="utf-8"))
    assert ack["kind"] == "fusion.job.ack"
    assert result["receipt_sha256"]
    # Replay through CLI uses the store and keeps the same receipt.
    rc2 = run_main(
        ["--request", str(req_path), "--out", str(out), "--store", str(store)]
    )
    assert rc2 == 0
    result2 = json.loads((out / "req-tok675-001.result.json").read_text(encoding="utf-8"))
    assert result2["receipt_sha256"] == result["receipt_sha256"]
