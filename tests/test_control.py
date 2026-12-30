"""Control request types for 3rd brain / hub. No live network."""

from __future__ import annotations

from fastapi.testclient import TestClient

from fusion_build.api import app
from fusion_build.control import ControlError, handle_control_request
from fusion_build.hub import DedupeStore
from fusion_build.hypothesis import HypothesisStore
from fusion_build.jobs import JobStore

client = TestClient(app)


def _run(**overrides):
    req = {
        "request_type": "run_composite",
        "request_id": "req-ctrl-001",
        "requester": "third-brain",
        "family": "tokamak",
        "parameters": {"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed"},
        "idempotency_key": "idemp-ctrl-001",
        "created_at": "2026-12-30T00:00:00Z",
    }
    req.update(overrides)
    return req


def test_control_types_run_get_list_sensitivity_cancel():
    jobs = JobStore()
    store = DedupeStore()
    ran = handle_control_request(_run(), dedupe=store, jobs=jobs, code_commit="testdeadbeef")
    assert ran["result"]["q_sci"]["value"] == "1000"
    fetched = handle_control_request(
        {
            "request_type": "get_result",
            "request_id": "req-get-001",
            "requester": "third-brain",
            "run_id": "req-ctrl-001",
            "idempotency_key": "idemp-get-001",
        },
        dedupe=store,
        jobs=jobs,
    )
    assert fetched["result"]["receipt_sha256"] == ran["result"]["receipt_sha256"]
    families = handle_control_request(
        {
            "request_type": "list_families",
            "request_id": "req-fam-001",
            "requester": "third-brain",
            "idempotency_key": "idemp-fam-001",
        },
        dedupe=store,
        jobs=jobs,
    )
    assert families["count"] == 10
    sens = handle_control_request(
        {
            "request_type": "sensitivity",
            "request_id": "req-sens-001",
            "requester": "third-brain",
            "run_id": "req-ctrl-001",
            "idempotency_key": "idemp-sens-001",
        },
        dedupe=store,
        jobs=jobs,
    )
    assert sens["q_sci"]["value"] == "1000"
    assert sens["calibration_status"] == "UNVALIDATED"
    cancelled = handle_control_request(
        {
            "request_type": "cancel",
            "request_id": "req-can-001",
            "requester": "third-brain",
            "run_id": "req-ctrl-001",
            "idempotency_key": "idemp-can-001",
        },
        dedupe=store,
        jobs=jobs,
    )
    assert cancelled["status"] == "ALREADY_COMMITTED"


def test_cancel_queued_job():
    jobs = JobStore()
    jobs.mark_queued("queued-1", {"request_id": "queued-1"})
    cancelled = handle_control_request(
        {
            "request_type": "cancel",
            "request_id": "req-can-queued",
            "requester": "third-brain",
            "run_id": "queued-1",
            "idempotency_key": "idemp-can-queued",
        },
        jobs=jobs,
    )
    assert cancelled["cancelled"] is True
    assert cancelled["status"] == "CANCELLED"


def test_submit_hypothesis_never_promotes():
    jobs = JobStore()
    hypotheses = HypothesisStore()
    response = handle_control_request(
        {
            "request_type": "submit_hypothesis",
            "request_id": "hyp-001",
            "requester": "co-scientist",
            "idempotency_key": "idemp-hyp-001",
            "hypothesis": {
                "title": "Helium pumping ceiling binds Q_eng",
                "claim": "Q_eng stays below the pump ceiling even if Q_sci rises.",
                "family": "tokamak",
            },
        },
        jobs=jobs,
        hypotheses=hypotheses,
        created_at="2026-12-30T00:00:00Z",
    )
    record = response["hypothesis"]
    assert record["evidence_label"] == "SPECULATIVE"
    assert record["calibration_status"] == "UNVALIDATED"
    assert record["auto_promote"] is False
    assert record["status"] == "STORED"
    assert jobs.get("hyp-001") is None
    assert "q_sci" not in record


def test_api_control_and_hypothesis_routes():
    created = client.post("/control", json=_run(request_id="api-ctrl-001", idempotency_key="api-idemp-001"))
    assert created.status_code == 200
    assert created.json()["result"]["q_sci"]["value"] == "1000"
    listed = client.post(
        "/control",
        json={
            "request_type": "list_families",
            "request_id": "api-fam-001",
            "requester": "third-brain",
            "idempotency_key": "api-fam-001",
        },
    )
    assert listed.status_code == 200
    assert listed.json()["count"] == 10
    hyp = client.post(
        "/hypotheses",
        json={
            "request_id": "api-hyp-001",
            "requester": "co-scientist",
            "hypothesis": {"title": "Speculative claim", "claim": "Not a result."},
        },
    )
    assert hyp.status_code == 200
    body = hyp.json()
    assert body["auto_promote"] is False
    assert body["hypothesis"]["evidence_label"] == "SPECULATIVE"
    fetched = client.get("/hypotheses/api-hyp-001")
    assert fetched.status_code == 200
    missing = client.post(
        "/control",
        json={
            "request_type": "get_result",
            "request_id": "api-missing",
            "requester": "third-brain",
            "run_id": "no-such-run",
            "idempotency_key": "api-missing",
        },
    )
    assert missing.status_code == 400


def test_unknown_request_type_rejected():
    try:
        handle_control_request(
            {
                "request_type": "promote_claim",
                "request_id": "bad-1",
                "requester": "third-brain",
                "idempotency_key": "bad-1",
            }
        )
        assert False, "expected rejection"
    except ControlError:
        pass
