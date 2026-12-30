"""In-process mock of Hybrid Agent Gateway v0.2.0. No live network.

Test tokens are fixtures only. They are not real hub credentials.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from fusion_build.hag import (
    BLIND_MARKERS,
    DEFAULT_CHANNEL,
    DEFAULT_PROJECT,
    HagError,
    references_blind_content,
    validate_hag_envelope,
)

# Fixture tokens for the mock hub only. Never use these against the live Worker.
MOCK_TOKENS = {
    "fusion-node1": "mock-token-fusion-node1",
    "voidcity-node1": "mock-token-voidcity-node1",
    "third-brain": "mock-token-third-brain",
    "oscar-human": "mock-token-oscar-human",
    "fusion-worker-wolf": "mock-token-fusion-worker-wolf",
    "fusion-worker-testival": "mock-token-fusion-worker-testival",
    "fusion-worker-testival-ubuntu": "mock-token-fusion-worker-testival-ubuntu",
    "fusion-worker-mac": "mock-token-fusion-worker-mac",
    "chatgpt-requester": "mock-token-chatgpt-requester",
}

GENERAL_CHANNELS = ("general", "fusion-sim")
BLIND_CHANNELS = ("ddf-flywheel",)


def _sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _agent_record(agent_id: str, *, channels: List[str], projects: List[str], send: bool = True) -> Dict[str, Any]:
    permissions = ["messages:read"]
    if send:
        permissions.append("messages:send")
    return {
        "agent_id": agent_id,
        "enabled": True,
        "token_sha256": _sha256_hex(MOCK_TOKENS[agent_id]),
        "role": agent_id,
        "allowed_projects": projects,
        "allowed_channels": channels,
        "permissions": permissions,
        "approvals": [],
    }


def default_registry() -> Dict[str, Dict[str, Any]]:
    general = {
        "projects": ["general"],
        "channels": list(GENERAL_CHANNELS),
    }
    registry = {
        "fusion-node1": _agent_record("fusion-node1", **general),
        "voidcity-node1": _agent_record("voidcity-node1", **general),
        "third-brain": _agent_record("third-brain", **general),
        "fusion-worker-wolf": _agent_record("fusion-worker-wolf", **general),
        "fusion-worker-testival": _agent_record("fusion-worker-testival", **general),
        "fusion-worker-testival-ubuntu": _agent_record("fusion-worker-testival-ubuntu", **general),
        "fusion-worker-mac": _agent_record("fusion-worker-mac", **general),
        "chatgpt-requester": _agent_record("chatgpt-requester", **general),
        "oscar-human": _agent_record(
            "oscar-human",
            projects=["general", "ddf-flywheel"],
            channels=list(GENERAL_CHANNELS) + list(BLIND_CHANNELS),
        ),
    }
    return registry


class MockHubState:
    def __init__(self) -> None:
        self.agents = default_registry()
        self.messages: Dict[str, Dict[str, Any]] = {}
        self.audit: List[Dict[str, Any]] = []

    def reset(self) -> None:
        self.agents = default_registry()
        self.messages = {}
        self.audit = []


def _json(body: Dict[str, Any], status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers={"cache-control": "no-store"})


def _extract_credentials(request: Request) -> tuple[Optional[str], Optional[str]]:
    auth = request.headers.get("authorization") or ""
    bearer = None
    if auth.lower().startswith("bearer "):
        bearer = auth.split(" ", 1)[1].strip() or None
    header_id = (request.headers.get("x-agent-id") or "").strip() or None
    if header_id:
        return header_id, bearer
    if bearer and "." in bearer:
        agent_id, token = bearer.split(".", 1)
        if agent_id and token:
            return agent_id, token
    return None, bearer


def _authenticate(state: MockHubState, request: Request) -> tuple[Optional[Dict[str, Any]], Optional[JSONResponse]]:
    agent_id, token = _extract_credentials(request)
    if not agent_id or not token:
        return None, _json({"ok": False, "error": "UNAUTHORIZED"}, 401)
    record = state.agents.get(agent_id)
    if record is None:
        return None, _json({"ok": False, "error": "UNAUTHORIZED"}, 401)
    presented = _sha256_hex(token)
    stored = record["token_sha256"]
    if not hmac.compare_digest(presented, stored):
        return None, _json({"ok": False, "error": "UNAUTHORIZED"}, 401)
    if record.get("enabled") is not True:
        return None, _json({"ok": False, "error": "AGENT_DISABLED"}, 403)
    return record, None


def _can_access(agent: Dict[str, Any], project: str, channel: str) -> bool:
    projects = agent.get("allowed_projects") or []
    channels = agent.get("allowed_channels") or []
    project_ok = "*" in projects or project in projects
    channel_ok = "*" in channels or channel in channels
    known = (project == "general" and channel in GENERAL_CHANNELS) or (
        project == "ddf-flywheel" and channel in BLIND_CHANNELS
    )
    return project_ok and channel_ok and known


def create_mock_hub(state: Optional[MockHubState] = None) -> FastAPI:
    hub_state = state or MockHubState()
    app = FastAPI(title="Mock Hybrid Agent Gateway", version="0.2.0")
    app.state.hub = hub_state

    @app.get("/health")
    def health() -> Dict[str, Any]:
        return {"ok": True, "service": "hybrid-agent-gateway", "version": "0.2.0", "mock": True}

    @app.get("/v1/agent/check")
    def agent_check(request: Request) -> JSONResponse:
        agent, error = _authenticate(hub_state, request)
        if error:
            return error
        assert agent is not None
        return _json(
            {
                "ok": True,
                "agent_id": agent["agent_id"],
                "role": agent["role"],
                "allowed_projects": agent["allowed_projects"],
                "allowed_channels": agent["allowed_channels"],
                "permissions": agent["permissions"],
                "approvals": agent["approvals"],
            }
        )

    @app.post("/messages")
    async def post_message(request: Request) -> JSONResponse:
        agent, error = _authenticate(hub_state, request)
        if error:
            return error
        assert agent is not None
        raw = await request.body()
        if len(raw) > 64 * 1024:
            return _json({"ok": False, "error": "PAYLOAD_TOO_LARGE"}, 413)
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            return _json({"ok": False, "error": "INVALID_JSON"}, 400)
        try:
            validate_hag_envelope(parsed)
        except HagError as exc:
            return _json({"ok": False, "error": "INVALID_ENVELOPE", "details": [str(exc)]}, 400)
        envelope = parsed
        if envelope["from"] != agent["agent_id"]:
            return _json({"ok": False, "error": "FROM_MISMATCH"}, 403)
        if "messages:send" not in agent["permissions"]:
            return _json({"ok": False, "error": "PERMISSION_DENIED"}, 403)
        if envelope["project"] == "ddf-flywheel" or envelope["channel"] in BLIND_CHANNELS:
            if not _can_access(agent, envelope["project"], envelope["channel"]):
                return _json({"ok": False, "error": "PROJECT_NOT_ALLOWED"}, 403)
        if not _can_access(agent, envelope["project"], envelope["channel"]):
            if envelope["project"] not in ("general", "ddf-flywheel"):
                return _json({"ok": False, "error": "PROJECT_NOT_ALLOWED"}, 403)
            return _json({"ok": False, "error": "CHANNEL_NOT_ALLOWED"}, 403)
        marker = references_blind_content(
            [envelope.get("body"), json.dumps(envelope.get("metadata") or {}), envelope.get("project"), envelope.get("channel")]
        )
        dest_blind = envelope["project"] == "ddf-flywheel"
        if not dest_blind and (envelope.get("blind") or marker):
            return _json({"ok": False, "error": "BLIND_CONTENT_IN_GENERAL_CHANNEL"}, 403)
        recipient = hub_state.agents.get(envelope["to"])
        if recipient is None or recipient.get("enabled") is not True:
            return _json({"ok": False, "error": "UNKNOWN_RECIPIENT"}, 400)
        if not _can_access(recipient, envelope["project"], envelope["channel"]):
            return _json({"ok": False, "error": "RECIPIENT_CANNOT_READ_CHANNEL"}, 403)
        if envelope["type"] == "ACK":
            original = hub_state.messages.get(envelope["ack_of"])
            if original is None:
                return _json({"ok": False, "error": "ACK_TARGET_NOT_FOUND"}, 404)
        existing = hub_state.messages.get(envelope["id"])
        if existing is not None:
            return _json(
                {
                    "ok": True,
                    "duplicate": True,
                    "mirrored": False,
                    "id": envelope["id"],
                    "existing_via": existing.get("via", "cloudflare"),
                },
                200,
            )
        stored = dict(envelope)
        stored["created_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        hub_state.messages[envelope["id"]] = stored
        if envelope["type"] == "ACK":
            original = hub_state.messages.get(envelope["ack_of"])
            if original and original.get("status") == "NEEDS_ACK":
                original["status"] = "ACKNOWLEDGED"
        return _json({"ok": True, "duplicate": False, "message": stored}, 201)

    @app.get("/inbox")
    def inbox(request: Request) -> JSONResponse:
        agent, error = _authenticate(hub_state, request)
        if error:
            return error
        assert agent is not None
        if "messages:read" not in agent["permissions"]:
            return _json({"ok": False, "error": "PERMISSION_DENIED"}, 403)
        params = request.query_params
        project = params.get("project")
        channel = params.get("channel")
        status = params.get("status")
        since = params.get("since")
        limit_raw = params.get("limit")
        if project and project not in (agent.get("allowed_projects") or []) and "*" not in (agent.get("allowed_projects") or []):
            return _json({"ok": False, "error": "PROJECT_NOT_ALLOWED"}, 403)
        limit = 50
        if limit_raw is not None:
            try:
                limit = min(max(int(limit_raw), 1), 200)
            except ValueError:
                return _json({"ok": False, "error": "INVALID_LIMIT"}, 400)
        visible = []
        for message in hub_state.messages.values():
            if not _can_access(agent, message["project"], message["channel"]):
                continue
            addressed = message["to"] == agent["agent_id"]
            readable_channel = _can_access(agent, message["project"], message["channel"])
            if not (addressed or readable_channel):
                continue
            if project and message["project"] != project:
                continue
            if channel and message["channel"] != channel:
                continue
            if status and message["status"] != status:
                continue
            if since and message.get("created_at", "") <= since:
                continue
            visible.append(message)
        visible.sort(key=lambda row: (row.get("created_at", ""), row["id"]))
        visible = visible[:limit]
        return _json({"ok": True, "agent": agent["agent_id"], "count": len(visible), "messages": visible})

    @app.get("/messages/{message_id}")
    def get_message(message_id: str, request: Request) -> JSONResponse:
        agent, error = _authenticate(hub_state, request)
        if error:
            return error
        assert agent is not None
        row = hub_state.messages.get(message_id)
        if row is None or not _can_access(agent, row["project"], row["channel"]):
            return _json({"ok": False, "error": "NOT_FOUND"}, 404)
        return _json({"ok": True, "message": row})

    return app


def main() -> None:
    """Local mock hub for operator dry-runs. Binds loopback only."""
    import uvicorn

    uvicorn.run(create_mock_hub(), host="127.0.0.1", port=8791, reload=False)


# Imported by tests that want the marker list without constructing the app.
__all__ = [
    "MOCK_TOKENS",
    "MockHubState",
    "create_mock_hub",
    "BLIND_MARKERS",
    "DEFAULT_CHANNEL",
    "DEFAULT_PROJECT",
    "main",
]
