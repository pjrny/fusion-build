from fusion_build.control import handle_control_request
from fusion_build.hub import DedupeStore


def test_unknown_family_is_rejected_not_raised():
    req = {
        "request_type": "run_composite",
        "request_id": "req-bad-family",
        "requester": "chatgpt-requester",
        "family": "A01_tokamak",
        "parameters": {"tier": 0},
        "idempotency_key": "idem-bad-family",
    }
    store = DedupeStore()
    resp = handle_control_request(req, dedupe=store)
    assert resp["status"] == "REJECTED"
    assert resp["error"] == "UNKNOWN_FAMILY"
    assert "tokamak" in resp["known_families"]
    replay = handle_control_request(req, dedupe=store)
    assert replay["status"] == "REJECTED" and replay["replay"] is True
