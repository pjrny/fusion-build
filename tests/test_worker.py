"""Outbound Tailscale worker: heartbeat, capabilities, lease, retry. Mock hub only."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from fusion_build.hag import wrap_fusion_payload
from fusion_build.hub import DedupeStore
from fusion_build.hub_client import HubClient, make_testclient_transport
from fusion_build.jobs import JobStore
from fusion_build.mock_hub import MOCK_TOKENS
from fusion_build.worker import FusionWorker, advertise_capabilities


def _worker(mock_hub: TestClient, worker_id: str = "fusion-worker-testival-ubuntu") -> FusionWorker:
    client = HubClient(
        token=MOCK_TOKENS[worker_id],
        agent_id=worker_id,
        base_url="http://mock-hub",
        transport=make_testclient_transport(mock_hub),
    )
    return FusionWorker(client, worker_id=worker_id, jobs=JobStore(), dedupe=DedupeStore(), lease_seconds=30)


def test_capability_advertisement_lists_tier0_tokamak_only():
    caps = advertise_capabilities("fusion-worker-wolf")
    assert caps["inbound_ports_required"] is False
    assert caps["families"] == ["tokamak"]
    assert caps["tiers"] == ["tier0"]
    assert "frc" in caps["disabled_families"]
    assert caps["workbench_port"] == 8790


def test_worker_heartbeat_and_run(mock_hub: TestClient):
    worker = _worker(mock_hub)
    beat = worker.heartbeat()
    assert beat["capabilities"]["worker_id"] == "fusion-worker-testival-ubuntu"
    coordinator = HubClient(
        token=MOCK_TOKENS["fusion-node1"],
        agent_id="fusion-node1",
        base_url="http://mock-hub",
        transport=make_testclient_transport(mock_hub),
    )
    inbox = coordinator.inbox()
    assert inbox["count"] >= 1

    sender = HubClient(
        token=MOCK_TOKENS["third-brain"],
        agent_id="third-brain",
        base_url="http://mock-hub",
        transport=make_testclient_transport(mock_hub),
    )
    request = {
        "request_type": "run_composite",
        "request_id": "req-worker-001",
        "requester": "third-brain",
        "family": "tokamak",
        "parameters": {"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed"},
        "idempotency_key": "idemp-worker-001",
        "created_at": "2026-12-30T00:00:00Z",
    }
    envelope = wrap_fusion_payload(
        message_id="task-worker-001",
        sender="third-brain",
        recipient="fusion-worker-testival-ubuntu",
        payload=request,
        msg_type="TASK",
        status="NEEDS_ACK",
        fusion_kind="fusion.job.request",
        ts="2026-12-30T00:00:00Z",
    )
    sender.post_message(envelope)
    handled = worker.poll_once()
    runs = [row for row in handled if row.get("response")]
    assert runs
    assert runs[0]["response"]["result"]["q_sci"]["value"] == "1000"


def test_lease_blocks_second_worker_until_timeout():
    jobs = JobStore()
    jobs.mark_queued("lease-1", {"request_id": "lease-1"})
    now = datetime(2026, 12, 30, 0, 0, tzinfo=timezone.utc)
    jobs.acquire_lease("lease-1", "fusion-worker-wolf", lease_seconds=30, now=now)
    try:
        jobs.acquire_lease("lease-1", "fusion-worker-testival", lease_seconds=30, now=now + timedelta(seconds=5))
        assert False, "expected lease hold"
    except RuntimeError as exc:
        assert str(exc) == "LEASE_HELD"
    reclaimed = jobs.acquire_lease(
        "lease-1",
        "fusion-worker-testival",
        lease_seconds=30,
        now=now + timedelta(seconds=31),
    )
    assert reclaimed["lease_owner"] == "fusion-worker-testival"
    assert reclaimed["attempts"] == 2


def test_safe_retry_replays_committed_key(mock_hub: TestClient):
    worker = _worker(mock_hub, "fusion-worker-wolf")
    request = {
        "request_type": "run_composite",
        "request_id": "req-worker-retry",
        "requester": "third-brain",
        "family": "tokamak",
        "parameters": {"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed"},
        "idempotency_key": "idemp-worker-retry",
        "created_at": "2026-12-30T00:00:00Z",
    }
    envelope = wrap_fusion_payload(
        message_id="task-worker-retry",
        sender="third-brain",
        recipient="fusion-worker-wolf",
        payload=request,
        msg_type="TASK",
        status="NEEDS_ACK",
        fusion_kind="fusion.job.request",
        ts="2026-12-30T00:00:00Z",
    )
    sender = HubClient(
        token=MOCK_TOKENS["third-brain"],
        agent_id="third-brain",
        base_url="http://mock-hub",
        transport=make_testclient_transport(mock_hub),
    )
    sender.post_message(envelope)
    first = worker.run_task(envelope)
    second = worker.run_task(envelope)
    assert first["response"]["result"]["receipt_sha256"] == second["response"]["result"]["receipt_sha256"]
    assert second["replay"] is True


def test_worker_rejects_disabled_family(mock_hub: TestClient):
    worker = _worker(mock_hub, "fusion-worker-testival")
    request = {
        "request_type": "run_composite",
        "request_id": "req-worker-frc",
        "requester": "third-brain",
        "family": "frc",
        "parameters": {},
        "idempotency_key": "idemp-worker-frc",
    }
    envelope = wrap_fusion_payload(
        message_id="task-worker-frc",
        sender="third-brain",
        recipient="fusion-worker-testival",
        payload=request,
        msg_type="TASK",
        status="NEEDS_ACK",
        fusion_kind="fusion.job.request",
        ts="2026-12-30T00:00:00Z",
    )
    sender = HubClient(
        token=MOCK_TOKENS["third-brain"],
        agent_id="third-brain",
        base_url="http://mock-hub",
        transport=make_testclient_transport(mock_hub),
    )
    sender.post_message(envelope)
    handled = worker.run_task(envelope)
    assert handled["status"] == "REJECTED"
    assert "WORKER_CANNOT_RUN_FAMILY" in handled["reason"]
