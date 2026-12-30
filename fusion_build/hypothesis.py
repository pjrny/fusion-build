"""Co-Scientist hypothesis intake. Storage stub only; never a run result."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fusion_build.schema import SchemaError, validate

REPO_ROOT = Path(__file__).resolve().parent.parent


class HypothesisError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def validate_hypothesis_record(record: Dict[str, Any]) -> None:
    schema = json.loads((REPO_ROOT / "schemas" / "hypothesis_record.schema.json").read_text(encoding="utf-8"))
    try:
        validate(record, schema)
    except SchemaError as exc:
        raise HypothesisError(str(exc)) from exc
    if record.get("auto_promote") is not False:
        raise HypothesisError("auto_promote must be false")
    if record.get("evidence_label") != "SPECULATIVE":
        raise HypothesisError("hypothesis evidence_label must stay SPECULATIVE")
    if record.get("calibration_status") != "UNVALIDATED":
        raise HypothesisError("hypothesis calibration_status must stay UNVALIDATED")


class HypothesisStore:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path is not None else None
        self._data: Dict[str, Dict[str, Any]] = {}
        if self.path and self.path.exists():
            self._data = json.loads(self.path.read_text(encoding="utf-8"))

    def _flush(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self._data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def get(self, hypothesis_id: str) -> Optional[Dict[str, Any]]:
        record = self._data.get(hypothesis_id)
        return dict(record) if record is not None else None

    def put(self, record: Dict[str, Any]) -> Dict[str, Any]:
        validate_hypothesis_record(record)
        self._data[record["hypothesis_id"]] = dict(record)
        self._flush()
        return dict(record)

    def list(self) -> Dict[str, Dict[str, Any]]:
        return {key: dict(value) for key, value in self._data.items()}


_DEFAULT_STORE: Optional[HypothesisStore] = None


def default_hypothesis_store() -> HypothesisStore:
    global _DEFAULT_STORE
    if _DEFAULT_STORE is None:
        _DEFAULT_STORE = HypothesisStore()
    return _DEFAULT_STORE


def reset_default_hypothesis_store() -> HypothesisStore:
    global _DEFAULT_STORE
    _DEFAULT_STORE = HypothesisStore()
    return _DEFAULT_STORE


def store_hypothesis(
    request: Dict[str, Any],
    store: Optional[HypothesisStore] = None,
    *,
    created_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Persist an incoming hypothesis. Never runs a solver and never promotes."""
    hypothesis = request.get("hypothesis") or {}
    if not isinstance(hypothesis, dict):
        raise HypothesisError("hypothesis must be an object")
    title = hypothesis.get("title")
    claim = hypothesis.get("claim")
    if not title or not claim:
        raise HypothesisError("hypothesis.title and hypothesis.claim are required")
    record = {
        "hypothesis_id": request["request_id"],
        "request_id": request["request_id"],
        "requester": request["requester"],
        "title": title,
        "claim": claim,
        "family": hypothesis.get("family"),
        "notes": hypothesis.get("notes"),
        "evidence_label": "SPECULATIVE",
        "calibration_status": "UNVALIDATED",
        "auto_promote": False,
        "status": "STORED",
        "created_at": created_at or request.get("created_at") or _now(),
    }
    target = store or default_hypothesis_store()
    return target.put(record)
