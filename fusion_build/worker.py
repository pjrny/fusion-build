"""Outbound-polling Tailscale worker. No inbound ports.

Workers on Wolf, TESTIVAL Windows, and testival-ubuntu poll the hub,
advertise capabilities, honor leases/timeouts, and post results back.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from fusion_build.control import ControlError, handle_control_request, validate_hub_request
from fusion_build.families import list_family_status
from fusion_build.hag import parse_fusion_body, sanitize_id, utc_now, wrap_fusion_payload
from fusion_build.hub import DedupeStore
from fusion_build.hub_client import HubClient, HubClientError
from fusion_build.jobs import DEFAULT_LEASE_SECONDS, JobStore

WORKER_MACHINES = {
    "fusion-worker-wolf": {"machine": "Wolf laptop", "os": "windows"},
    "fusion-worker-testival": {"machine": "TESTIVAL Windows PC", "os": "windows"},
    "fusion-worker-testival-ubuntu": {"machine": "testival-ubuntu Linux SSD boot", "os": "linux"},
}

DEFAULT_STORE = Path(".fusion_build_worker_store.json")
DEFAULT_JOBS = Path(".fusion_build_worker_jobs.json")


def advertise_capabilities(worker_id: str) -> Dict[str, Any]:
    packs = list_family_status()
    runnable = [slug for slug, pack in packs.items() if pack.get("enabled")]
    return {
        "worker_id": worker_id,
        "machine": (WORKER_MACHINES.get(worker_id) or {}).get("machine", worker_id),
        "os": (WORKER_MACHINES.get(worker_id) or {}).get("os", platform.system().lower()),
        "families": runnable,
        "tiers": ["tier0"],
        "packs": runnable,
        "disabled_families": [slug for slug, pack in packs.items() if not pack.get("enabled")],
        "inbound_ports_required": False,
        "workbench_port": 8790,
        "max_concurrent": 1,
        "lease_seconds": DEFAULT_LEASE_SECONDS,
    }


class FusionWorker:
    def __init__(
        self,
        client: HubClient,
        *,
        worker_id: Optional[str] = None,
        jobs: Optional[JobStore] = None,
        dedupe: Optional[DedupeStore] = None,
        lease_seconds: int = DEFAULT_LEASE_SECONDS,
        coordinator: str = "fusion-node1",
    ) -> None:
        self.client = client
        self.worker_id = worker_id or client.agent_id
        self.jobs = jobs or JobStore()
        self.dedupe = dedupe or DedupeStore()
        self.lease_seconds = lease_seconds
        self.coordinator = coordinator

    def heartbeat(self) -> Dict[str, Any]:
        capabilities = advertise_capabilities(self.worker_id)
        payload = {
            "kind": "fusion.worker.heartbeat",
            "worker_id": self.worker_id,
            "ts": utc_now(),
            "capabilities": capabilities,
        }
        stamp = utc_now().replace(":", "").replace("-", "")
        envelope = wrap_fusion_payload(
            message_id=sanitize_id(f"hb-{self.worker_id}-{stamp}-{id(payload) % 100000}"),
            sender=self.client.agent_id,
            recipient=self.coordinator,
            payload=payload,
            msg_type="STATUS",
            status="OPEN",
            fusion_kind="fusion.worker.heartbeat",
            project=self.client.project,
            channel=self.client.channel,
        )
        posted = self.client.post_message(envelope)
        return {"capabilities": capabilities, "posted": posted}

    def poll_once(self, *, limit: int = 50) -> List[Dict[str, Any]]:
        self.heartbeat()
        inbox = self.client.inbox(project=self.client.project, channel=self.client.channel, limit=limit)
        handled = []
        for message in inbox.get("messages") or []:
            if message.get("to") != self.client.agent_id:
                continue
            if message.get("type") != "TASK":
                continue
            handled.append(self.run_task(message))
        return handled

    def run_task(self, envelope: Dict[str, Any]) -> Dict[str, Any]:
        payload = parse_fusion_body(envelope) or {}
        try:
            request = validate_hub_request(payload)
        except ControlError as exc:
            return self._reject(envelope, payload, str(exc))

        capabilities = advertise_capabilities(self.worker_id)
        family = request.get("family")
        if request["request_type"] == "run_composite" and family not in capabilities["families"]:
            return self._reject(envelope, request, f"WORKER_CANNOT_RUN_FAMILY: {family}")

        run_id = request.get("run_id") or request["request_id"]
        prior = self.dedupe.get(request["idempotency_key"])
        if prior is not None:
            posted = self._post_result(envelope, request, prior["response"], replay=True)
            return {"replay": True, "response": prior["response"], "posted": posted}

        if self.jobs.get(run_id) is None:
            self.jobs.mark_queued(run_id, request)
        job = self.jobs.get(run_id) or {}
        if job.get("cancelled"):
            return self._reject(envelope, request, "CANCELLED")

        try:
            self.jobs.acquire_lease(run_id, self.worker_id, lease_seconds=self.lease_seconds)
        except RuntimeError as exc:
            if str(exc) == "LEASE_HELD":
                return {"status": "LEASE_HELD", "run_id": run_id}
            if str(exc) == "CANCELLED":
                return self._reject(envelope, request, "CANCELLED")
            raise

        self._ack(envelope)
        if self.jobs.get(run_id) and self.jobs.get(run_id).get("cancelled"):
            return self._reject(envelope, request, "CANCELLED")

        try:
            response = handle_control_request(request, dedupe=self.dedupe, jobs=self.jobs)
        except ControlError as exc:
            return self._reject(envelope, request, str(exc))

        if response.get("result"):
            self.jobs.put_result(response["result"], request=request)
        posted = self._post_result(envelope, request, response, replay=bool(response.get("replay")))
        return {"replay": bool(response.get("replay")), "response": response, "posted": posted}

    def retry_expired(self, run_id: str, envelope: Dict[str, Any]) -> Dict[str, Any]:
        """Safe retry: expired leases may be reclaimed; committed keys replay."""
        if not self.jobs.lease_expired(run_id):
            return {"status": "LEASE_ACTIVE", "run_id": run_id}
        return self.run_task(envelope)

    def _ack(self, original: Dict[str, Any]) -> Dict[str, Any]:
        ack = {
            "kind": "fusion.job.ack",
            "from_agent": self.worker_id,
            "request_message_id": original["id"],
            "correlation_id": original["id"],
            "status": "ACK",
        }
        hag_ack = wrap_fusion_payload(
            message_id=sanitize_id(f"wack-{original['id']}"),
            sender=self.client.agent_id,
            recipient=original["from"],
            payload=ack,
            msg_type="ACK",
            status="ACKNOWLEDGED",
            fusion_kind="fusion.job.ack",
            project=original.get("project", self.client.project),
            channel=original.get("channel", self.client.channel),
            ack_of=original["id"],
        )
        return self.client.post_message(hag_ack)

    def _post_result(
        self,
        original: Dict[str, Any],
        request: Dict[str, Any],
        response: Dict[str, Any],
        *,
        replay: bool,
    ) -> Dict[str, Any]:
        export_envelope = response.get("hub_result") or {
            "kind": "fusion.control.result",
            "payload": {"request_type": response.get("request_type"), "status": response.get("status")},
        }
        payload = dict(export_envelope)
        payload["idempotency_key"] = request["idempotency_key"]
        payload["worker_id"] = self.worker_id
        payload["replay"] = replay
        hag_result = wrap_fusion_payload(
            message_id=sanitize_id(f"wres-{request['request_id']}-{self.worker_id}"),
            sender=self.client.agent_id,
            recipient=original["from"],
            payload=payload,
            msg_type="STATUS",
            status="DONE",
            fusion_kind=str(payload.get("kind") or "fusion.job.result"),
            project=original.get("project", self.client.project),
            channel=original.get("channel", self.client.channel),
        )
        return self.client.post_message(hag_result)

    def _reject(self, original: Dict[str, Any], payload: Dict[str, Any], reason: str) -> Dict[str, Any]:
        rejection = {
            "kind": "fusion.job.result",
            "status": "REJECTED",
            "reason": reason,
            "worker_id": self.worker_id,
            "idempotency_key": payload.get("idempotency_key"),
        }
        hag_result = wrap_fusion_payload(
            message_id=sanitize_id(f"wrej-{original['id']}"),
            sender=self.client.agent_id,
            recipient=original["from"],
            payload=rejection,
            msg_type="STATUS",
            status="REJECTED",
            fusion_kind="fusion.job.result",
            project=original.get("project", self.client.project),
            channel=original.get("channel", self.client.channel),
        )
        posted = self.client.post_message(hag_result)
        return {"status": "REJECTED", "reason": reason, "posted": posted}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Outbound Tailscale fusion worker")
    parser.add_argument("--worker-id", default=None, help="Defaults to FUSION_HUB_AGENT_ID")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--heartbeat-only", action="store_true")
    parser.add_argument("--store", default=str(DEFAULT_STORE))
    parser.add_argument("--jobs", default=str(DEFAULT_JOBS))
    parser.add_argument("--lease-seconds", type=int, default=DEFAULT_LEASE_SECONDS)
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        client = HubClient(agent_id=args.worker_id)
        worker = FusionWorker(
            client,
            worker_id=args.worker_id or client.agent_id,
            jobs=JobStore(Path(args.jobs)),
            dedupe=DedupeStore(Path(args.store)),
            lease_seconds=args.lease_seconds,
        )
        if args.heartbeat_only:
            payload = worker.heartbeat()
        else:
            payload = {"handled": worker.poll_once()}
    except (HubClientError, ControlError, OSError) as exc:
        print(json.dumps({"status": "REJECTED", "reason": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(payload, indent=2, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
