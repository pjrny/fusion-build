# Module registry

`MODULE_REGISTRY.json` is the source catalog: 10 fusion families and 146 solvers/datasets.

`fusion_build.tools.load_tools()` annotates every catalog entry with:

| Field | Meaning |
|---|---|
| `families` | One or more of the ten family slugs, or all families when the tool is concept-agnostic |
| `role` | Subsystem role: `core_plasma`, `heating`, `magnets_driver`, `blanket_tritium`, `exhaust_divertor`, `balance_of_plant`, `controls`, `dataset`, or `infrastructure` |
| `license` | Catalog `license_access` string |
| `maturity_tier` | `tier1_reduced`, `tier2_high_fidelity`, `tier3_experimental`, `infrastructure`, `licensed_restricted`, or `early_or_gap` |
| `access` | `open` or `closed` |

All 146 tools stay `enabled: false` until a validation receipt exists. Only the conventional tokamak pack runs, and only at Tier 0.

Each family pack has a composite reactor definition with seven subsystem pixels:

1. core plasma
2. heating
3. magnets/driver
4. blanket/tritium
5. exhaust/divertor
6. balance of plant
7. controls

The tokamak composite is wired to the exact Tier-0 kernel. The other nine families are stubs: same roles, unmodeled quantities stay `null`, status `DISABLED_UNTIL_VALIDATED`.

Every quantity has exactly one writer. See `fusion_build/composites.py`.
