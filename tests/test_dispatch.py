"""Coordinator dispatch to workers: registry, placement, results, timeouts, dedupe. Mock hub only."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from fastapi.testclient import TestClient

from fusion_build.dispatch import Dispatcher, DispatchState
from fusion_build.hag import parse_fusion_body, wrap_fusion_payload
from fusion_build.hub import DedupeStore
from fusion_build.hub_bridge import HubBridge
from fusion_build.hub_client import HubClient, make_testclient_transport
from fusion_build.jobs import JobStore
from fusion_build.mock_hub import MOCK_TOKENS
from fusion_build.worker import FusionWorker, advertise_capabilities

T0 = datetime.now(timezone.utc)


class Clock:
    def __init__(self, start: datetime = T0) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


def _client(mock_hub: TestClient, agent_id: str) -> HubClient:
    return HubClient(
        token=MOCK_TOKENS[agent_id],
        agent_id=agent_id,
        base_url="http://mock-hub",
        transport=make_testclient_transport(mock_hub),
    )


@pytest.fixture
def hub_clock(mock_hub_state, monkeypatch):
    """Mock-hub created_at follows the test clock, as hub receipt time does in reality."""
    clock = Clock()

    class _DT:
        @staticmethod
        def now(tz=None):
            return clock.now

    monkeypatch.setattr("fusion_build.mock_hub.datetime", _DT)
    return clock


def _coordinator(mock_hub: TestClient, clock: Clock, **kwargs):
    bridge = HubBridge(_client(mock_hub, "fusion-node1"), dedupe=DedupeStore(), jobs=JobStore())
    dispatcher = Dispatcher(bridge, state=DispatchState(), clock=clock, **kwargs)
    bridge.dispatcher = dispatcher
    return bridge, dispatcher


def _worker(mock_hub: TestClient, worker_id: str) -> FusionWorker:
    return FusionWorker(_client(mock_hub, worker_id), worker_id=worker_id, jobs=JobStore(), dedupe=DedupeStore())


def _request(n: str = "1", **overrides):
    req = {
        "request_type": "run_composite",
        "request_id": f"req-disp-{n}",
        "requester": "chatgpt-requester",
        "family": "tokamak",
        "parameters": {"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed", "tier": 0},
        "idempotency_key": f"idem-disp-{n}",
    }
    req.update(overrides)
    return req


def _send_request(mock_hub: TestClient, request, message_id: str, sender: str = "chatgpt-requester", msg_type="TASK"):
    env = wrap_fusion_payload(
        message_id=message_id,
        sender=sender,
        recipient="fusion-node1",
        payload=request,
        msg_type=msg_type,
        status="NEEDS_ACK",
        fusion_kind="fusion.job.request",
    )
    _client(mock_hub, sender).post_message(env)
    return env


def _bodies_to(mock_hub: TestClient, agent_id: str):
    inbox = _client(mock_hub, agent_id).inbox(project="general", limit=200)
    return [(m, parse_fusion_body(m) or {}) for m in inbox["messages"] if m["to"] == agent_id]


def _results_to(mock_hub: TestClient, agent_id: str):
    return [(m, b) for m, b in _bodies_to(mock_hub, agent_id) if b.get("kind") == "fusion.job.result"]


def test_heartbeat_registers_worker_and_lease_expiry(mock_hub: TestClient, hub_clock: Clock):
    clock = hub_clock
    _, disp = _coordinator(mock_hub, clock)
    _worker(mock_hub, "fusion-worker-wolf").heartbeat()
    disp.poll_once()
    view = disp.registry_view(clock.now)
    assert view["fusion-worker-wolf"]["alive"] is True
    assert view["fusion-worker-wolf"]["families"] == ["tokamak"]
    clock.advance(59)
    assert disp.registry_view(clock.now)["fusion-worker-wolf"]["alive"] is True
    clock.advance(2)
    assert disp.registry_view(clock.now)["fusion-worker-wolf"]["alive"] is False


def test_job_is_dispatched_run_by_worker_and_returned_to_requester(mock_hub: TestClient, hub_clock: Clock):
    clock = hub_clock
    bridge, disp = _coordinator(mock_hub, clock)
    wolf = _worker(mock_hub, "fusion-worker-wolf")
    wolf.heartbeat()
    _send_request(mock_hub, _request("a"), "task-disp-a")

    events = bridge.poll_once()
    dispatched = [e for e in events if e.get("event") == "DISPATCHED"]
    assert dispatched and dispatched[0]["worker"] == "fusion-worker-wolf"
    # Nothing delivered to the requester yet.
    assert _results_to(mock_hub, "chatgpt-requester") == []
    # The worker sees a TASK carrying the original request unchanged.
    tasks = [(m, b) for m, b in _bodies_to(mock_hub, "fusion-worker-wolf") if m["type"] == "TASK"]
    assert len(tasks) == 1
    assert tasks[0][1]["idempotency_key"] == "idem-disp-a"
    assert tasks[0][0]["metadata"]["requester_agent"] == "chatgpt-requester"

    handled = wolf.poll_once()
    assert any(h.get("response") for h in handled)

    events = bridge.poll_once()
    assert any(e.get("event") == "DELIVERED" for e in events)
    results = _results_to(mock_hub, "chatgpt-requester")
    assert len(results) == 1
    body = results[0][1]
    assert body["idempotency_key"] == "idem-disp-a"
    assert body["correlation_id"] == "req-disp-a"
    assert body["payload"]["q_sci"] == "1000"
    assert body["payload"]["q_eng"] != body["payload"]["q_sci"]
    for key in ("q_sci_delta", "q_eng_delta", "q_wall_delta"):
        assert body["payload"][key]["calibration_status"] == "UNVALIDATED"
    prov = body["dispatch"]
    assert prov["executed_by"] == "fusion-worker-wolf"
    assert prov["mode"] == "worker"
    assert prov["request_id"] == "req-disp-a"
    assert prov["idempotency_key"] == "idem-disp-a"
    assert "cost_usd" in prov and prov["cost_usd"] is None


def test_no_live_worker_falls_back_to_local_run(mock_hub: TestClient, hub_clock: Clock):
    clock = hub_clock
    bridge, disp = _coordinator(mock_hub, clock)
    _send_request(mock_hub, _request("b"), "task-disp-b")
    handled = bridge.poll_once()
    assert handled[0]["response"]["result"]["q_sci"]["value"] == "1000"
    results = _results_to(mock_hub, "chatgpt-requester")
    assert len(results) == 1
    assert results[0][1]["dispatch"]["mode"] == "local_fallback"
    assert results[0][1]["dispatch"]["executed_by"] == "fusion-node1"


def test_expired_worker_counts_as_no_live_worker(mock_hub: TestClient, hub_clock: Clock):
    clock = hub_clock
    bridge, disp = _coordinator(mock_hub, clock)
    _worker(mock_hub, "fusion-worker-wolf").heartbeat()
    disp.poll_once()
    clock.advance(120)
    _send_request(mock_hub, _request("c"), "task-disp-c")
    bridge.poll_once()
    assert [b for _, b in _bodies_to(mock_hub, "fusion-worker-wolf") if b.get("request_type")] == []
    assert _results_to(mock_hub, "chatgpt-requester")[0][1]["dispatch"]["mode"] == "local_fallback"


def test_fallback_disabled_leaves_job_waiting_then_dispatches(mock_hub: TestClient, hub_clock: Clock):
    clock = hub_clock
    bridge, disp = _coordinator(mock_hub, clock, local_fallback=False)
    _send_request(mock_hub, _request("d"), "task-disp-d")
    events = bridge.poll_once()
    assert any(e.get("event") == "WAITING" for e in events)
    assert _results_to(mock_hub, "chatgpt-requester") == []
    _worker(mock_hub, "fusion-worker-mac").heartbeat()
    events = bridge.poll_once()
    assert any(e.get("event") == "DISPATCHED" and e.get("worker") == "fusion-worker-mac" for e in events)


def test_worker_missing_lease_triggers_reassignment(mock_hub: TestClient, hub_clock: Clock):
    clock = hub_clock
    bridge, disp = _coordinator(mock_hub, clock)
    wolf = _worker(mock_hub, "fusion-worker-wolf")
    mac = _worker(mock_hub, "fusion-worker-mac")
    wolf.heartbeat()
    mac.heartbeat()
    _send_request(mock_hub, _request("e"), "task-disp-e")
    events = bridge.poll_once()
    first = [e for e in events if e.get("event") == "DISPATCHED"][0]["worker"]
    other = "fusion-worker-mac" if first == "fusion-worker-wolf" else "fusion-worker-wolf"
    # Only the other worker keeps heartbeating; the assigned one goes silent.
    clock.advance(50)
    (mac if other == "fusion-worker-mac" else wolf).heartbeat()
    clock.advance(15)
    (mac if other == "fusion-worker-mac" else wolf).heartbeat()
    events = bridge.poll_once()
    assert any(e.get("event") == "WORKER_LEASE_MISSED" and e.get("worker") == first for e in events)
    redispatched = [e for e in events if e.get("event") == "DISPATCHED"]
    assert redispatched and redispatched[0]["worker"] == other and redispatched[0]["attempt"] == 2

    (mac if other == "fusion-worker-mac" else wolf).poll_once()
    bridge.poll_once()
    results = _results_to(mock_hub, "chatgpt-requester")
    assert len(results) == 1
    assert results[0][1]["dispatch"]["executed_by"] == other


def test_dispatch_timeout_reassigns_even_if_worker_alive(mock_hub: TestClient, hub_clock: Clock):
    clock = hub_clock
    bridge, disp = _coordinator(mock_hub, clock, dispatch_timeout_seconds=30)
    wolf = _worker(mock_hub, "fusion-worker-wolf")
    wolf.heartbeat()
    _send_request(mock_hub, _request("f"), "task-disp-f")
    bridge.poll_once()
    # Wolf stays alive but never returns a result; no other worker exists.
    for _ in range(3):
        clock.advance(31)
        wolf.heartbeat()
        events = bridge.poll_once()
    # max_attempts is 3: after the attempts run out the job falls back locally.
    results = _results_to(mock_hub, "chatgpt-requester")
    assert len(results) == 1
    assert results[0][1]["dispatch"]["mode"] == "local_fallback"
    job = list(disp.state.jobs.values())[0]
    assert job["attempts"] == 3
    assert any(h["event"] == "DISPATCH_TIMEOUT" for h in job["history"])


def test_duplicate_request_delivery_does_not_dispatch_twice(mock_hub: TestClient, hub_clock: Clock):
    clock = hub_clock
    bridge, disp = _coordinator(mock_hub, clock)
    wolf = _worker(mock_hub, "fusion-worker-wolf")
    wolf.heartbeat()
    _send_request(mock_hub, _request("g"), "task-disp-g1")
    bridge.poll_once()
    # Same idempotency key delivered again under a new message id.
    _send_request(mock_hub, _request("g"), "task-disp-g2")
    events = bridge.poll_once()
    assert any(e.get("event") == "DUPLICATE_IGNORED" for e in events)
    tasks = [m for m, b in _bodies_to(mock_hub, "fusion-worker-wolf") if m["type"] == "TASK"]
    assert len(tasks) == 1

    wolf.poll_once()
    bridge.poll_once()
    assert len(_results_to(mock_hub, "chatgpt-requester")) == 1

    # After completion, another duplicate replays without re-running.
    _send_request(mock_hub, _request("g"), "task-disp-g3")
    events = bridge.poll_once()
    assert any(e.get("event") == "REPLAY" for e in events)
    tasks = [m for m, b in _bodies_to(mock_hub, "fusion-worker-wolf") if m["type"] == "TASK"]
    assert len(tasks) == 1
    results = _results_to(mock_hub, "chatgpt-requester")
    assert len(results) == 1  # replay reuses the same result message id


def test_worker_does_not_rerun_duplicate_job_delivery(mock_hub: TestClient):
    wolf = _worker(mock_hub, "fusion-worker-wolf")
    request = _request("h")
    for mid in ("dup-h-1", "dup-h-2"):
        env = wrap_fusion_payload(
            message_id=mid,
            sender="fusion-node1",
            recipient="fusion-worker-wolf",
            payload=request,
            msg_type="TASK",
            status="NEEDS_ACK",
            fusion_kind="fusion.job.dispatch",
        )
        _client(mock_hub, "fusion-node1").post_message(env)
    handled = wolf.poll_once()
    runs = [h for h in handled if h.get("response")]
    assert len(runs) == 2
    assert runs[0]["replay"] is False and runs[1]["replay"] is True
    # A second poll does not handle the same messages again.
    assert wolf.poll_once() == []


def test_late_result_after_delivery_is_ignored(mock_hub: TestClient, hub_clock: Clock):
    clock = hub_clock
    bridge, disp = _coordinator(mock_hub, clock)
    wolf = _worker(mock_hub, "fusion-worker-wolf")
    wolf.heartbeat()
    _send_request(mock_hub, _request("i"), "task-disp-i")
    bridge.poll_once()
    wolf.poll_once()
    bridge.poll_once()
    # A second, different result message for the same key arrives late.
    late = wrap_fusion_payload(
        message_id="late-i",
        sender="fusion-worker-wolf",
        recipient="fusion-node1",
        payload={"kind": "fusion.job.result", "status": "REJECTED", "idempotency_key": "idem-disp-i"},
        msg_type="STATUS",
        status="DONE",
        fusion_kind="fusion.job.result",
    )
    _client(mock_hub, "fusion-worker-wolf").post_message(late)
    events = bridge.poll_once()
    assert any(e.get("event") == "LATE_RESULT_IGNORED" for e in events)
    results = _results_to(mock_hub, "chatgpt-requester")
    assert len(results) == 1 and results[0][1]["payload"]["status"] == "COMMITTED"


def test_busy_worker_makes_second_job_wait_then_takes_it(mock_hub: TestClient, hub_clock: Clock):
    clock = hub_clock
    bridge, disp = _coordinator(mock_hub, clock)
    wolf = _worker(mock_hub, "fusion-worker-wolf")
    wolf.heartbeat()
    _send_request(mock_hub, _request("j1"), "task-disp-j1")
    _send_request(mock_hub, _request("j2"), "task-disp-j2")
    events = bridge.poll_once()
    assert sum(1 for e in events if e.get("event") == "DISPATCHED") == 1
    # The only capable worker is alive but busy (max_concurrent 1): the second job waits.
    assert sum(1 for e in events if e.get("event") == "WAITING") >= 1
    wolf.poll_once()
    events = bridge.poll_once()
    assert any(e.get("event") == "DELIVERED" for e in events)
    assert any(e.get("event") == "DISPATCHED" for e in events)
    wolf.poll_once()
    bridge.poll_once()
    results = _results_to(mock_hub, "chatgpt-requester")
    assert sorted(b["idempotency_key"] for _, b in results) == ["idem-disp-j1", "idem-disp-j2"]
    assert all(b["dispatch"]["executed_by"] == "fusion-worker-wolf" for _, b in results)


def test_unknown_family_still_rejected_cleanly_with_dispatch_on(mock_hub: TestClient, hub_clock: Clock):
    clock = hub_clock
    bridge, disp = _coordinator(mock_hub, clock)
    _worker(mock_hub, "fusion-worker-wolf").heartbeat()
    _send_request(mock_hub, _request("k", family="A01_tokamak"), "task-disp-k")
    bridge.poll_once()
    replies = [(m, b) for m, b in _bodies_to(mock_hub, "chatgpt-requester") if m["type"] == "STATUS"]
    assert len(replies) == 1
    assert replies[0][1]["control"]["status"] == "REJECTED"
    assert [m for m, b in _bodies_to(mock_hub, "fusion-worker-wolf") if m["type"] == "TASK"] == []


def test_control_requests_stay_local(mock_hub: TestClient, hub_clock: Clock):
    clock = hub_clock
    bridge, disp = _coordinator(mock_hub, clock)
    _worker(mock_hub, "fusion-worker-wolf").heartbeat()
    _send_request(
        mock_hub,
        {"request_type": "list_families", "request_id": "req-lf", "requester": "chatgpt-requester", "idempotency_key": "idem-lf"},
        "task-disp-lf",
    )
    handled = bridge.poll_once()
    assert handled[0]["response"]["request_type"] == "list_families"
    assert [m for m, b in _bodies_to(mock_hub, "fusion-worker-wolf") if m["type"] == "TASK"] == []


def test_mac_capabilities_report_machine_os_arch_and_metal():
    caps = advertise_capabilities("fusion-worker-mac")
    assert caps["machine"] == "Mac"
    assert caps["os"] == "macos"
    assert caps["arch"]
    assert caps["accelerators"][0]["type"] == "metal"


def test_accelerators_do_not_affect_tier0_placement(mock_hub: TestClient, hub_clock: Clock):
    clock = hub_clock
    bridge, disp = _coordinator(mock_hub, clock)
    # A worker advertising a GPU is not preferred over one without; placement is by name/load.
    for wid in ("fusion-worker-mac", "fusion-worker-wolf"):
        caps = advertise_capabilities(wid)
        payload = {"kind": "fusion.worker.heartbeat", "worker_id": wid, "capabilities": caps}
        env = wrap_fusion_payload(
            message_id=f"hb-{wid}-acc",
            sender=wid,
            recipient="fusion-node1",
            payload=payload,
            msg_type="STATUS",
            status="OPEN",
            fusion_kind="fusion.worker.heartbeat",
        )
        _client(mock_hub, wid).post_message(env)
    disp.poll_once()
    assert disp.state.workers["fusion-worker-mac"]["accelerators"]
    job = {"request": _request("acc"), "tier": "tier0"}
    picked = disp.pick_worker(job, disp.clock())
    disp.state.workers["fusion-worker-mac"]["accelerators"] = None
    picked_without = disp.pick_worker(job, disp.clock())
    assert picked["worker_id"] == picked_without["worker_id"]


def test_inbox_cursor_pages_past_limit(mock_hub: TestClient, hub_clock: Clock):
    clock = hub_clock
    bridge, disp = _coordinator(mock_hub, clock)
    sender = _client(mock_hub, "fusion-worker-wolf")
    for i in range(230):
        env = wrap_fusion_payload(
            message_id=f"hb-bulk-{i}",
            sender="fusion-worker-wolf",
            recipient="fusion-node1",
            payload={"kind": "fusion.worker.heartbeat", "worker_id": "fusion-worker-wolf", "capabilities": advertise_capabilities("fusion-worker-wolf")},
            msg_type="STATUS",
            status="OPEN",
            fusion_kind="fusion.worker.heartbeat",
        )
        sender.post_message(env)
        clock.advance(0.002)
    _send_request(mock_hub, _request("page"), "task-disp-page")
    events = bridge.poll_once()
    assert any(e.get("event") == "DISPATCHED" for e in events)


def test_dispatch_state_survives_restart(mock_hub: TestClient, hub_clock: Clock, tmp_path):
    clock = hub_clock
    path = tmp_path / "state.json"
    bridge = HubBridge(_client(mock_hub, "fusion-node1"), dedupe=DedupeStore(), jobs=JobStore())
    disp = Dispatcher(bridge, state=DispatchState(path), clock=clock)
    bridge.dispatcher = disp
    wolf = _worker(mock_hub, "fusion-worker-wolf")
    wolf.heartbeat()
    _send_request(mock_hub, _request("r"), "task-disp-r")
    bridge.poll_once()
    wolf.poll_once()

    bridge2 = HubBridge(_client(mock_hub, "fusion-node1"), dedupe=DedupeStore(), jobs=JobStore())
    disp2 = Dispatcher(bridge2, state=DispatchState(path), clock=clock)
    bridge2.dispatcher = disp2
    events = bridge2.poll_once()
    assert any(e.get("event") == "DELIVERED" for e in events)
    assert len(_results_to(mock_hub, "chatgpt-requester")) == 1
    saved = json.loads(path.read_text())
    assert "fusion-worker-wolf" in saved["workers"]
