"""Current research period, canonical numeric identity and selected experiment policy."""

from decimal import Decimal
from typing import Any

START = "2024-01-01T00:00:00Z"
END = "2026-11-01T00:00:00Z"


def normalized(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: normalized(item) for key, item in sorted(value.items())}
    if isinstance(value, (tuple, list)):
        return [normalized(item) for item in value]
    if isinstance(value, Decimal):
        text = format(value, "f")
        return text.rstrip("0").rstrip(".") if "." in text else text
    if isinstance(value, str):
        try:
            number = Decimal(value)
            if number.is_finite():
                return normalized(number)
        except ArithmeticError:
            pass
        return value
    return value


def research_scope_exclusion(values: dict[str, Any]) -> str | None:
    # Seminar version definitions reserve matched-notional sizing for V5/V6.
    if (
        values.get("strategy_id") == "bollinger_mr"
        and values.get("strategy_version") in ("v1", "v2", "v3", "v4")
        and Decimal(str(values.get("allocation_pct", 100))) != 100
    ):
        return "Historical sizing comparison outside the seminar's Bollinger V1-V4 scope"
    if values.get("strategy_id") == "rsi_macd" and values.get("strategy_version") in (
        "v4",
        "v5",
        "v6",
    ):
        mode = values.get("direction_mode")
        parameters = values.get("strategy_parameters", {})
        if (
            values["strategy_version"] in ("v5", "v6")
            and parameters.get("reentry_lock") != "short_only"
        ):
            return "V5/V6 follow-up experiments apply reentry locks to shorts only"
        directional = parameters.get("directional_protection")
        sides = (
            ("long", "short")
            if mode == "long_short"
            else (("long",) if mode == "long_only" else ("short",))
        )
        for side in sides:
            protection = directional.get(side, {}) if directional else values
            expected = (Decimal(4), Decimal(12)) if side == "long" else (Decimal(2), Decimal(4))
            actual = tuple(protection.get(key) for key in ("stop_loss_pct", "take_profit_pct"))
            if (
                any(value is None for value in actual)
                or tuple(map(Decimal, map(str, actual))) != expected
            ):
                return "Follow-up SL/TP is fixed: long 4/12 and short 2/4"
        if mode == "long_short" and not directional:
            return "Long-short follow-up experiments require separate long/short protection"
    return None
