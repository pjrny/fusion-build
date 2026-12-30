"""Fusion Build: exact Tier-0 kernel, pixel hypergraph, and comparable exports."""

from fusion_build.kernel import (
    STANDING_CONFIGS,
    alpha_heating_fraction,
    canonical_digest,
    plant_power_balance,
)

__version__ = "0.3.0"
__all__ = [
    "STANDING_CONFIGS",
    "alpha_heating_fraction",
    "canonical_digest",
    "plant_power_balance",
    "__version__",
]
