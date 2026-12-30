"""Local hub request handling: validate, dedupe, ACK, result. No network."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from fusion_build.result import build_run_result
from fusion_build.schema import SchemaError, validate_run_request

BLIND_MARKERS = ("ddf-flywheel", "blind_test", "blind-test", "vault")


class HubError(ValueError):
    pass


def load_request(path: Path) -> Dict[str, Any]:
    with Path(path).open(encoding="utf-8") as fh:
        return json.load(fh)


def validate_request(request: Dict[str, Any]) -> None:
    try:
        validate_run_request(request)
    except SchemaError as exc:
        raise HubError(str(exc)) from exc
    blob = json.dumps(request).lower()
    for marker in BLIND_MARKERS:
        if marker in blob:
            raise HubError(f"REJECTED_BLIND_MARKER: {marker}")
    if "ai_energy_gain_credit" in request.get("parameters", {}):
        credit = request["parameters"]["ai_energy_gain_credit"]
        if str(credit) != "0":
            raise HubError("REJECTED_AI_ENERGY_CREDIT")


class DedupeStore:
    """In-memory / file-backed idempotency store for local runs."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path is not None else None
        self._data: Dict[str, Any] = {}
        if self.path and self.path.exists():
            self._data = json.loads(self.path.read_text(encoding="utf-8"))

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        return self._data.get(key)

    def put(self, key: str, record: Dict[str, Any]) -> None:
        self._data[key] = record
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self._data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def ack_envelope(request: Dict[str, Any], *, replay: bool = False) -> Dict[str, Any]:
    return {
        "kind": "fusion.job.ack",
        "request_id": request["request_id"],
        "idempotency_key": request["idempotency_key"],
        "correlation_id": request["request_id"],
        "from_agent": "fusion-node1",
        "status": "ACK_REPLAY" if replay else "ACK",
        "project": "general",
        "channel": "fusion-sim",
    }


def handle_request(
    request: Dict[str, Any],
    store: Optional[DedupeStore] = None,
    *,
    created_at: Optional[str] = None,
    code_commit: Optional[str] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    validate_request(request)
    store = store or DedupeStore()
    prior = store.get(request["idempotency_key"])
    if prior is not None:
        return prior["ack"], prior["result"], prior["hub_result"]

    result = build_run_result(
        family=request["family"],
        parameters=request.get("parameters") or {},
        run_id=request["request_id"],
        created_at=created_at or request.get("created_at"),
        code_commit=code_commit,
    )
    ack = ack_envelope(request, replay=False)
    from fusion_build.export import hub_envelope

    hub_result = hub_envelope(result)
    store.put(
        request["idempotency_key"],
        {"ack": ack, "result": result, "hub_result": hub_result, "request": request},
    )
    return ack, result, hub_result
