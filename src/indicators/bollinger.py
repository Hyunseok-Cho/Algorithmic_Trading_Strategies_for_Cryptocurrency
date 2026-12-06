"""SMA Bollinger Bands with population variance (ddof=0), using Decimal prices."""

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, localcontext


@dataclass(frozen=True, slots=True)
class Bands:
    middle: Decimal
    lower: Decimal
    upper: Decimal


def _positive_decimal(value: Decimal, name: str) -> None:
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise ValueError(f"{name} must be a finite positive Decimal")


def bollinger_bands(closes: Sequence[Decimal], deviations: Decimal = Decimal("2")) -> Bands:
    """Calculate one complete window; the caller explicitly selects its contents."""
    count = len(closes)
    if not 2 <= count <= 10000:
        raise ValueError("Bollinger window must contain 2 through 10000 closes")
    _positive_decimal(deviations, "deviations")
    for close in closes:
        _positive_decimal(close, "close")
    with localcontext() as context:
        context.prec = 50
        context.rounding = ROUND_HALF_EVEN
        middle = sum(closes, Decimal(0)) / count
        variance = sum(((close - middle) ** 2 for close in closes), Decimal(0)) / count
        width = deviations * variance.sqrt()
        return Bands(middle, middle - width, middle + width)


class BollingerBands:
    """Keep the most recent N closes; include the current close in its own band window."""

    def __init__(self, period: int = 20, deviations: Decimal = Decimal("2")) -> None:
        if type(period) is not int or not 2 <= period <= 10000:
            raise ValueError("Bollinger period must be an integer in [2, 10000]")
        _positive_decimal(deviations, "deviations")
        self.period = period
        self.deviations = deviations
        self._closes: deque[Decimal] = deque(maxlen=period)
        self.value: Bands | None = None

    @property
    def required_samples(self) -> int:
        return self.period

    def update(self, close: Decimal) -> Bands | None:
        # Reject invalid input before changing the rolling window or cached value.
        _positive_decimal(close, "close")
        self._closes.append(close)
        if len(self._closes) < self.period:
            return None
        self.value = bollinger_bands(tuple(self._closes), self.deviations)
        return self.value
