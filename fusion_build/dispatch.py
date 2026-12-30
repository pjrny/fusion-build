"""Coordinator-side dispatch: fusion-node1 hands run_composite jobs to live workers.

Flow (all outbound hub polling, no inbound ports):

1. Workers post heartbeats (STATUS, kind ``fusion.worker.heartbeat``) to fusion-node1.
   The coordinator keeps a registry; a worker expires once its advertised lease runs out.
2. For each incoming ``run_composite`` request the coordinator picks a live worker whose
   families and tiers match and that is under ``max_concurrent``, and sends it a TASK
   carrying the original request unchanged (dispatch metadata travels in envelope metadata).
3. The worker runs the job and posts the result back to fusion-node1.
4. fusion-node1 forwards the final result to the original requester, keeping request_id,
   idempotency_key and provenance (who executed it, attempts, cost).
5. If the assigned worker misses its lease, or the dispatch timeout passes, the job is
   reassigned. If no worker is alive, the job runs locally on fusion-node1 when the
   local fallback is enabled.

Honest-output rules: forwarded results keep the worker's payload (including deltas and
their UNVALIDATED calibration status) unchanged; an unknown cost is ``null``, never 0.

Pure standard library. Compatible with Python 3.9.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fusion_build.control import ControlError, validate_hub_request
from fusion_build.families import list_family_status
from fusion_build.hag import parse_fusion_body, sanitize_id, utc_now, wrap_fusion_payload
from fusion_build.hub_client import HubClientError

WORKER_PREFIX = "fusion-worker-"
HEARTBEAT_KIND = "fusion.worker.heartbeat"
DISPATCH_KIND = "fusion.job.dispatch"

DEFAULT_DISPATCH_TIMEOUT_SECONDS = 300
DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_WORKER_LEASE_SECONDS = 60
INBOX_PAGE = 200
MAX_PAGES = 25

DISPATCH_ENV = "FUSION_DISPATCH"
FALLBACK_ENV = "FUSION_DISPATCH_LOCAL_FALLBACK"
TIMEOUT_ENV = "FUSION_DISPATCH_TIMEOUT_SECONDS"
ATTEMPTS_ENV = "FUSION_DISPATCH_MAX_ATTEMPTS"

_FALSE = ("0", "false", "no", "off")


def env_flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() not in _FALSE


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value > 0 else default


def parse_ts(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def short_hash(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]


def requested_tier(request: Dict[str, Any]) -> str:
    raw = (request.get("parameters") or {}).get("tier", 0)
    text = str(raw).strip().lower().replace(" ", "").replace("_", "")
    if raw is None or text in ("0", "tier0"):
        return "tier0"
    if text in ("1", "tier1"):
        return "tier1"
    if text in ("2", "tier2"):
        return "tier2"
    return text


class DispatchState:
    """File-backed coordinator state: inbox cursor, worker registry, dispatched jobs."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path is not None else None
        self.data: Dict[str, Any] = {"cursor": None, "workers": {}, "jobs": {}, "keys": {}}
        if self.path and self.path.exists():
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self.data.update(loaded)

    def flush(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(json.dumps(self.data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            tmp.replace(self.path)

    @property
    def workers(self) -> Dict[str, Dict[str, Any]]:
        return self.data.setdefault("workers", {})

    @property
    def jobs(self) -> Dict[str, Dict[str, Any]]:
        return self.data.setdefault("jobs", {})

    @property
    def keys(self) -> Dict[str, str]:
        return self.data.setdefault("keys", {})


class Dispatcher:
    def __init__(
        self,
        bridge: Any,
        *,
        state: Optional[DispatchState] = None,
        local_fallback: Optional[bool] = None,
        dispatch_timeout_seconds: Optional[int] = None,
        max_attempts: Optional[int] = None,
        clock: Optional[Any] = None,
    ) -> None:
        self.bridge = bridge
        self.client: Any = bridge.client
        self.state = state or DispatchState()
        self.local_fallback = env_flag(FALLBACK_ENV, True) if local_fallback is None else local_fallback
        self.dispatch_timeout_seconds = dispatch_timeout_seconds or env_int(
            TIMEOUT_ENV, DEFAULT_DISPATCH_TIMEOUT_SECONDS
        )
        self.max_attempts = max_attempts or env_int(ATTEMPTS_ENV, DEFAULT_MAX_ATTEMPTS)
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    # ---------------------------------------------------------------- inbox

    def fetch_messages(self) -> List[Dict[str, Any]]:
        """Read every message after the stored cursor, paging past the hub LIMIT.

        The hub returns the oldest messages first, so without a cursor a busy inbox
        would hide new requests behind old heartbeats.
        """
        cursor = self.state.data.get("cursor")
        out: List[Dict[str, Any]] = []
        seen = set()
        for _ in range(MAX_PAGES):
            page = self.client.inbox(
                project=self.client.project,
                channel=self.client.channel,
                since=cursor,
                limit=INBOX_PAGE,
            ).get("messages") or []
            fresh = [m for m in page if m.get("id") not in seen]
            for m in fresh:
                seen.add(m.get("id"))
            out.extend(fresh)
            stamps = [s for s in (parse_ts(m.get("created_at")) for m in page) if s is not None]
            if len(page) < INBOX_PAGE:
                if stamps:
                    self.state.data["cursor"] = iso(max(stamps) - timedelta(milliseconds=1))
                break
            if not stamps or not fresh:
                break
            last = max(stamps)
            earlier = [s for s in stamps if s < last]
            if earlier:
                cursor = iso(max(earlier))
            else:
                # Whole page shares one timestamp; step back 1 ms and stop paging.
                self.state.data["cursor"] = iso(last - timedelta(milliseconds=1))
                break
            self.state.data["cursor"] = cursor
        out.sort(key=lambda m: (m.get("created_at") or "", m.get("id") or ""))
        return out

    # ------------------------------------------------------------- registry

    def record_heartbeat(self, message: Dict[str, Any], now: datetime) -> Optional[str]:
        sender = message.get("from")
        if not isinstance(sender, str) or not sender.startswith(WORKER_PREFIX):
            return None
        payload = parse_fusion_body(message) or {}
        if payload.get("worker_id") not in (None, sender):
            return None  # a worker may only advertise itself
        caps = payload.get("capabilities") if isinstance(payload.get("capabilities"), dict) else {}
        received = (
            parse_ts(message.get("created_at"))
            or parse_ts(message.get("ts"))
            or parse_ts(payload.get("ts"))
            or now
        )
        prior = self.state.workers.get(sender)
        if prior is not None:
            prior_seen = parse_ts(prior.get("last_seen"))
            if prior_seen is not None and received < prior_seen:
                return sender
        try:
            lease = int(caps.get("lease_seconds") or DEFAULT_WORKER_LEASE_SECONDS)
        except (TypeError, ValueError):
            lease = DEFAULT_WORKER_LEASE_SECONDS
        try:
            max_concurrent = int(caps.get("max_concurrent") or 1)
        except (TypeError, ValueError):
            max_concurrent = 1
        self.state.workers[sender] = {
            "worker_id": sender,
            "last_seen": iso(received),
            "lease_seconds": max(lease, 1),
            "max_concurrent": max(max_concurrent, 1),
            "families": list(caps.get("families") or []),
            "tiers": list(caps.get("tiers") or []),
            "machine": caps.get("machine"),
            "os": caps.get("os"),
            "arch": caps.get("arch"),
            # Recorded for future accelerator work only; never used for tier0 placement.
            "accelerators": caps.get("accelerators"),
        }
        return sender

    def worker_alive(self, worker: Dict[str, Any], now: datetime) -> bool:
        seen = parse_ts(worker.get("last_seen"))
        if seen is None:
            return False
        lease = int(worker.get("lease_seconds") or DEFAULT_WORKER_LEASE_SECONDS)
        return now < seen + timedelta(seconds=lease)

    def live_workers(self, now: datetime) -> List[Dict[str, Any]]:
        return [w for w in self.state.workers.values() if self.worker_alive(w, now)]

    def active_jobs(self, worker_id: str) -> int:
        return sum(
            1
            for job in self.state.jobs.values()
            if job.get("status") == "DISPATCHED" and job.get("assigned_worker") == worker_id
        )

    def registry_view(self, now: Optional[datetime] = None) -> Dict[str, Any]:
        now = now or self.clock()
        view: Dict[str, Any] = {}
        for wid, w in sorted(self.state.workers.items()):
            view[wid] = dict(w)
            view[wid]["alive"] = self.worker_alive(w, now)
            view[wid]["active_jobs"] = self.active_jobs(wid)
        return view

    def _capable(self, w: Dict[str, Any], job: Dict[str, Any]) -> bool:
        request = job["request"]
        target = request.get("target_worker")
        if target and w["worker_id"] != target:
            return False
        tier = job.get("tier") or requested_tier(request)
        return request.get("family") in (w.get("families") or []) and tier in (w.get("tiers") or [])

    def pick_worker(self, job: Dict[str, Any], now: datetime) -> Optional[Dict[str, Any]]:
        tried = set(job.get("tried_workers") or [])
        candidates = [
            w
            for w in self.live_workers(now)
            if self._capable(w, job) and self.active_jobs(w["worker_id"]) < int(w.get("max_concurrent") or 1)
        ]
        if not candidates:
            return None
        # Prefer workers that have not already lost this job, then least loaded, then name.
        candidates.sort(
            key=lambda w: (w["worker_id"] in tried, self.active_jobs(w["worker_id"]), w["worker_id"])
        )
        return candidates[0]

    def any_capable_live(self, job: Dict[str, Any], now: datetime) -> bool:
        return any(self._capable(w, job) for w in self.live_workers(now))

    # ------------------------------------------------------------ job flow

    def _dispatch(self, job: Dict[str, Any], worker: Dict[str, Any], now: datetime) -> Dict[str, Any]:
        attempt = int(job.get("attempts") or 0) + 1
        wid = worker["worker_id"]
        message_id = sanitize_id("disp-{}-a{}-{}".format(job["job_key"], attempt, wid))
        envelope = wrap_fusion_payload(
            message_id=message_id,
            sender=self.client.agent_id,
            recipient=wid,
            payload=job["request"],
            msg_type="TASK",
            status="NEEDS_ACK",
            fusion_kind=DISPATCH_KIND,
            project=job.get("project") or self.client.project,
            channel=job.get("channel") or self.client.channel,
            extra_metadata={
                "dispatch_attempt": attempt,
                "dispatch_job": job["job_key"],
                "origin_message_id": job.get("origin_message_id"),
                "requester_agent": job.get("requester_agent"),
            },
        )
        posted = self.client.post_message(envelope)
        job.update(
            {
                "status": "DISPATCHED",
                "assigned_worker": wid,
                "attempts": attempt,
                "dispatch_message_id": message_id,
                "dispatched_at": iso(now),
                "deadline": iso(now + timedelta(seconds=self.dispatch_timeout_seconds)),
            }
        )
        job.setdefault("history", []).append(
            {"event": "DISPATCHED", "worker": wid, "attempt": attempt, "at": iso(now)}
        )
        return {"job_key": job["job_key"], "event": "DISPATCHED", "worker": wid, "attempt": attempt, "posted": posted}

    def provenance(self, job: Dict[str, Any], executed_by: Optional[str], mode: str) -> Dict[str, Any]:
        return {
            "coordinator": self.client.agent_id,
            "executed_by": executed_by,
            "mode": mode,
            "request_id": job["request_id"],
            "idempotency_key": job["idempotency_key"],
            "requester_agent": job.get("requester_agent"),
            "origin_message_id": job.get("origin_message_id"),
            "attempts": list(job.get("history") or []),
            # Cost is not measured by the tier-0 path. Unknown is null, never zero.
            "cost_usd": None,
        }

    def _post_to_requester(self, job: Dict[str, Any], payload: Dict[str, Any], status: str) -> Dict[str, Any]:
        envelope = wrap_fusion_payload(
            message_id=sanitize_id("res-{}-{}".format(job["request_id"], job["idempotency_key"])),
            sender=self.client.agent_id,
            recipient=job["requester_agent"],
            payload=payload,
            msg_type="STATUS",
            status=status,
            fusion_kind=str(payload.get("kind") or "fusion.job.result"),
            project=job.get("project") or self.client.project,
            channel=job.get("channel") or self.bridge.reply_channel,
        )
        try:
            return self.client.post_message(envelope)
        except HubClientError as exc:
            if exc.status == 200 or "duplicate" in str(exc.body).lower():
                return exc.body
            raise

    def _final_payload(self, job: Dict[str, Any], worker_payload: Dict[str, Any], executed_by: str) -> Dict[str, Any]:
        payload = dict(worker_payload)
        payload["idempotency_key"] = job["idempotency_key"]
        payload["correlation_id"] = job["request_id"]
        inner = payload.get("payload") if isinstance(payload.get("payload"), dict) else {}
        payload["control"] = {
            "request_type": job["request"].get("request_type", "run_composite"),
            "status": inner.get("status") or payload.get("status"),
            "replay": bool(worker_payload.get("replay")),
        }
        payload["dispatch"] = self.provenance(job, executed_by, "worker")
        return payload

    def _run_local(self, job: Dict[str, Any], reason: str) -> Dict[str, Any]:
        job.setdefault("history", []).append({"event": "LOCAL_FALLBACK", "reason": reason, "at": utc_now()})
        handled = self.bridge._process_payload(
            job["request"],
            job["origin_envelope"],
            provenance=self.provenance(job, self.client.agent_id, "local_fallback"),
        )
        job["status"] = "DONE_LOCAL"
        job["delivered"] = True
        job["executed_by"] = self.client.agent_id
        return {"job_key": job["job_key"], "event": "LOCAL_FALLBACK", "reason": reason, "handled": handled}

    def _fail(self, job: Dict[str, Any], reason: str) -> Dict[str, Any]:
        rejection = {
            "kind": "fusion.job.result",
            "status": "REJECTED",
            "reason": reason,
            "idempotency_key": job["idempotency_key"],
            "correlation_id": job["request_id"],
            "from_agent": self.client.agent_id,
            "dispatch": self.provenance(job, None, "none"),
        }
        posted = self._post_to_requester(job, rejection, "REJECTED")
        job["status"] = "FAILED"
        job["delivered"] = True
        job["final_payload"] = rejection
        job.setdefault("history", []).append({"event": "FAILED", "reason": reason, "at": utc_now()})
        return {"job_key": job["job_key"], "event": "FAILED", "reason": reason, "posted": posted}

    def place(self, job: Dict[str, Any], now: datetime, reason: str) -> Dict[str, Any]:
        attempts = int(job.get("attempts") or 0)
        worker = self.pick_worker(job, now) if attempts < self.max_attempts else None
        if worker is not None:
            return self._dispatch(job, worker, now)
        live = self.live_workers(now)
        if attempts < self.max_attempts and live and self.any_capable_live(job, now):
            # Capable workers are alive but busy: wait for capacity.
            job["status"] = "WAITING"
            job["assigned_worker"] = None
            return {"job_key": job["job_key"], "event": "WAITING", "reason": "WORKERS_BUSY"}
        if self.local_fallback:
            return self._run_local(job, reason if attempts < self.max_attempts else "MAX_ATTEMPTS: " + reason)
        if not live and attempts < self.max_attempts:
            job["status"] = "WAITING"
            job["assigned_worker"] = None
            return {"job_key": job["job_key"], "event": "WAITING", "reason": "NO_LIVE_WORKER_FALLBACK_DISABLED"}
        if live and attempts < self.max_attempts and not job["request"].get("target_worker"):
            # Live workers exist but none can run this family/tier.
            return self._fail(job, "NO_CAPABLE_WORKER")
        return self._fail(job, "DISPATCH_EXHAUSTED: " + reason)

    # ------------------------------------------------------------- inbound

    def handle_worker_reply(self, message: Dict[str, Any], now: datetime) -> Optional[Dict[str, Any]]:
        payload = parse_fusion_body(message)
        if payload is None:
            return None
        if message.get("type") == "ACK":
            ack_of = message.get("ack_of")
            for job in self.state.jobs.values():
                if job.get("dispatch_message_id") == ack_of and job.get("assigned_worker") == message.get("from"):
                    job["acked_at"] = iso(now)
                    return {"job_key": job["job_key"], "event": "WORKER_ACK", "worker": message.get("from")}
            return None
        key = payload.get("idempotency_key")
        job_key = self.state.keys.get(key) if isinstance(key, str) else None
        job = self.state.jobs.get(job_key) if job_key else None
        if job is None:
            return None
        sender = str(message.get("from"))
        if job.get("delivered"):
            job.setdefault("history", []).append({"event": "LATE_RESULT_IGNORED", "worker": sender, "at": iso(now)})
            return {"job_key": job["job_key"], "event": "LATE_RESULT_IGNORED", "worker": sender}
        if sender != job.get("assigned_worker"):
            job.setdefault("history", []).append(
                {"event": "RESULT_FROM_PREVIOUS_WORKER", "worker": sender, "at": iso(now)}
            )
        job.setdefault("history", []).append({"event": "RESULT", "worker": sender, "at": iso(now)})
        final = self._final_payload(job, payload, sender)
        rejected = payload.get("status") == "REJECTED"
        posted = self._post_to_requester(job, final, "REJECTED" if rejected else "DONE")
        job["status"] = "DONE"
        job["delivered"] = True
        job["executed_by"] = sender
        job["final_payload"] = final
        self.bridge.dedupe.put(job["idempotency_key"], {"request": job["request"], "response": {"dispatched_result": final}})
        return {"job_key": job["job_key"], "event": "DELIVERED", "worker": sender, "posted": posted, "result": final}

    def accept_request(self, message: Dict[str, Any], now: datetime) -> Optional[Dict[str, Any]]:
        payload = parse_fusion_body(message)
        if payload is None:
            return None
        if "request_id" not in payload and "idempotency_key" not in payload:
            return None
        try:
            request = validate_hub_request(payload)
        except ControlError:
            return self.bridge._process_payload(payload, message)  # posts the usual rejection

        key = request["idempotency_key"]
        existing_key = self.state.keys.get(key)
        job = self.state.jobs.get(existing_key) if existing_key else None
        if job is not None:
            if job.get("status") in ("DISPATCHED", "WAITING", "NEW", "REASSIGNING"):
                return {"job_key": job["job_key"], "event": "DUPLICATE_IGNORED", "status": job.get("status")}
            if job.get("status") in ("DONE", "FAILED") and job.get("final_payload"):
                final = dict(job["final_payload"])
                final["replay"] = True
                posted = self._post_to_requester(job, final, "REJECTED" if job.get("status") == "FAILED" else "DONE")
                return {"job_key": job["job_key"], "event": "REPLAY", "posted": posted, "replay": True}
            # DONE_LOCAL: the bridge dedupe store replays the committed local response.
            return self.bridge._process_payload(payload, message)

        if self.bridge.dedupe.get(key) is not None:
            return self.bridge._process_payload(payload, message)

        dispatchable = request["request_type"] == "run_composite"
        if dispatchable:
            packs = list_family_status()
            family = request.get("family")
            if family not in packs or not packs[family].get("enabled"):
                dispatchable = False  # unknown/disabled family: the local path gives the honest answer
        if not dispatchable:
            return self.bridge._process_payload(payload, message)

        job_key = short_hash(key)
        job = {
            "job_key": job_key,
            "idempotency_key": key,
            "request_id": request["request_id"],
            "request": request,
            "tier": requested_tier(request),
            "requester_agent": message.get("from"),
            "origin_message_id": message.get("id"),
            "origin_envelope": {
                "id": message.get("id"),
                "from": message.get("from"),
                "project": message.get("project"),
                "channel": message.get("channel"),
            },
            "project": message.get("project") or self.client.project,
            "channel": message.get("channel") or self.client.channel,
            "status": "NEW",
            "attempts": 0,
            "tried_workers": [],
            "delivered": False,
            "history": [],
            "accepted_at": iso(now),
        }
        self.state.jobs[job_key] = job
        self.state.keys[key] = job_key
        try:
            self.bridge._post_ack(message, _ack(request))
        except HubClientError:
            pass
        return self.place(job, now, "NEW_REQUEST")

    def check_timeouts(self, now: datetime) -> List[Dict[str, Any]]:
        events: List[Dict[str, Any]] = []
        for job in list(self.state.jobs.values()):
            try:
                if job.get("delivered"):
                    continue
                if job.get("status") == "WAITING":
                    events.append(self.place(job, now, "RETRY_WAITING"))
                    continue
                if job.get("status") != "DISPATCHED":
                    continue
                wid = job.get("assigned_worker")
                worker = self.state.workers.get(wid) if wid else None
                missed_lease = not worker or not self.worker_alive(worker, now)
                deadline = parse_ts(job.get("deadline"))
                timed_out = deadline is not None and now >= deadline
                if not missed_lease and not timed_out:
                    continue
                reason = "WORKER_LEASE_MISSED" if missed_lease else "DISPATCH_TIMEOUT"
                if wid and wid not in job.setdefault("tried_workers", []):
                    job["tried_workers"].append(wid)
                job.setdefault("history", []).append({"event": reason, "worker": wid, "at": iso(now)})
                job["status"] = "REASSIGNING"
                job["assigned_worker"] = None
                events.append({"job_key": job["job_key"], "event": reason, "worker": wid})
                events.append(self.place(job, now, reason))
            except Exception as exc:  # never crash the poll loop
                events.append(
                    {"job_key": job.get("job_key"), "event": "ERROR", "reason": "{}: {}".format(type(exc).__name__, exc)}
                )
        return events

    # ---------------------------------------------------------------- poll

    def poll_once(self) -> List[Dict[str, Any]]:
        now = self.clock()
        events: List[Dict[str, Any]] = []
        messages = self.fetch_messages()
        heartbeats: List[Dict[str, Any]] = []
        replies: List[Dict[str, Any]] = []
        requests: List[Dict[str, Any]] = []
        for m in messages:
            if m.get("to") != self.client.agent_id or m.get("from") == self.client.agent_id:
                continue
            payload = parse_fusion_body(m) or {}
            sender = m.get("from")
            from_worker = isinstance(sender, str) and sender.startswith(WORKER_PREFIX)
            is_heartbeat = payload.get("kind") == HEARTBEAT_KIND or (m.get("metadata") or {}).get(
                "fusion_kind"
            ) == HEARTBEAT_KIND
            if from_worker and m.get("type") == "STATUS" and is_heartbeat:
                heartbeats.append(m)
            elif from_worker and m.get("type") in ("STATUS", "ACK"):
                replies.append(m)
            elif m.get("type") in ("TASK", "MESSAGE"):
                requests.append(m)
        for m in heartbeats:
            try:
                self.record_heartbeat(m, now)
            except Exception as exc:
                events.append({"event": "ERROR", "message_id": m.get("id"), "reason": "{}: {}".format(type(exc).__name__, exc)})
        for m in replies:
            try:
                ev = self.handle_worker_reply(m, now)
                if ev is not None:
                    events.append(ev)
            except Exception as exc:
                events.append({"event": "ERROR", "message_id": m.get("id"), "reason": "{}: {}".format(type(exc).__name__, exc)})
        for m in requests:
            try:
                ev = self.accept_request(m, now)
                if ev is not None:
                    events.append(ev)
            except Exception as exc:  # never crash the poll loop on one bad request
                events.append({"event": "ERROR", "message_id": m.get("id"), "reason": "{}: {}".format(type(exc).__name__, exc)})
        events.extend(self.check_timeouts(now))
        self.state.flush()
        return events


def _ack(request: Dict[str, Any]) -> Dict[str, Any]:
    from fusion_build.control import ack_for_control

    return ack_for_control(request, replay=False)
