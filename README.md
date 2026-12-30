# fusion-build

Siloed fusion simulation build for the DBE / Q=1000 research program.

- One "pixel" is a typed node in a multiscale hypergraph; a reactor is a composite pixel of subsystem pixels.
- Tier 0 is an exact-arithmetic kernel (`reference/fusion_pixel.py`) that reproduces the DBE paper's standing numbers.
- Results are comparable across GitHub (source of truth), Supabase (run ledger), Hugging Face (datasets) and Cloudflare (hub and worker results).
- Gains are always reported separately: Q_sci = P_fus/P_heat, Q_eng (net electric), Q_wall (whole plant). AI is never counted as energy gain.

Start with `START_HERE_AI_STUDIO.md`. Status: P0 in progress. Nothing here is a validated reactor design.
