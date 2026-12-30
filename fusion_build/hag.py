"""Hybrid Agent Gateway v0.2.0 envelope helpers.

Live HAG (pjrny/hybrid-agent-gateway @ bada1f10) validates
config/message-envelope.schema.json. Fusion payloads travel as JSON strings
inside `body`, matching the VoidCity PR #6 wrapping pattern. This module
does not call the hub.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

HAG_VERSION = "0.2.0"
DEFAULT_HUB_BASE_URL = "https://hybrid-agent-gateway.message-0ad.workers.dev"
DEFAULT_AGENT_ID = "fusion-node1"
DEFAULT_PROJECT = "general"
DEFAULT_CHANNEL = "general"
TOKEN_ENV = "FUSION_HUB_AGENT_TOKEN"
AGENT_ID_ENV = "FUSION_HUB_AGENT_ID"
BASE_URL_ENV = "FUSION_HUB_BASE_URL"
CHANNEL_ENV = "FUSION_HUB_CHANNEL"

MESSAGE_TYPES = ("PING", "ACK", "TASK", "MESSAGE", "STATUS", "APPROVAL_REQUEST", "APPROVAL_DECISION")
MESSAGE_STATUSES = ("NEEDS_ACK", "ACKNOWLEDGED", "OPEN", "IN_PROGRESS", "DONE", "REJECTED")
VIA_VALUES = ("cloudflare", "github-backup")

ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
AGENT_RE = re.compile(r"^[a-z0-9-]{1,64}$")
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,9})?(Z|[+-]\d{2}:\d{2})$")

BLIND_MARKERS = (
    "ddf-flywheel",
    "blind_test",
    "blind-test",
    "vault",
    "projects/ddf-flywheel",
)
CREDENTIAL_PATTERNS = (
    re.compile(r"(?i)(api[_-]?key|secret|password|private[_-]?key)\s*[:=]\s*\S+"),
    re.compile(r"(?i)bearer\s+[a-z0-9._\-]{16,}"),
)

MAX_BODY_CHARS = 16384
MAX_METADATA_CHARS = 8192


class HagError(ValueError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sanitize_id(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._:-]", "-", value)
    if not cleaned or not cleaned[0].isalnum():
        cleaned = "m" + cleaned
    return cleaned[:128]


def references_blind_content(parts: Iterable[Optional[str]]) -> Optional[str]:
    for part in parts:
        if not part:
            continue
        text = part.lower()
        for marker in BLIND_MARKERS:
            pattern = rf"(^|[^a-z0-9]){re.escape(marker)}([^a-z0-9]|$)"
            if re.search(pattern, text):
                return marker
    return None


def references_credential_pattern(parts: Iterable[Optional[str]]) -> bool:
    for part in parts:
        if not part:
            continue
        for pattern in CREDENTIAL_PATTERNS:
            if pattern.search(part):
                return True
    return False


def validate_hag_envelope(envelope: Dict[str, Any]) -> None:
    if not isinstance(envelope, dict):
        raise HagError("envelope must be an object")
    for field, regex in (
        ("id", ID_RE),
        ("from", AGENT_RE),
        ("to", AGENT_RE),
        ("project", AGENT_RE),
        ("channel", AGENT_RE),
    ):
        value = envelope.get(field)
        if not isinstance(value, str) or regex.search(value) is None:
            raise HagError(f"{field} is required and must match {regex.pattern}")
    if envelope.get("type") not in MESSAGE_TYPES:
        raise HagError(f"type must be one of {MESSAGE_TYPES}")
    if envelope.get("status") not in MESSAGE_STATUSES:
        raise HagError(f"status must be one of {MESSAGE_STATUSES}")
    body = envelope.get("body")
    if not isinstance(body, str):
        raise HagError("body is required and must be a string")
    if len(body) > MAX_BODY_CHARS:
        raise HagError("body exceeds 16384 characters")
    ts = envelope.get("ts")
    if not isinstance(ts, str) or TS_RE.search(ts) is None:
        raise HagError("ts is required and must be an ISO-8601 timestamp with timezone")
    if envelope.get("type") == "ACK":
        ack_of = envelope.get("ack_of")
        if not isinstance(ack_of, str) or ID_RE.search(ack_of) is None:
            raise HagError("ack_of is required when type is ACK")
        if ack_of == envelope["id"]:
            raise HagError("ack_of must not equal id")
    via = envelope.get("via", "cloudflare")
    if via not in VIA_VALUES:
        raise HagError("via must be cloudflare or github-backup")
    metadata = envelope.get("metadata")
    if metadata is not None:
        if not isinstance(metadata, dict):
            raise HagError("metadata must be an object")
        if len(json.dumps(metadata, separators=(",", ":"))) > MAX_METADATA_CHARS:
            raise HagError("metadata exceeds 8192 characters")


def reject_unsafe_payload(envelope: Dict[str, Any]) -> None:
    """Client-side redlines: no blind markers or credential values on the hub."""
    metadata = envelope.get("metadata")
    parts = [
        envelope.get("body"),
        json.dumps(metadata) if metadata else None,
        envelope.get("project"),
        envelope.get("channel"),
    ]
    marker = references_blind_content(parts)
    if marker and envelope.get("project") != "ddf-flywheel":
        raise HagError(f"REJECTED_BLIND_MARKER: {marker}")
    if references_credential_pattern(parts[:2]):
        raise HagError("REJECTED_CREDENTIAL_PATTERN")


def hag_envelope(
    *,
    message_id: str,
    sender: str,
    recipient: str,
    body: str,
    msg_type: str = "TASK",
    status: str = "NEEDS_ACK",
    project: str = DEFAULT_PROJECT,
    channel: str = DEFAULT_CHANNEL,
    ts: Optional[str] = None,
    ack_of: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    links: Optional[List[str]] = None,
    folders: Optional[List[str]] = None,
) -> Dict[str, Any]:
    envelope: Dict[str, Any] = {
        "id": sanitize_id(message_id),
        "from": sender,
        "to": recipient,
        "project": project,
        "channel": channel,
        "type": msg_type,
        "status": status,
        "body": body,
        "ts": ts or utc_now(),
        "links": links or [],
        "folders": folders or [],
        "via": "cloudflare",
        "blind": False,
    }
    if ack_of is not None:
        envelope["ack_of"] = sanitize_id(ack_of)
    if metadata is not None:
        envelope["metadata"] = metadata
    validate_hag_envelope(envelope)
    reject_unsafe_payload(envelope)
    return envelope


def wrap_fusion_payload(
    *,
    message_id: str,
    sender: str,
    recipient: str,
    payload: Dict[str, Any],
    msg_type: str,
    status: str,
    fusion_kind: str,
    project: str = DEFAULT_PROJECT,
    channel: str = DEFAULT_CHANNEL,
    ts: Optional[str] = None,
    ack_of: Optional[str] = None,
    extra_metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    metadata = {
        "fusion_kind": fusion_kind,
        "idempotency_key": payload.get("idempotency_key"),
        "correlation_id": payload.get("correlation_id") or payload.get("request_id") or payload.get("run_id"),
    }
    if extra_metadata:
        metadata.update(extra_metadata)
    metadata = {k: v for k, v in metadata.items() if v is not None}
    return hag_envelope(
        message_id=message_id,
        sender=sender,
        recipient=recipient,
        body=body,
        msg_type=msg_type,
        status=status,
        project=project,
        channel=channel,
        ts=ts,
        ack_of=ack_of,
        metadata=metadata,
    )


def parse_fusion_body(envelope: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    body = envelope.get("body")
    if not isinstance(body, str) or not body.strip():
        return None
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        return None
    if isinstance(parsed, dict):
        return parsed
    return None
