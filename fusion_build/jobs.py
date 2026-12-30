"""In-memory / file-backed job store for control, cancel, and worker leases."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

DEFAULT_LEASE_SECONDS = 60


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


class JobStore:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path is not None else None
        self._jobs: Dict[str, Dict[str, Any]] = {}
        if self.path and self.path.exists():
            self._jobs = json.loads(self.path.read_text(encoding="utf-8"))

    def _flush(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self._jobs, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def get(self, run_id: str) -> Optional[Dict[str, Any]]:
        job = self._jobs.get(run_id)
        return dict(job) if job is not None else None

    def put(self, run_id: str, job: Dict[str, Any]) -> Dict[str, Any]:
        self._jobs[run_id] = dict(job)
        self._flush()
        return dict(self._jobs[run_id])

    def put_result(self, result: Dict[str, Any], *, request: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        run_id = result["run_id"]
        prior = self._jobs.get(run_id) or {}
        job = {
            "run_id": run_id,
            "status": result.get("status", "COMMITTED"),
            "cancelled": False,
            "result": result,
            "request": request or prior.get("request"),
            "lease_owner": None,
            "lease_until": None,
            "attempts": prior.get("attempts", 0),
        }
        return self.put(run_id, job)

    def mark_queued(self, run_id: str, request: Dict[str, Any]) -> Dict[str, Any]:
        return self.put(
            run_id,
            {
                "run_id": run_id,
                "status": "QUEUED",
                "cancelled": False,
                "result": None,
                "request": request,
                "lease_owner": None,
                "lease_until": None,
                "attempts": 0,
            },
        )

    def cancel(self, run_id: str) -> Dict[str, Any]:
        job = self._jobs.get(run_id)
        if job is None:
            raise KeyError(f"Unknown run {run_id}")
        if job.get("result") is not None and job.get("status") not in ("QUEUED", "LEASED", "IN_PROGRESS"):
            job = dict(job)
            job["cancel_requested"] = False
            job["cancel_status"] = "ALREADY_COMMITTED"
            return job
        job = dict(job)
        job["cancelled"] = True
        job["status"] = "CANCELLED"
        job["lease_owner"] = None
        job["lease_until"] = None
        job["cancel_status"] = "CANCELLED"
        return self.put(run_id, job)

    def acquire_lease(
        self,
        run_id: str,
        worker_id: str,
        *,
        lease_seconds: int = DEFAULT_LEASE_SECONDS,
        now: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        job = self._jobs.get(run_id)
        if job is None:
            raise KeyError(f"Unknown run {run_id}")
        if job.get("cancelled"):
            raise RuntimeError("CANCELLED")
        moment = now or _now()
        lease_until = job.get("lease_until")
        owner = job.get("lease_owner")
        if owner and lease_until:
            expiry = datetime.fromisoformat(lease_until.replace("Z", "+00:00"))
            if expiry > moment and owner != worker_id:
                raise RuntimeError("LEASE_HELD")
        job = dict(job)
        job["lease_owner"] = worker_id
        job["lease_until"] = _iso(moment + timedelta(seconds=lease_seconds))
        job["status"] = "LEASED"
        job["attempts"] = int(job.get("attempts") or 0) + 1
        return self.put(run_id, job)

    def lease_expired(self, run_id: str, *, now: Optional[datetime] = None) -> bool:
        job = self._jobs.get(run_id)
        if job is None or not job.get("lease_until"):
            return True
        moment = now or _now()
        expiry = datetime.fromisoformat(str(job["lease_until"]).replace("Z", "+00:00"))
        return expiry <= moment

    def list_results(self) -> Dict[str, Dict[str, Any]]:
        return {run_id: job["result"] for run_id, job in self._jobs.items() if job.get("result") is not None}


_DEFAULT_STORE: Optional[JobStore] = None


def default_job_store() -> JobStore:
    global _DEFAULT_STORE
    if _DEFAULT_STORE is None:
        _DEFAULT_STORE = JobStore()
    return _DEFAULT_STORE


def reset_default_job_store() -> JobStore:
    global _DEFAULT_STORE
    _DEFAULT_STORE = JobStore()
    return _DEFAULT_STORE
