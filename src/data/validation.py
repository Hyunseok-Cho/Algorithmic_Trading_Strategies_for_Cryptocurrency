"""UTC hourly coverage validation shared by collection and persistence."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from guardrails.errors import DataValidationError
from guardrails.models import Candle, FundingRate

HOUR = timedelta(hours=1)


def utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise DataValidationError("Timestamps must include a timezone")
    return value.astimezone(UTC)


def time_range(start: datetime, end: datetime, *, hourly: bool = True) -> tuple[datetime, datetime]:
    start, end = utc(start), utc(end)
    if start >= end:
        raise DataValidationError("Expected start < end (exclusive)")
    if hourly and any(t.minute or t.second or t.microsecond for t in (start, end)):
        raise DataValidationError("Candle boundaries must align to UTC hours")
    return start, end


def validate_candles(
    candles: Sequence[Candle], start: datetime, end: datetime, *, complete: bool = True
) -> None:
    start, end = time_range(start, end)
    previous: datetime | None = None
    for candle in candles:
        time = candle.time
        if time.minute or time.second or time.microsecond or not start <= time < end:
            raise DataValidationError("Candle timestamp is unaligned or outside the range")
        if previous is not None and time <= previous:
            raise DataValidationError("Candle timestamps must be unique and ascending")
        previous = time
    if complete:
        expected = (end - start) // HOUR
        if len(candles) != expected:
            raise DataValidationError(
                f"Incomplete hourly coverage: expected {expected}, got {len(candles)}"
            )


def validate_funding(
    rates: Sequence[FundingRate],
    start: datetime,
    end: datetime,
    *,
    expected_times: Sequence[datetime] | None = None,
) -> None:
    start, end = time_range(start, end, hourly=False)
    times = tuple(rate.time for rate in rates)
    if times != tuple(sorted(set(times))) or any(not start <= t < end for t in times):
        raise DataValidationError("Funding events must be unique, ascending, and inside the range")
    if expected_times is not None:
        expected = tuple(utc(t) for t in expected_times)
        if expected != tuple(sorted(set(expected))) or any(not start <= t < end for t in expected):
            raise DataValidationError("Expected funding schedule is invalid")
        if times != expected:
            raise DataValidationError(
                "Funding history does not match the explicit expected schedule"
            )
