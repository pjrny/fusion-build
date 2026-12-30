# Dispatch to workers, and the Mac worker

Plain language: `fusion-node1` (on the Mac) is the coordinator. Worker machines
(Wolf, the Mac itself, later TESTIVAL) post a heartbeat saying what they can run.
When a request arrives, the coordinator hands it to a live worker that can run it.
The worker runs it and sends the result back to `fusion-node1`, which forwards the
final result to whoever asked (for example `chatgpt-requester`). If no worker is
alive, `fusion-node1` runs the job itself, as it did before.

## Message flow

| Step | From | To | HAG type | Body kind |
|---|---|---|---|---|
| Heartbeat | worker | `fusion-node1` | STATUS | `fusion.worker.heartbeat` |
| Request | requester | `fusion-node1` | TASK / MESSAGE | control request (`run_composite`, ...) |
| Ack | `fusion-node1` | requester | ACK | `fusion.job.ack` |
| Dispatch | `fusion-node1` | worker | TASK | the original request, unchanged; attempt and requester in `metadata` |
| Worker ack | worker | `fusion-node1` | ACK | `fusion.job.ack` |
| Worker result | worker | `fusion-node1` | STATUS | `fusion.job.result` |
| Final result | `fusion-node1` | requester | STATUS | `fusion.job.result` plus a `dispatch` provenance block |

The final result keeps `idempotency_key`, `correlation_id` (= request_id) and the
worker's payload unchanged, including the deltas and their `UNVALIDATED` status.
The `dispatch` block records `executed_by`, `mode` (`worker` or `local_fallback`),
the attempt history, and `cost_usd: null` (cost is not measured; unknown is null, never 0).

## Rules

- **Registry.** Each heartbeat updates the worker's entry (families, tiers,
  max_concurrent, lease_seconds, machine, os, arch, accelerators). A worker is
  alive while `hub receipt time + lease_seconds` is in the future (lease 60 s).
- **Placement.** Only `run_composite` for an enabled, known family is dispatched.
  Control requests (`list_families`, `get_result`, `sensitivity`, `cancel`,
  `submit_hypothesis`) and unknown or disabled families stay on `fusion-node1`,
  which gives the same answer as before. A worker must list the family and the
  requested tier and be below `max_concurrent`. `accelerators` is recorded for
  future work (for example ML surrogates) and ignored for tier-0 placement.
- **Busy workers.** If a capable worker is alive but busy, the job waits for
  capacity. It is not run locally, because a worker is alive.
- **Timeout and reassignment.** A dispatched job is reassigned when its worker
  misses its lease, or when `FUSION_DISPATCH_TIMEOUT_SECONDS` (default 300) passes.
  After `FUSION_DISPATCH_MAX_ATTEMPTS` (default 3) dispatches, the job falls back
  locally (or is rejected with `DISPATCH_EXHAUSTED` if fallback is off).
- **No live worker.** Local fallback on `fusion-node1` (default). Turn it off with
  `FUSION_DISPATCH_LOCAL_FALLBACK=0` or `--no-local-fallback`; jobs then wait.
- **Duplicates.** Jobs are keyed by `idempotency_key`. A repeated request while the
  job is out is ignored; after completion it replays the stored result under the
  same result message id, which the hub treats as a duplicate. A late result that
  arrives after delivery is ignored. Workers remember handled message ids and
  replay a committed idempotency key instead of re-running.
- **Inbox paging.** The hub returns the oldest messages first, at most 200 per
  call. The coordinator and workers keep a cursor, so old heartbeats cannot hide
  new jobs. Limit: more than 200 messages with the same millisecond timestamp
  cannot be paged past.
- Turn dispatch off entirely with `FUSION_DISPATCH=0` or `--no-dispatch`.

## Commands

```bash
python3 -m fusion_build.hub_bridge --once        # coordinator: one poll, with dispatch
python3 -m fusion_build.hub_bridge --loop        # coordinator: keep polling (15 s)
python3 -m fusion_build.hub_bridge --workers     # show the worker registry
python3 -m fusion_build.worker --once            # worker: heartbeat + run dispatched jobs
python3 -m fusion_build.worker --loop            # worker: keep polling (20 s)
python3 -m fusion_build.worker --capabilities    # print capabilities, no network
```

## Mac: fusion-node1 and fusion-worker-mac on one machine

The Mac runs two separate agents:

| Agent | Role | Token file | launchd label | Interval |
|---|---|---|---|---|
| `fusion-node1` | coordinator: receives requests, dispatches, delivers results | `~/.hybrid-agent-gateway/tokens/fusion-node1.token` | `com.pjrny.fusion-node1` | 15 s |
| `fusion-worker-mac` | worker: heartbeats and runs dispatched jobs | `~/.hybrid-agent-gateway/tokens/fusion-worker-mac.token` | `com.pjrny.fusion-worker-mac` | 30 s |

They use separate tokens, ids and state folders under
`~/Library/Application Support/fusion-build/`. Logs go to `~/Library/Logs/fusion-build/`.
The worker heartbeats every 30 s, inside its 60 s lease.

Python: `requires-python` is `>=3.11` because of the FastAPI/pydantic extras, and an
editable install fails on the system `python3` 3.9. The worker, bridge and dispatch
code use only the standard library and run on 3.9, so the Mac scripts call the
modules directly with `PYTHONPATH` set and need no install. They prefer
`python3.12` from Homebrew if it is installed, otherwise `python3`.

Capabilities for `fusion-worker-mac`: `machine: "Mac"`, `os: "macos"`, `arch`
(for example `x86_64`), and `accelerators`, detected with
`system_profiler SPDisplaysDataType -json` on macOS. If detection finds nothing,
the known entry for this Mac is used: `{"type": "metal", "model": "AMD Radeon Pro 5500 XT", "vram_gb": 8}`.
`FUSION_WORKER_ACCELERATORS` (a JSON list) overrides both. There is no NVIDIA/CUDA on this Mac.

Install (Terminal on the Mac, from the fusion-build checkout):

```bash
git pull
scripts/macos/fusion-worker-mac.sh --once          # manual test: heartbeat
scripts/macos/install-launchd.sh both              # or: worker / node1
launchctl print gui/$(id -u)/com.pjrny.fusion-worker-mac | head -20
```

Remove:

```bash
scripts/macos/uninstall-launchd.sh both
```
