#!/usr/bin/env python3
"""Compatibility re-export of the Tier-0 kernel now living in fusion_build.kernel.

The original oracle tests import this module from ``reference/``. The
implementation lives in the installable package so GitHub, the CLI, and the
workbench all share one kernel.
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from fusion_build.kernel import *  # noqa: F401,F403
from fusion_build.kernel import (  # noqa: F401
    ARC_ETA_TH,
    ARC_M,
    EU_DEMO_F_OTHER,
    EU_DEMO_P_TH_REF,
    HELIOS_ETA_TH,
    HELIOS_F_PUMP,
    HELIOS_M,
    HELIOS_P_FUS_REF,
    HELIOS_P_OTHER_REF,
    HELIOS_P_TH_REF,
    KEMBLETON_ETA_H,
    KEMBLETON_ETA_TH,
    KEMBLETON_F_PUMP,
    KEMBLETON_M,
    STANDING_CONFIGS,
    PlantLedgerConfig,
    alpha_heating_fraction,
    apply_writer_update,
    canonical_digest,
    confinement_perturbation_q,
    control_precision_df,
    effective_tritium_burn_fraction,
    fast_alpha_loss_q,
    fleet_aggregate_q,
    helium_ash_ignition_factor,
    knife_edge_sensitivity,
    make_fusion_pixel,
    min_q_sci_for_target_q_eng,
    plant_power_balance,
)

if __name__ == "__main__":
    import json
    from fractions import Fraction as F

    summary = {}
    for key, cfg in STANDING_CONFIGS.items():
        r = plant_power_balance(F(675), F(1000), cfg)
        summary[key] = {
            "config": cfg.name,
            "Q_sci": float(r["q_sci"]),
            "Q_eng": round(float(r["q_eng"]), 4),
            "Q_wall": round(float(r["q_wall"]), 4),
            "P_net_MW": round(float(r["p_net_mw"]), 2),
            "Q_eng_ceiling": round(float(r["q_eng_ceiling"]), 4),
        }
    print(json.dumps(summary, indent=2))
