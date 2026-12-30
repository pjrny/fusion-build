"""Typed Hybrid Agent Gateway client. Auth token comes from the environment."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Protocol

from fusion_build.hag import (
    AGENT_ID_ENV,
    BASE_URL_ENV,
    CHANNEL_ENV,
    DEFAULT_AGENT_ID,
    DEFAULT_CHANNEL,
    DEFAULT_HUB_BASE_URL,
    DEFAULT_PROJECT,
    TOKEN_ENV,
    HagError,
    reject_unsafe_payload,
    validate_hag_envelope,
)

Transport = Callable[[str, str, Dict[str, str], Optional[bytes]], "HubResponse"]


@dataclass
class HubResponse:
    status: int
    body: Dict[str, Any]


class HubClientError(RuntimeError):
    def __init__(self, status: int, error: str, body: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(f"{status} {error}")
        self.status = status
        self.error = error
        self.body = body or {}


class SupportsRequest(Protocol):
    def request(
        self, method: str, url: str, headers: Dict[str, str], body: Optional[bytes]
    ) -> HubResponse: ...


# Cloudflare rejects the default "Python-urllib" signature (error 1010), so send an explicit one.
DEFAULT_USER_AGENT = "fusion-build-hub-client/1.0 (+https://github.com/pjrny/fusion-build)"


def urllib_transport(method: str, url: str, headers: Dict[str, str], body: Optional[bytes]) -> HubResponse:
    merged = {"User-Agent": DEFAULT_USER_AGENT, "Accept": "application/json"}
    merged.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=merged, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            parsed = json.loads(raw) if raw else {}
            return HubResponse(status=resp.status, body=parsed if isinstance(parsed, dict) else {"data": parsed})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = {"error": raw}
        if not isinstance(parsed, dict):
            parsed = {"error": str(parsed)}
        return HubResponse(status=exc.code, body=parsed)


def make_testclient_transport(client: Any) -> Transport:
    """Adapt a FastAPI TestClient so tests never open a live socket."""

    def _call(method: str, url: str, headers: Dict[str, str], body: Optional[bytes]) -> HubResponse:
        parsed = urllib.parse.urlparse(url)
        path = parsed.path
        if parsed.query:
            path = f"{path}?{parsed.query}"
        response = client.request(method, path, headers=headers, content=body)
        try:
            payload = response.json()
        except ValueError:
            payload = {"error": response.text}
        if not isinstance(payload, dict):
            payload = {"data": payload}
        return HubResponse(status=response.status_code, body=payload)

    return _call


class HubClient:
    """Least-privilege HAG client for fusion-node1 or a Tailscale worker."""

    def __init__(
        self,
        *,
        token: Optional[str] = None,
        agent_id: Optional[str] = None,
        base_url: Optional[str] = None,
        channel: Optional[str] = None,
        project: str = DEFAULT_PROJECT,
        transport: Optional[Transport] = None,
    ) -> None:
        self.token = token if token is not None else os.environ.get(TOKEN_ENV, "")
        self.agent_id = agent_id or os.environ.get(AGENT_ID_ENV, DEFAULT_AGENT_ID)
        self.base_url = (base_url or os.environ.get(BASE_URL_ENV, DEFAULT_HUB_BASE_URL)).rstrip("/")
        self.channel = channel or os.environ.get(CHANNEL_ENV, DEFAULT_CHANNEL)
        self.project = project
        self.transport = transport or urllib_transport
        if not self.token:
            raise HubClientError(401, "MISSING_TOKEN")

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "X-Agent-Id": self.agent_id,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _request(
        self,
        method: str,
        path: str,
        *,
        query: Optional[Dict[str, str]] = None,
        payload: Optional[Dict[str, Any]] = None,
        auth: bool = True,
    ) -> HubResponse:
        url = f"{self.base_url}{path}"
        if query:
            url = f"{url}?{urllib.parse.urlencode(query)}"
        headers = self._headers() if auth else {"Accept": "application/json"}
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        return self.transport(method, url, headers, body)

    def _ok(self, response: HubResponse, expected: tuple[int, ...] = (200, 201)) -> Dict[str, Any]:
        if response.status not in expected:
            error = str(response.body.get("error") or response.body.get("detail") or "HUB_ERROR")
            raise HubClientError(response.status, error, response.body)
        return response.body

    def health(self) -> Dict[str, Any]:
        return self._ok(self._request("GET", "/health", auth=False))

    def agent_check(self) -> Dict[str, Any]:
        return self._ok(self._request("GET", "/v1/agent/check"))

    def inbox(
        self,
        *,
        project: Optional[str] = None,
        channel: Optional[str] = None,
        status: Optional[str] = None,
        since: Optional[str] = None,
        limit: int = 50,
    ) -> Dict[str, Any]:
        query: Dict[str, str] = {"limit": str(limit)}
        if project:
            query["project"] = project
        if channel:
            query["channel"] = channel
        if status:
            query["status"] = status
        if since:
            query["since"] = since
        return self._ok(self._request("GET", "/inbox", query=query))

    def get_message(self, message_id: str) -> Dict[str, Any]:
        return self._ok(self._request("GET", f"/messages/{urllib.parse.quote(message_id)}"))

    def post_message(self, envelope: Dict[str, Any]) -> Dict[str, Any]:
        try:
            validate_hag_envelope(envelope)
            reject_unsafe_payload(envelope)
        except HagError as exc:
            raise HubClientError(400, str(exc)) from exc
        if envelope.get("from") != self.agent_id:
            raise HubClientError(403, "FROM_MISMATCH")
        response = self._request("POST", "/messages", payload=envelope)
        if response.status in (200, 201):
            return response.body
        error = str(response.body.get("error") or "HUB_ERROR")
        raise HubClientError(response.status, error, response.body)
