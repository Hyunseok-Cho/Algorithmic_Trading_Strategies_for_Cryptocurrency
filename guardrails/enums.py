"""Supported research vocabulary; declarations do not imply engine implementation."""

from enum import StrEnum, unique


@unique
class MarketType(StrEnum):
    SPOT = "spot"
    PERPETUAL = "perpetual"


@unique
class StrategyId(StrEnum):
    RSI = "rsi"
    MACD = "macd"
    RSI_MACD = "rsi_macd"
    BOLLINGER_MR = "bollinger_mr"


@unique
class DirectionMode(StrEnum):
    LONG_ONLY = "long_only"
    SHORT_ONLY = "short_only"
    LONG_SHORT = "long_short"


@unique
class FundingMode(StrEnum):
    STRICT = "strict"
    ASSUME_ZERO = "assume_zero"


@unique
class PositionSide(StrEnum):
    LONG = "long"
    SHORT = "short"


@unique
class OrderSide(StrEnum):
    BUY = "buy"
    SELL = "sell"
