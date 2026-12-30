# Hub request contract

Local, offline contract for fusion-run requests that VoidCity or other agents
would send through the existing Hybrid Agent Gateway.

This directory does **not** call the hub. Envelopes are produced locally by
`python -m fusion_build.run --request req.json`.

Required request fields:

- `request_id`
- `requester`
- `family`
- `parameters`
- `idempotency_key`

Replay of a committed `idempotency_key` returns the prior ACK and result and
does not re-run the solver. See `HUB_BRIDGE_CONTRACT.md`.
