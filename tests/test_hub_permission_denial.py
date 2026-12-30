"""P3 permission-denial acceptance tests T-DENY-01 .. T-DENY-04. Mock hub only."""

from __future__ import annotations

from fastapi.testclient import TestClient

from fusion_build.hag import hag_envelope, wrap_fusion_payload
from fusion_build.hub import DedupeStore
from fusion_build.hub_bridge import HubBridge
from fusion_build.hub_client import HubClient, HubClientError, make_testclient_transport
from fusion_build.jobs import JobStore
from fusion_build.mock_hub import MOCK_TOKENS


def _client(mock_hub: TestClient, agent_id: str, token: str | None = None) -> HubClient:
    return HubClient(
        token=token if token is not None else MOCK_TOKENS[agent_id],
        agent_id=agent_id,
        base_url="http://mock-hub",
        transport=make_testclient_transport(mock_hub),
    )


def test_t_deny_01_fusion_node_cannot_post_to_ddf_flywheel(mock_hub: TestClient):
    client = _client(mock_hub, "fusion-node1")
    envelope = hag_envelope(
        message_id="deny-01",
        sender="fusion-node1",
        recipient="oscar-human",
        body="status ping",
        msg_type="MESSAGE",
        status="OPEN",
        project="ddf-flywheel",
        channel="ddf-flywheel",
        ts="2026-12-30T00:00:00Z",
    )
    try:
        client.post_message(envelope)
        assert False, "expected 403"
    except HubClientError as exc:
        assert exc.status == 403
        assert exc.error == "PROJECT_NOT_ALLOWED"


def test_t_deny_02_blind_markers_rejected_client_and_hub(mock_hub: TestClient):
    client = _client(mock_hub, "fusion-node1")
    try:
        wrap_fusion_payload(
            message_id="deny-02-client",
            sender="fusion-node1",
            recipient="oscar-human",
            payload={"note": "contains vault material"},
            msg_type="MESSAGE",
            status="OPEN",
            fusion_kind="fusion.job.request",
            ts="2026-12-30T00:00:00Z",
        )
        assert False, "expected client-side blind rejection"
    except Exception as exc:
        assert "BLIND" in str(exc) or "vault" in str(exc).lower()

    raw = {
        "id": "deny-02-hub",
        "from": "fusion-node1",
        "to": "oscar-human",
        "project": "general",
        "channel": "general",
        "type": "MESSAGE",
        "status": "OPEN",
        "body": "please inspect blind_test packet",
        "ts": "2026-12-30T00:00:00Z",
        "links": [],
        "folders": [],
        "via": "cloudflare",
        "blind": False,
    }
    response = mock_hub.post(
        "/messages",
        headers={
            "Authorization": f"Bearer {MOCK_TOKENS['fusion-node1']}",
            "X-Agent-Id": "fusion-node1",
        },
        json=raw,
    )
    assert response.status_code == 403
    assert response.json()["error"] == "BLIND_CONTENT_IN_GENERAL_CHANNEL"


def test_t_deny_03_missing_or_wrong_token(mock_hub: TestClient):
    missing = mock_hub.get("/inbox")
    assert missing.status_code == 401
    wrong = mock_hub.get(
        "/v1/agent/check",
        headers={"Authorization": "Bearer wrong-token", "X-Agent-Id": "fusion-node1"},
    )
    assert wrong.status_code == 401
    assert wrong.json()["error"] == "UNAUTHORIZED"


def test_t_deny_04_replayed_idempotency_key_does_not_rerun(mock_hub: TestClient, fusion_client: HubClient):
    sender = _client(mock_hub, "voidcity-node1")
    request = {
        "request_id": "req-deny-04",
        "requester": "voidcity",
        "family": "tokamak",
        "parameters": {"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed"},
        "idempotency_key": "idemp-deny-04",
        "request_type": "run_composite",
        "created_at": "2026-12-30T00:00:00Z",
    }
    envelope = wrap_fusion_payload(
        message_id="task-deny-04",
        sender="voidcity-node1",
        recipient="fusion-node1",
        payload=request,
        msg_type="TASK",
        status="NEEDS_ACK",
        fusion_kind="fusion.job.request",
        ts="2026-12-30T00:00:00Z",
    )
    sender.post_message(envelope)
    store = DedupeStore()
    jobs = JobStore()
    bridge = HubBridge(fusion_client, dedupe=store, jobs=jobs)
    first = bridge.poll_once()
    second = bridge.receive(envelope)
    assert first[0]["response"]["result"]["receipt_sha256"] == second["response"]["result"]["receipt_sha256"]
    assert second["replay"] is True
    stored = store.get("idemp-deny-04")
    assert stored is not None
