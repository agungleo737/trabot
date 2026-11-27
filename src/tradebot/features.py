"""Versioned Python indicators, not a strategy, signal or trading permission."""

from datetime import datetime, timedelta
from decimal import (
    Context, Decimal, DecimalException, DivisionByZero, InvalidOperation,
    Overflow, ROUND_HALF_EVEN, localcontext,
)
from typing import Annotated, Literal

from pydantic import Field, ValidationError

from tradebot.data.validation import MarketSnapshot, validate_candles, validate_snapshot
from tradebot.domain import (
    Candle, DecimalValue, DomainModel, MarketId, Name, PositiveAmount,
    UtcDatetime, utc_datetime,
)


ReasonCode = Literal[
    "invalid_parameters", "invalid_snapshot", "invalid_history",
    "insufficient_history", "zero_atr", "numeric_error",
]


class FeaturePoint(DomainModel):
    timestamp: UtcDatetime
    close_time: UtcDatetime
    ema20: PositiveAmount | None
    ema50: PositiveAmount | None
    atr14: Annotated[DecimalValue, Field(ge=0)] | None


class FeatureSet(DomainModel):
    """READY describes feature warmup/validity only, never an approved action."""

    version: Literal["ema20-ema50-atr14-v1"] = "ema20-ema50-atr14-v1"
    status: Literal["READY", "WAIT"]
    reason_codes: tuple[ReasonCode, ...] = ()
    snapshot_id: Name | None = None
    market: MarketId | None = None
    available_at: UtcDatetime | None = None
    points: tuple[FeaturePoint, ...] = ()


def _wait(reason: ReasonCode) -> FeatureSet:
    # No raw validation input, prices or exception text escape a rejected boundary.
    return FeatureSet(status="WAIT", reason_codes=(reason,))


def _ema(closes: tuple[Decimal, ...], period: int) -> list[Decimal | None]:
    result: list[Decimal | None] = [None] * len(closes)
    if len(closes) < period:
        return result
    value = sum(closes[:period], Decimal(0)) / Decimal(period)
    result[period - 1] = value
    for index in range(period, len(closes)):
        value = value + (closes[index] - value) * Decimal(2) / Decimal(period + 1)
        result[index] = value
    return result


def _atr(candles: tuple[Candle, ...]) -> list[Decimal | None]:
    result: list[Decimal | None] = [None] * len(candles)
    if len(candles) < 15:
        return result
    ranges = [
        max(current.high - current.low,
            abs(current.high - previous.close), abs(current.low - previous.close))
        for previous, current in zip(candles, candles[1:])
    ]
    value = sum(ranges[:14], Decimal(0)) / Decimal(14)
    result[14] = value
    for index, true_range in enumerate(ranges[14:], start=15):
        value = (value * Decimal(13) + true_range) / Decimal(14)
        result[index] = value
    return result


def build_features(
    snapshot: MarketSnapshot, *, interval: timedelta, now: datetime,
    max_age_seconds: int, max_clock_drift_seconds: int = 5,
) -> FeatureSet:
    """Validate a point-in-time snapshot and calculate prefix-only EMA/ATR.

    Partial warmup values are retained for valid short history. Invalid input
    returns WAIT and no points. Availability is snapshot-level; per-candle
    historical publication times and execution eligibility are not inferred.
    """
    try:
        now = utc_datetime(now)
        if not isinstance(interval, timedelta) or interval <= timedelta(0):
            return _wait("invalid_parameters")
        if any(type(limit) is not int or limit < 0
               for limit in (max_age_seconds, max_clock_drift_seconds)):
            return _wait("invalid_parameters")
    except (ValueError, TypeError, OverflowError):
        return _wait("invalid_parameters")

    try:
        snapshot = MarketSnapshot.model_validate(snapshot)
    except (ValidationError, ValueError, TypeError, DecimalException, OverflowError):
        return _wait("invalid_snapshot")
    if not validate_snapshot(snapshot, now, max_age_seconds, max_clock_drift_seconds):
        return _wait("invalid_snapshot")
    if validate_candles(list(snapshot.candles), interval=interval, now=snapshot.available_at):
        return _wait("invalid_history")

    try:
        # Unspecified Context settings inherit mutable global DefaultContext.
        with localcontext(Context(
            prec=80, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999,
            capitals=1, clamp=0, flags=[],
            traps=[InvalidOperation, DivisionByZero, Overflow],
        )):
            closes = tuple(candle.close for candle in snapshot.candles)
            ema20 = _ema(closes, 20)
            ema50 = _ema(closes, 50)
            atr14 = _atr(snapshot.candles)
            points = tuple(
                FeaturePoint(
                    timestamp=candle.timestamp, close_time=candle.close_time,
                    ema20=ema20[index], ema50=ema50[index], atr14=atr14[index],
                )
                for index, candle in enumerate(snapshot.candles)
            )
            reason_codes: tuple[ReasonCode, ...] = ()
            if len(points) < 51:
                reason_codes = ("insufficient_history",)
            elif points[-1].atr14 == 0:
                reason_codes = ("zero_atr",)
            return FeatureSet(
                status="WAIT" if reason_codes else "READY", reason_codes=reason_codes,
                snapshot_id=snapshot.snapshot_id, market=snapshot.market,
                available_at=snapshot.available_at, points=points,
            )
    except (DecimalException, ValidationError, ValueError, OverflowError):
        return _wait("numeric_error")
