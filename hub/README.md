# Hub request contract

Local and mock-hub contract for fusion-run and control requests that VoidCity,
3rd brain, Cloudflare, or Co-Scientist would send through the existing Hybrid
Agent Gateway.

This directory does **not** call the live hub by itself. The P3 client
(`python -m fusion_build.hub_bridge`) talks to a hub only when
`FUSION_HUB_AGENT_TOKEN` is set. Tests use `fusion_build.mock_hub`.

Required legacy run-request fields:

- `request_id`
- `requester`
- `family`
- `parameters`
- `idempotency_key`

Control requests also carry `request_type`: `run_composite`, `get_result`,
`list_families`, `sensitivity`, `cancel`, or `submit_hypothesis`. Schema:
`schemas/hub_request.schema.json`.

Replay of a committed `idempotency_key` returns the prior ACK and result and
does not re-run the solver. See `HUB_BRIDGE_CONTRACT.md` and
`docs/P3_HUB_AND_WORKERS.md`.

Live HAG v0.2.0 wraps these documents as a JSON string in the gateway
envelope `body`. Default project/channel: `general` / `general`.
