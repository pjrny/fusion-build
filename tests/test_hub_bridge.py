"""Hub bridge against the mock HAG. No live network."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from fusion_build.control import handle_control_request
from fusion_build.hag import wrap_fusion_payload
from fusion_build.hub import DedupeStore
from fusion_build.hub_bridge import HubBridge
from fusion_build.hub_client import HubClient, HubClientError, make_testclient_transport
from fusion_build.jobs import JobStore
from fusion_build.mock_hub import MOCK_TOKENS


def _run_request(**overrides):
    req = {
        "request_id": "req-tok675-p3",
        "requester": "voidcity",
        "family": "tokamak",
        "parameters": {"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed"},
        "idempotency_key": "idemp-tok675-p3",
        "created_at": "2026-12-30T00:00:00Z",
        "request_type": "run_composite",
    }
    req.update(overrides)
    return req


def _sender(mock_hub: TestClient, agent_id: str) -> HubClient:
    return HubClient(
        token=MOCK_TOKENS[agent_id],
        agent_id=agent_id,
        base_url="http://mock-hub",
        transport=make_testclient_transport(mock_hub),
    )


def test_mock_hub_health_and_auth(mock_hub: TestClient, fusion_client: HubClient):
    health = fusion_client.health()
    assert health["ok"] is True
    assert health["version"] == "0.2.0"
    check = fusion_client.agent_check()
    assert check["agent_id"] == "fusion-node1"
    assert "general" in check["allowed_channels"]


def test_bridge_polls_runs_and_posts_export_envelope(mock_hub: TestClient, fusion_client: HubClient):
    sender = _sender(mock_hub, "voidcity-node1")
    request = _run_request()
    envelope = wrap_fusion_payload(
        message_id="task-tok675-p3",
        sender="voidcity-node1",
        recipient="fusion-node1",
        payload=request,
        msg_type="TASK",
        status="NEEDS_ACK",
        fusion_kind="fusion.job.request",
        ts="2026-12-30T00:00:00Z",
    )
    posted = sender.post_message(envelope)
    assert posted["ok"] is True

    bridge = HubBridge(fusion_client, dedupe=DedupeStore(), jobs=JobStore())
    handled = bridge.poll_once()
    assert len(handled) == 1
    result = handled[0]["response"]["result"]
    assert result["q_sci"]["value"] == "1000"
    assert result["q_eng"]["value"] != result["q_sci"]["value"]
    hub_result = handled[0]["response"]["hub_result"]
    assert hub_result["kind"] == "fusion.job.result"
    assert hub_result["payload"]["receipt_sha256"] == result["receipt_sha256"]

    inbox = sender.inbox()
    kinds = []
    for message in inbox["messages"]:
        body = json.loads(message["body"])
        kinds.append(body.get("kind") or body.get("status"))
    assert "fusion.job.ack" in kinds
    assert "fusion.job.result" in kinds
    result_msg = next(json.loads(m["body"]) for m in inbox["messages"] if json.loads(m["body"]).get("kind") == "fusion.job.result")
    assert result_msg["payload"]["q_sci"] == "1000"
    assert result_msg["payload"]["q_wall"] != result_msg["payload"]["q_eng"]


def test_bridge_receive_path_and_idempotent_replay(mock_hub: TestClient, fusion_client: HubClient):
    sender = _sender(mock_hub, "third-brain")
    request = _run_request(request_id="req-replay-p3", idempotency_key="idemp-replay-p3")
    envelope = wrap_fusion_payload(
        message_id="task-replay-p3",
        sender="third-brain",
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
    first = bridge.receive(envelope)
    second = bridge.receive(envelope)
    assert first is not None and second is not None
    assert first["response"]["result"]["receipt_sha256"] == second["response"]["result"]["receipt_sha256"]
    assert second["replay"] is True


def test_legacy_request_without_request_type_runs(mock_hub: TestClient, fusion_client: HubClient):
    request = _run_request()
    request.pop("request_type")
    envelope = wrap_fusion_payload(
        message_id="task-legacy-p3",
        sender="voidcity-node1",
        recipient="fusion-node1",
        payload=request,
        msg_type="MESSAGE",
        status="OPEN",
        fusion_kind="fusion.job.request",
        ts="2026-12-30T00:00:00Z",
    )
    sender = _sender(mock_hub, "voidcity-node1")
    sender.post_message(envelope)
    bridge = HubBridge(fusion_client, dedupe=DedupeStore(), jobs=JobStore())
    handled = bridge.receive(envelope)
    assert handled is not None
    assert handled["response"]["result"]["q_sci"]["value"] == "1000"


def test_client_requires_token(monkeypatch):
    monkeypatch.delenv("FUSION_HUB_AGENT_TOKEN", raising=False)
    try:
        HubClient(token="", agent_id="fusion-node1", base_url="http://mock-hub")
        assert False, "expected missing token"
    except HubClientError as exc:
        assert exc.status == 401


def test_combined_bearer_auth(mock_hub: TestClient):
    response = mock_hub.get(
        "/v1/agent/check",
        headers={"Authorization": f"Bearer fusion-node1.{MOCK_TOKENS['fusion-node1']}"},
    )
    assert response.status_code == 200
    assert response.json()["agent_id"] == "fusion-node1"


def test_control_run_matches_workbench_receipt():
    response = handle_control_request(_run_request(request_id="req-ctrl-parity", idempotency_key="idemp-ctrl-parity"))
    assert response["result"]["q_sci"]["value"] == "1000"
    assert response["hub_result"]["kind"] == "fusion.job.result"
