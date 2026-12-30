---
license: mit
task_categories:
  - tabular-regression
language:
  - en
pretty_name: Fusion Build Tier-0 Run Ledger
tags:
  - fusion
  - physics
  - dbe
---

# Fusion Build Tier-0 dataset (not uploaded)

This card describes a **local** Hugging Face-ready layout. Nothing in this
repository has been uploaded to the Hugging Face Hub.

## What is in the layout

- `hf/data/runs.jsonl` — one JSON object per run, with `q_sci`, `q_eng`, and
  `q_wall` stored separately, plus the SHA-256 receipt.
- `hf/data/runs.parquet` — written only when `pyarrow` is installed.

## Honesty rules

- `Q_sci = P_fus / P_heat`, `Q_eng` (net electric), and `Q_wall` (whole plant)
  are never mixed.
- Unmodeled quantities are `null` (UNKNOWN), never `0`.
- AI is never credited as energy gain.
- Disabled family packs return `UNKNOWN` rather than invented numbers.
- These Tier-0 rows are 0-D algebraic ledgers, not validated reactor designs.

## Source of truth

GitHub (`pjrny/fusion-build`) is the source of truth. Hugging Face is a later
public dataset host, after operator approval.
