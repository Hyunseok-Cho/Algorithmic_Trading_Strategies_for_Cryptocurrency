"""Reusable validated domain types; use them through Pydantic models/adapters."""

from decimal import Decimal
from typing import Annotated

from pydantic import Field

Leverage = Annotated[int, Field(strict=True, ge=1, le=5)]
NonNegativeInt = Annotated[int, Field(strict=True, ge=0)]
PositiveAmount = Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
NonNegativeAmount = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]
FeeRate = Annotated[Decimal, Field(ge=0, lt=1, allow_inf_nan=False)]
AllocationPercent = Annotated[Decimal, Field(gt=0, le=100, allow_inf_nan=False)]
RiskPercent = Annotated[Decimal, Field(gt=0, lt=100, allow_inf_nan=False)]
SlippageBps = Annotated[Decimal, Field(ge=0, lt=10000, allow_inf_nan=False)]

FiniteDecimal = Annotated[Decimal, Field(allow_inf_nan=False)]
