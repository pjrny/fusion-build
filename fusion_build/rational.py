"""Exact rational serialization helpers. Absent values stay None, never 0."""

from __future__ import annotations

from fractions import Fraction
from typing import Any, Optional, Union

NumberLike = Union[int, str, Fraction]


def to_fraction(val: NumberLike) -> Fraction:
    if isinstance(val, Fraction):
        return val
    if isinstance(val, int):
        return Fraction(val)
    if isinstance(val, str):
        return Fraction(val)
    raise TypeError(
        f"Tier-0 exact values must be int, str, or Fraction (got {type(val).__name__})"
    )


def frac_str(val: Optional[Fraction]) -> Optional[str]:
    """Serialize a Fraction as an exact rational string, or None if unmodeled."""
    if val is None:
        return None
    if not isinstance(val, Fraction):
        val = to_fraction(val)
    if val.denominator == 1:
        return str(val.numerator)
    return f"{val.numerator}/{val.denominator}"


def json_ready(value: Any) -> Any:
    """Recursively convert Fractions to exact strings; leave None untouched."""
    if value is None:
        return None
    if isinstance(value, Fraction):
        return frac_str(value)
    if isinstance(value, dict):
        return {str(k): json_ready(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(v) for v in value]
    return value
