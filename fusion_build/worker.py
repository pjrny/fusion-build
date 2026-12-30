"""Outbound-polling Tailscale worker. No inbound ports.

Workers on Wolf, TESTIVAL Windows, and testival-ubuntu poll the hub,
advertise capabilities, honor leases/timeouts, and post results back.
"""

from __future__ import annotations

import argparse
import os
import subprocess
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

WORKER_PREFIX = "fusion-worker-"

WORKER_MACHINES = {
    "fusion-worker-mac": {"machine": "Mac", "os": "macos"},
    "fusion-worker-wolf": {"machine": "Wolf laptop", "os": "windows"},
    "fusion-worker-testival": {"machine": "TESTIVAL Windows PC", "os": "windows"},
    "fusion-worker-testival-ubuntu": {"machine": "testival-ubuntu Linux SSD boot", "os": "linux"},
}

DEFAULT_STORE = Path(".fusion_build_worker_store.json")
DEFAULT_JOBS = Path(".fusion_build_worker_jobs.json")
DEFAULT_SEEN = Path(".fusion_build_worker_seen.json")


def _step_back_ms(stamp: str) -> str:
    """Return an ISO timestamp 1 ms earlier so boundary messages are re-read, not skipped."""
    from datetime import datetime, timedelta, timezone

    try:
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return stamp
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return (moment - timedelta(milliseconds=1)).astimezone(timezone.utc).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z"
    )


# Known accelerators per worker, used only when detection finds nothing.
# Informational: the dispatcher ignores accelerators for tier-0 placement.
KNOWN_ACCELERATORS = {
    "fusion-worker-mac": [{"type": "metal", "model": "AMD Radeon Pro 5500 XT", "vram_gb": 8}],
}
ACCELERATORS_ENV = "FUSION_WORKER_ACCELERATORS"


def _vram_gb(text: Any) -> Optional[float]:
    if not isinstance(text, str):
        return None
    parts = text.split()
    try:
        value = float(parts[0])
    except (ValueError, IndexError):
        return None
    unit = parts[1].upper() if len(parts) > 1 else "GB"
    if unit.startswith("MB"):
        value = value / 1024.0
    return int(value) if float(value).is_integer() else round(value, 2)


def detect_accelerators(worker_id: str) -> List[Dict[str, Any]]:
    """Best-effort accelerator list. Never raises.

    Order: FUSION_WORKER_ACCELERATORS (JSON list) overrides everything; on macOS,
    system_profiler SPDisplaysDataType; otherwise the known entry for this worker id.
    """
    raw = os.environ.get(ACCELERATORS_ENV)
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [a for a in parsed if isinstance(a, dict)]
        except ValueError:
            pass
    found: List[Dict[str, Any]] = []
    if platform.system() == "Darwin":
        try:
            out = subprocess.run(
                ["system_profiler", "SPDisplaysDataType", "-json"],
                capture_output=True,
                text=True,
                timeout=20,
            ).stdout
            for gpu in json.loads(out).get("SPDisplaysDataType") or []:
                model = gpu.get("sppci_model") or gpu.get("_name")
                if not model:
                    continue
                entry: Dict[str, Any] = {"type": "metal", "model": model}
                vram = _vram_gb(gpu.get("spdisplays_vram") or gpu.get("spdisplays_vram_shared") or gpu.get("_spdisplays_vram"))
                if vram is not None:
                    entry["vram_gb"] = vram
                found.append(entry)
        except Exception:
            found = []
    if found:
        return found
    return [dict(a) for a in KNOWN_ACCELERATORS.get(worker_id, [])]


def advertise_capabilities(worker_id: str) -> Dict[str, Any]:
    packs = list_family_status()
    runnable = [slug for slug, pack in packs.items() if pack.get("enabled")]
    caps: Dict[str, Any] = {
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
        "arch": platform.machine(),
    }
    accelerators = detect_accelerators(worker_id)
    if accelerators:
        caps["accelerators"] = accelerators
    return caps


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
        seen_path: Optional[Path] = None,
    ) -> None:
        self.client = client
        self.worker_id = worker_id or client.agent_id
        self.jobs = jobs or JobStore()
        self.dedupe = dedupe or DedupeStore()
        self.lease_seconds = lease_seconds
        self.coordinator = coordinator
        self.seen_path = Path(seen_path) if seen_path is not None else None
        self.seen: Dict[str, Any] = {"cursor": None, "ids": []}
        if self.seen_path and self.seen_path.exists():
            try:
                loaded = json.loads(self.seen_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self.seen.update(loaded)
            except ValueError:
                pass

    def _flush_seen(self) -> None:
        if self.seen_path:
            self.seen_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.seen_path.with_name(self.seen_path.name + ".tmp")
            tmp.write_text(json.dumps(self.seen, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            tmp.replace(self.seen_path)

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

    def poll_once(self, *, limit: int = 200) -> List[Dict[str, Any]]:
        """Heartbeat, then run every TASK addressed to this worker not yet handled.

        The hub inbox returns the oldest messages first and keeps them, so handled
        message ids are remembered; otherwise old messages would hide new jobs once
        the inbox passes the page limit, and duplicates would be re-handled.
        """
        handled: List[Dict[str, Any]] = []
        try:
            self.heartbeat()
        except HubClientError as exc:
            handled.append({"status": "HEARTBEAT_FAILED", "reason": str(exc)})
        seen = self.seen
        cursor = seen.get("cursor")
        done = set(seen.get("ids") or [])
        messages: List[Dict[str, Any]] = []
        for _ in range(25):
            page = self.client.inbox(
                project=self.client.project, channel=self.client.channel, since=cursor, limit=limit
            ).get("messages") or []
            messages.extend(page)
            if len(page) < limit:
                stamps = [m.get("created_at") for m in page if m.get("created_at")]
                if stamps:
                    cursor = _step_back_ms(max(stamps))
                break
            stamps = sorted(m.get("created_at") for m in page if m.get("created_at"))
            if not stamps:
                break
            earlier = [s for s in stamps if s < stamps[-1]]
            cursor = _step_back_ms(earlier[-1]) if earlier else _step_back_ms(stamps[-1])
            if not earlier:
                break
        for message in messages:
            mid = message.get("id")
            if mid in done:
                continue
            if message.get("to") != self.client.agent_id or message.get("type") != "TASK":
                if mid:
                    done.add(mid)
                continue
            try:
                outcome = self.run_task(message)
            except Exception as exc:  # never crash the worker loop on one bad job
                outcome = {"status": "ERROR", "reason": "{}: {}".format(type(exc).__name__, exc)}
                try:
                    self._reject(message, parse_fusion_body(message) or {}, "WORKER_ERROR: {}".format(type(exc).__name__))
                except Exception:
                    pass
            outcome["message_id"] = mid
            handled.append(outcome)
            if outcome.get("status") != "LEASE_HELD" and mid:
                done.add(mid)
        seen["cursor"] = cursor
        # Keep the remembered ids bounded.
        seen["ids"] = sorted(done)[-5000:]
        self._flush_seen()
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
    parser.add_argument("--seen", default=None, help="File remembering handled message ids (default: in memory)")
    parser.add_argument("--loop", action="store_true", help="Keep polling outbound (heartbeat + jobs)")
    parser.add_argument("--interval", type=float, default=20.0, help="Seconds between polls in --loop")
    parser.add_argument("--capabilities", action="store_true", help="Print capabilities and exit (no network)")
    return parser


def _one_pass(args: argparse.Namespace) -> Dict[str, Any]:
    client = HubClient(agent_id=args.worker_id)
    worker = FusionWorker(
        client,
        worker_id=args.worker_id or client.agent_id,
        jobs=JobStore(Path(args.jobs)),
        dedupe=DedupeStore(Path(args.store)),
        lease_seconds=args.lease_seconds,
        seen_path=Path(args.seen) if args.seen else None,
    )
    if args.heartbeat_only:
        return worker.heartbeat()
    return {"handled": worker.poll_once()}


def main(argv: Optional[list[str]] = None) -> int:
    import time

    args = build_parser().parse_args(argv)
    if args.capabilities:
        from fusion_build.hag import AGENT_ID_ENV

        wid = args.worker_id or os.environ.get(AGENT_ID_ENV) or "fusion-worker"
        print(json.dumps(advertise_capabilities(wid), indent=2, sort_keys=True))
        return 0
    while True:
        try:
            payload = _one_pass(args)
            print(json.dumps(payload, indent=2, sort_keys=True, default=str), flush=True)
        except (HubClientError, ControlError, OSError) as exc:
            print(json.dumps({"status": "REJECTED", "reason": str(exc)}), file=sys.stderr, flush=True)
            if not args.loop:
                return 2
        except Exception as exc:  # the loop must survive unexpected errors
            print(json.dumps({"status": "ERROR", "reason": "{}: {}".format(type(exc).__name__, exc)}), file=sys.stderr, flush=True)
            if not args.loop:
                return 2
        if not args.loop:
            return 0
        time.sleep(max(args.interval, 1.0))


if __name__ == "__main__":
    raise SystemExit(main())
