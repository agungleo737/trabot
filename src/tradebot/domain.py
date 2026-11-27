"""Immutable spot-market contracts; no order execution capabilities."""

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field,
    StringConstraints, model_validator,
)


def exact_decimal(value: object) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValueError("Use a decimal string, integer or Decimal, never float")
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise ValueError("Invalid decimal value") from None
    if not number.is_finite():
        raise ValueError("Decimal must be finite")
    return number


def utc_datetime(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timezone-aware datetime required")
    return value.astimezone(UTC)


def distinct_assets(value: str) -> str:
    base, quote = value.split("/")
    if base == quote:
        raise ValueError("Base and quote must differ")
    return value


DecimalValue = Annotated[Decimal, BeforeValidator(exact_decimal)]
PositiveAmount = Annotated[DecimalValue, Field(gt=0)]
UtcDatetime = Annotated[datetime, AfterValidator(utc_datetime)]
Symbol = Annotated[
    str,
    StringConstraints(pattern=r"^[A-Z0-9]{1,20}/[A-Z0-9]{1,20}$"),
    AfterValidator(distinct_assets),
]
Name = Annotated[str, StringConstraints(min_length=1, max_length=128, strip_whitespace=True)]


class DomainModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True,
        hide_input_in_errors=True, revalidate_instances="always",
    )


class MarketId(DomainModel):
    venue: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
    symbol: Symbol
    asset_class: Literal["spot"] = "spot"

    @property
    def base(self) -> str:
        return self.symbol.split("/")[0]

    @property
    def quote(self) -> str:
        return self.symbol.split("/")[1]


class Candle(DomainModel):
    market: MarketId
    timestamp: UtcDatetime
    close_time: UtcDatetime
    open: PositiveAmount
    high: PositiveAmount
    low: PositiveAmount
    close: PositiveAmount
    volume: Annotated[DecimalValue, Field(ge=0)]
    final: bool
    source_sequence: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def validate_candle(self) -> Self:
        if self.close_time <= self.timestamp:
            raise ValueError("Candle close_time must follow timestamp")
        if not self.low <= self.open <= self.high or not self.low <= self.close <= self.high:
            raise ValueError("OHLC values are inconsistent")
        return self


class Signal(DomainModel):
    strategy_id: Name
    strategy_version: Name
    market: MarketId
    action: Literal["BUY", "SELL", "WAIT"]
    timestamp: UtcDatetime
    expiry: UtcDatetime
    evidence: tuple[Name, ...] = ()
    stop: PositiveAmount | None = None

    @model_validator(mode="after")
    def validate_expiry(self) -> Self:
        if self.expiry <= self.timestamp:
            raise ValueError("Signal expiry must follow timestamp")
        return self


class RiskPolicy(DomainModel):
    # Paper test ceilings, not approved limits for real capital.
    risk_per_trade: Annotated[DecimalValue, Field(gt=0, le=Decimal("0.0025"))] = Decimal("0.0025")
    max_asset_notional: Annotated[DecimalValue, Field(gt=0, le=Decimal("0.10"))] = Decimal("0.10")
    max_total_notional: Annotated[DecimalValue, Field(gt=0, le=Decimal("0.20"))] = Decimal("0.20")
    max_positions: Annotated[int, Field(ge=1, le=2)] = 2
    daily_loss_cap: Annotated[DecimalValue, Field(gt=0, le=Decimal("0.01"))] = Decimal("0.01")
    drawdown_limit: Annotated[DecimalValue, Field(gt=0, le=Decimal("0.05"))] = Decimal("0.05")
    policy_version: Name = "paper-v1"

    @model_validator(mode="after")
    def validate_exposure(self) -> Self:
        if self.max_asset_notional > self.max_total_notional:
            raise ValueError("Asset notional cannot exceed total notional")
        if self.risk_per_trade > self.max_asset_notional:
            raise ValueError("Trade risk cannot exceed asset notional")
        return self
