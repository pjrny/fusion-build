"""Control surface for 3rd brain, VoidCity, Cloudflare, and Co-Scientist."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from fusion_build.export import hub_envelope
from fusion_build.families import list_family_status
from fusion_build.hub import BLIND_MARKERS, DedupeStore, HubError, validate_request
from fusion_build.hypothesis import HypothesisStore, store_hypothesis
from fusion_build.jobs import JobStore, default_job_store
from fusion_build.result import build_run_result
from fusion_build.schema import SchemaError, validate

REPO_ROOT = Path(__file__).resolve().parent.parent

CONTROL_TYPES = (
    "run_composite",
    "get_result",
    "list_families",
    "sensitivity",
    "cancel",
    "submit_hypothesis",
)


class ControlError(ValueError):
    pass


from .registry import family_by_slug, load_families


def load_hub_request_schema() -> Dict[str, Any]:
    return json.loads((REPO_ROOT / "schemas" / "hub_request.schema.json").read_text(encoding="utf-8"))


def normalize_hub_request(request: Dict[str, Any]) -> Dict[str, Any]:
    """Accept legacy fusion_run_request documents as run_composite."""
    normalized = dict(request)
    if "request_type" not in normalized:
        if {"family", "parameters"} <= set(normalized):
            normalized["request_type"] = "run_composite"
        else:
            raise ControlError("missing request_type")
    return normalized


def validate_hub_request(request: Dict[str, Any]) -> Dict[str, Any]:
    normalized = normalize_hub_request(request)
    try:
        validate(normalized, load_hub_request_schema())
    except SchemaError as exc:
        raise ControlError(str(exc)) from exc
    blob = json.dumps(normalized).lower()
    for marker in BLIND_MARKERS:
        if marker in blob:
            raise ControlError(f"REJECTED_BLIND_MARKER: {marker}")
    request_type = normalized["request_type"]
    if request_type not in CONTROL_TYPES:
        raise ControlError(f"unknown request_type {request_type}")
    if request_type == "run_composite":
        if not normalized.get("family"):
            raise ControlError("run_composite requires family")
        if "parameters" not in normalized:
            normalized["parameters"] = {}
        try:
            validate_request(
                {
                    "request_id": normalized["request_id"],
                    "requester": normalized["requester"],
                    "family": normalized["family"],
                    "parameters": normalized.get("parameters") or {},
                    "idempotency_key": normalized["idempotency_key"],
                    **({"created_at": normalized["created_at"]} if normalized.get("created_at") else {}),
                }
            )
        except HubError as exc:
            raise ControlError(str(exc)) from exc
    if request_type in ("get_result", "sensitivity", "cancel") and not normalized.get("run_id"):
        raise ControlError(f"{request_type} requires run_id")
    if request_type == "submit_hypothesis" and not normalized.get("hypothesis"):
        raise ControlError("submit_hypothesis requires hypothesis")
    return normalized


def _sensitivity_payload(result: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "run_id": result["run_id"],
        "q_sci": result["q_sci"],
        "q_eng": result["q_eng"],
        "q_wall": result["q_wall"],
        "sensitivity": result["sensitivity"],
        "discrepancy_gains": result["discrepancy"]["gains"],
        "calibration_status": result["calibration_status"],
        "active_learning": result["active_learning"],
    }


def handle_control_request(
    request: Dict[str, Any],
    *,
    dedupe: Optional[DedupeStore] = None,
    jobs: Optional[JobStore] = None,
    hypotheses: Optional[HypothesisStore] = None,
    created_at: Optional[str] = None,
    code_commit: Optional[str] = None,
) -> Dict[str, Any]:
    normalized = validate_hub_request(request)
    store = dedupe or DedupeStore()
    job_store = jobs or default_job_store()
    prior = store.get(normalized["idempotency_key"])
    if prior is not None:
        replay = dict(prior["response"])
        replay["replay"] = True
        return replay

    request_type = normalized["request_type"]
    response: Dict[str, Any]
    if request_type == "run_composite":
        try:
            family_by_slug(normalized["family"])
        except KeyError:
            response = {
                "request_type": request_type,
                "status": "REJECTED",
                "replay": False,
                "error": "UNKNOWN_FAMILY",
                "reason": f"Unknown fusion family {normalized['family']!r}",
                "known_families": [p.slug for p in load_families()],
            }
            store.put(normalized["idempotency_key"], {"request": normalized, "response": response})
            return response
        result = build_run_result(
            family=normalized["family"],
            parameters=normalized.get("parameters") or {},
            run_id=normalized.get("run_id") or normalized["request_id"],
            created_at=created_at or normalized.get("created_at"),
            code_commit=code_commit,
        )
        job_store.put_result(result, request=normalized)
        response = {
            "request_type": request_type,
            "status": result["status"],
            "replay": False,
            "result": result,
            "hub_result": hub_envelope(result),
        }
    elif request_type == "get_result":
        job = job_store.get(normalized["run_id"])
        if job is None or job.get("result") is None:
            raise ControlError(f"Unknown run {normalized['run_id']}")
        result = job["result"]
        response = {
            "request_type": request_type,
            "status": result["status"],
            "replay": False,
            "result": result,
            "hub_result": hub_envelope(result),
        }
    elif request_type == "list_families":
        packs = list_family_status()
        response = {
            "request_type": request_type,
            "status": "OK",
            "replay": False,
            "count": len(packs),
            "families": [
                {
                    "slug": slug,
                    "id": pack["id"],
                    "name": pack["name"],
                    "maturity": pack["maturity"],
                    "enabled": pack["enabled"],
                    "status": pack["status"],
                    "tool_count": pack["tool_count"],
                }
                for slug, pack in packs.items()
            ],
        }
    elif request_type == "sensitivity":
        job = job_store.get(normalized["run_id"])
        if job is None or job.get("result") is None:
            raise ControlError(f"Unknown run {normalized['run_id']}")
        response = {
            "request_type": request_type,
            "status": "OK",
            "replay": False,
            **_sensitivity_payload(job["result"]),
        }
    elif request_type == "cancel":
        try:
            job = job_store.cancel(normalized["run_id"])
        except KeyError as exc:
            raise ControlError(str(exc)) from exc
        response = {
            "request_type": request_type,
            "status": job.get("cancel_status") or job["status"],
            "replay": False,
            "run_id": normalized["run_id"],
            "cancelled": bool(job.get("cancelled")),
        }
    elif request_type == "submit_hypothesis":
        record = store_hypothesis(normalized, hypotheses, created_at=created_at)
        response = {
            "request_type": request_type,
            "status": "STORED",
            "replay": False,
            "hypothesis": record,
            "auto_promote": False,
            "evidence_label": "SPECULATIVE",
            "calibration_status": "UNVALIDATED",
        }
    else:
        raise ControlError(f"unknown request_type {request_type}")

    store.put(normalized["idempotency_key"], {"request": normalized, "response": response})
    return response


def ack_for_control(request: Dict[str, Any], *, replay: bool = False) -> Dict[str, Any]:
    return {
        "kind": "fusion.job.ack",
        "request_id": request["request_id"],
        "idempotency_key": request["idempotency_key"],
        "correlation_id": request["request_id"],
        "from_agent": "fusion-node1",
        "status": "ACK_REPLAY" if replay else "ACK",
        "project": "general",
        "channel": "general",
        "request_type": request.get("request_type", "run_composite"),
    }


def handle_legacy_or_control(
    request: Dict[str, Any],
    store: Optional[DedupeStore] = None,
    **kwargs: Any,
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """Keep the P0 hub CLI contract while routing through the control surface."""
    response = handle_control_request(request, dedupe=store, **kwargs)
    ack = ack_for_control(normalize_hub_request(request), replay=bool(response.get("replay")))
    result = response.get("result") or {}
    hub_result = response.get("hub_result") or {
        "kind": "fusion.control.result",
        "request_type": response["request_type"],
        "payload": {k: v for k, v in response.items() if k != "result"},
    }
    return ack, result, hub_result
