"""Donchian extrema over an explicitly supplied completed-bar window."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class Channel:
    middle: Decimal
    lower: Decimal
    upper: Decimal


def donchian_channel(bars):
    """Include all supplied bars; callers exclude the signal bar for breakouts."""
    bars = tuple(bars)
    if not bars:
        raise ValueError("Donchian channel requires at least one bar")
    for bar in bars:
        if any(
            not isinstance(value, Decimal) or not value.is_finite() or value <= 0
            for value in (bar.high, bar.low)
        ) or bar.low > bar.high:
            raise ValueError("high/low must be finite positive Decimals with low <= high")
    upper = max(bar.high for bar in bars)
    lower = min(bar.low for bar in bars)
    return Channel((upper + lower) / 2, lower, upper)
