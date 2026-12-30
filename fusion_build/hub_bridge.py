"""Fusion-side hub bridge: poll or receive, validate, dedupe, run, post result.

Default transport talks to the live HAG URL only when an operator sets
FUSION_HUB_AGENT_TOKEN. Tests inject a mock transport and never call the
live Worker.
"""

from __future__ import annotations

import argparse
import os
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from fusion_build.control import ControlError, ack_for_control, handle_control_request, validate_hub_request
from fusion_build.export import hub_envelope
from fusion_build.hag import (
    DEFAULT_AGENT_ID,
    parse_fusion_body,
    sanitize_id,
    utc_now,
    wrap_fusion_payload,
)
from fusion_build.hub import DedupeStore
from fusion_build.hub_client import HubClient, HubClientError
from fusion_build.hypothesis import HypothesisStore
from fusion_build.jobs import JobStore

DEFAULT_STORE = Path(".fusion_build_hub_bridge.json")
DEFAULT_DISPATCH_STATE = Path(".fusion_build_dispatch_state.json")
DISPATCH_STATE_ENV = "FUSION_DISPATCH_STATE"


class HubBridge:
    def __init__(
        self,
        client: HubClient,
        *,
        dedupe: Optional[DedupeStore] = None,
        jobs: Optional[JobStore] = None,
        hypotheses: Optional[HypothesisStore] = None,
        reply_channel: Optional[str] = None,
        dispatch: Optional[bool] = None,
        dispatcher: Optional[Any] = None,
    ) -> None:
        self.client = client
        self.dedupe = dedupe or DedupeStore()
        self.jobs = jobs or JobStore()
        self.hypotheses = hypotheses or HypothesisStore()
        self.reply_channel = reply_channel or client.channel
        # Dispatch to live workers is on by default; with no live worker the job runs
        # locally here, so behaviour without workers is unchanged. FUSION_DISPATCH=0 turns it off.
        from fusion_build.dispatch import DISPATCH_ENV, env_flag

        self.dispatch_enabled = env_flag(DISPATCH_ENV, True) if dispatch is None else dispatch
        self.dispatcher = dispatcher

    def receive(self, envelope: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Handle one already-fetched HAG envelope. Returns the posted result body."""
        if envelope.get("to") not in (self.client.agent_id, None) and envelope.get("to") != self.client.agent_id:
            return None
        if envelope.get("type") in ("ACK", "STATUS") and envelope.get("from") == self.client.agent_id:
            return None
        payload = parse_fusion_body(envelope)
        if payload is None:
            return None
        if "request_id" not in payload and "idempotency_key" not in payload:
            return None
        return self._process_payload(payload, envelope)

    def poll_once(self, *, limit: int = 50) -> List[Dict[str, Any]]:
        if self.dispatch_enabled:
            return self._poll_dispatch()
        inbox = self.client.inbox(project=self.client.project, channel=self.client.channel, limit=limit)
        handled = []
        for message in inbox.get("messages") or []:
            if message.get("to") != self.client.agent_id:
                continue
            if message.get("type") not in ("TASK", "MESSAGE"):
                continue
            result = self.receive(message)
            if result is not None:
                handled.append(result)
        return handled

    def _poll_dispatch(self) -> List[Dict[str, Any]]:
        if self.dispatcher is None:
            from fusion_build.dispatch import Dispatcher, DispatchState

            # In-memory unless the operator names a state file (the CLI does).
            state_path = os.environ.get(DISPATCH_STATE_ENV)
            self.dispatcher = Dispatcher(self, state=DispatchState(Path(state_path) if state_path else None))
        events = self.dispatcher.poll_once()
        handled: List[Dict[str, Any]] = []
        for ev in events:
            if ev.get("event") == "LOCAL_FALLBACK" and isinstance(ev.get("handled"), dict):
                handled.append(ev["handled"])
            elif "response" in ev and "posted" in ev:
                handled.append(ev)  # local path (control requests, rejections, replays)
            else:
                handled.append(ev)
        return handled

    def _process_payload(
        self,
        payload: Dict[str, Any],
        envelope: Dict[str, Any],
        *,
        provenance: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        try:
            request = validate_hub_request(payload)
        except ControlError as exc:
            return self._post_rejection(envelope, payload, str(exc))

        prior = self.dedupe.get(request["idempotency_key"])
        replay = prior is not None
        ack = ack_for_control(request, replay=replay)
        self._post_ack(envelope, ack)

        try:
            response = handle_control_request(
                request,
                dedupe=self.dedupe,
                jobs=self.jobs,
                hypotheses=self.hypotheses,
            )
        except ControlError as exc:
            return self._post_rejection(envelope, request, str(exc))
        except Exception as exc:  # never crash the poll loop on one bad request
            return self._post_rejection(envelope, request, f"INTERNAL_ERROR: {type(exc).__name__}: {exc}")

        posted = self._post_result(envelope, request, response, provenance=provenance)
        return {"ack": ack, "response": response, "posted": posted, "replay": replay}

    def _post_ack(self, original: Dict[str, Any], ack: Dict[str, Any]) -> Dict[str, Any]:
        hag_ack = wrap_fusion_payload(
            message_id=sanitize_id(f"ack-{original['id']}"),
            sender=self.client.agent_id,
            recipient=original["from"],
            payload=ack,
            msg_type="ACK",
            status="ACKNOWLEDGED",
            fusion_kind="fusion.job.ack",
            project=original.get("project", self.client.project),
            channel=original.get("channel", self.reply_channel),
            ack_of=original["id"],
            ts=utc_now(),
        )
        try:
            return self.client.post_message(hag_ack)
        except HubClientError as exc:
            if exc.status == 200 or "duplicate" in str(exc.body).lower():
                return exc.body
            raise

    def _post_result(
        self,
        original: Dict[str, Any],
        request: Dict[str, Any],
        response: Dict[str, Any],
        *,
        provenance: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if response.get("hub_result"):
            export_envelope = response["hub_result"]
        elif response.get("result"):
            export_envelope = hub_envelope(response["result"])
        else:
            export_envelope = {
                "message_id": f"msg-{request['request_id']}",
                "idempotency_key": request["idempotency_key"],
                "correlation_id": request["request_id"],
                "kind": "fusion.control.result",
                "project": "general",
                "channel": "fusion-sim",
                "from_agent": DEFAULT_AGENT_ID,
                "payload": {
                    "request_type": response["request_type"],
                    "status": response.get("status"),
                    "replay": response.get("replay", False),
                },
            }
        # Keep the export-layer envelope intact; wrap it for live HAG.
        wrapped_payload = dict(export_envelope)
        wrapped_payload["idempotency_key"] = request["idempotency_key"]
        wrapped_payload["correlation_id"] = request["request_id"]
        wrapped_payload["control"] = {
            "request_type": response["request_type"],
            "status": response.get("status"),
            "replay": response.get("replay", False),
        }
        if provenance is not None:
            wrapped_payload["dispatch"] = provenance
        if response["request_type"] == "submit_hypothesis":
            wrapped_payload["kind"] = "fusion.hypothesis.stored"
            wrapped_payload["payload"] = {
                "hypothesis_id": response["hypothesis"]["hypothesis_id"],
                "evidence_label": "SPECULATIVE",
                "calibration_status": "UNVALIDATED",
                "auto_promote": False,
                "status": "STORED",
            }
        hag_result = wrap_fusion_payload(
            message_id=sanitize_id(f"res-{request['request_id']}-{request['idempotency_key']}"),
            sender=self.client.agent_id,
            recipient=original["from"],
            payload=wrapped_payload,
            msg_type="STATUS",
            status="DONE",
            fusion_kind=str(wrapped_payload.get("kind") or "fusion.job.result"),
            project=original.get("project", self.client.project),
            channel=original.get("channel", self.reply_channel),
            ts=utc_now(),
        )
        return self.client.post_message(hag_result)

    def _post_rejection(self, original: Dict[str, Any], payload: Dict[str, Any], reason: str) -> Dict[str, Any]:
        rejection = {
            "kind": "fusion.job.result",
            "status": "REJECTED",
            "reason": reason,
            "idempotency_key": payload.get("idempotency_key"),
            "correlation_id": payload.get("request_id"),
            "from_agent": self.client.agent_id,
        }
        hag_result = wrap_fusion_payload(
            message_id=sanitize_id(f"rej-{original['id']}"),
            sender=self.client.agent_id,
            recipient=original["from"],
            payload=rejection,
            msg_type="STATUS",
            status="REJECTED",
            fusion_kind="fusion.job.result",
            project=original.get("project", self.client.project),
            channel=original.get("channel", self.reply_channel),
            ts=utc_now(),
        )
        posted = self.client.post_message(hag_result)
        return {"ack": None, "response": rejection, "posted": posted, "replay": False}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Poll the hybrid hub for fusion requests")
    parser.add_argument("--once", action="store_true", help="Poll once and exit")
    parser.add_argument("--store", default=str(DEFAULT_STORE), help="Local idempotency store")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--dispatch-state", default=str(DEFAULT_DISPATCH_STATE), help="Worker registry and dispatch ledger")
    parser.add_argument("--no-dispatch", action="store_true", help="Run every job locally (ignore workers)")
    parser.add_argument(
        "--no-local-fallback",
        action="store_true",
        help="Do not run jobs locally when no worker is alive; leave them waiting",
    )
    parser.add_argument("--workers", action="store_true", help="Print the worker registry and exit")
    parser.add_argument("--loop", action="store_true", help="Keep polling (outbound only)")
    parser.add_argument("--interval", type=float, default=15.0, help="Seconds between polls in --loop")
    return parser


def _poll(args: argparse.Namespace) -> Dict[str, Any]:
    from fusion_build.dispatch import Dispatcher, DispatchState

    client = HubClient()
    bridge = HubBridge(client, dedupe=DedupeStore(Path(args.store)), dispatch=False if args.no_dispatch else None)
    if bridge.dispatch_enabled:
        bridge.dispatcher = Dispatcher(
            bridge,
            state=DispatchState(Path(args.dispatch_state) if args.dispatch_state else None),
            local_fallback=False if args.no_local_fallback else None,
        )
    if args.workers:
        if bridge.dispatcher is None:
            return {"dispatch": "disabled"}
        bridge.dispatcher.poll_once()
        return {"workers": bridge.dispatcher.registry_view()}
    handled = bridge.poll_once(limit=args.limit)
    out: Dict[str, Any] = {"handled": len(handled), "results": handled}
    if bridge.dispatcher is not None:
        out["workers"] = bridge.dispatcher.registry_view()
    return out


def main(argv: Optional[list[str]] = None) -> int:
    import time

    parser = build_parser()
    args = parser.parse_args(argv)
    while True:
        try:
            payload = _poll(args)
            print(json.dumps(payload, indent=2, sort_keys=True, default=str))
        except (HubClientError, ControlError, OSError) as exc:
            print(json.dumps({"status": "REJECTED", "reason": str(exc)}), file=sys.stderr)
            if not args.loop:
                return 2
        except Exception as exc:  # the loop must survive unexpected errors
            print(json.dumps({"status": "ERROR", "reason": f"{type(exc).__name__}: {exc}"}), file=sys.stderr)
            if not args.loop:
                return 2
        if not args.loop:
            break
        time.sleep(max(args.interval, 1.0))
    if not args.once:
        print(
            json.dumps(
                {
                    "note": "Pass --once for a single poll or --loop to keep polling. Polling is outbound-only.",
                }
            ),
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
