"""Point-in-time validation. Invalid data never becomes a trading signal."""

from datetime import datetime, timedelta
from typing import Self

from pydantic import model_validator, ValidationError

from tradebot.domain import (
    Candle, DomainModel, MarketId, Name, PositiveAmount, UtcDatetime, utc_datetime,
)


def validate_candles(candles: list[Candle], *, interval: timedelta, now: datetime) -> list[str]:
    now = utc_datetime(now)
    if not isinstance(interval, timedelta) or interval <= timedelta(0):
        raise ValueError("Interval must be a positive timedelta")
    if not candles:
        return ["empty"]
    issues = []
    seen = set()
    previous = None
    market = None
    for index, item in enumerate(candles):
        try:
            candle = Candle.model_validate(item)
        except (ValidationError, ValueError):
            issues.append(f"invalid:{index}")
            continue
        if market is None:
            market = candle.market
        elif candle.market != market:
            issues.append(f"mixed_market:{index}")
        if not candle.final:
            issues.append(f"not_final:{index}")
        if candle.timestamp > now or candle.close_time > now:
            issues.append(f"future:{index}")
        if candle.close_time - candle.timestamp != interval:
            issues.append(f"interval:{index}")
        if candle.timestamp in seen:
            issues.append(f"duplicate:{index}")
        seen.add(candle.timestamp)
        if previous is not None:
            step = candle.timestamp - previous
            if step < timedelta(0):
                issues.append(f"out_of_order:{index}")
            elif step > interval:
                issues.append(f"gap:{index}")
            elif timedelta(0) < step < interval:
                issues.append(f"overlap:{index}")
        previous = candle.timestamp
    return issues


class MarketSnapshot(DomainModel):
    snapshot_id: Name
    market: MarketId
    candles: tuple[Candle, ...]
    bid: PositiveAmount
    ask: PositiveAmount
    available_at: UtcDatetime
    server_time: UtcDatetime

    @model_validator(mode="after")
    def validate_structure(self) -> Self:
        if self.bid > self.ask:
            raise ValueError("Crossed quote")
        if not self.candles or any(not item.final or item.market != self.market for item in self.candles):
            raise ValueError("Snapshot requires final candles for its own market")
        return self


def validate_snapshot(
    snapshot: MarketSnapshot, now: datetime, max_age_seconds: int,
    max_clock_drift_seconds: int = 5,
) -> bool:
    try:
        now = utc_datetime(now)
        if any(type(n) is not int or n < 0 for n in (max_age_seconds, max_clock_drift_seconds)):
            return False
        snapshot = MarketSnapshot.model_validate(snapshot)
        age = (now - snapshot.available_at).total_seconds()
        drift = abs((snapshot.server_time - now).total_seconds())
        if not 0 <= age <= max_age_seconds or drift > max_clock_drift_seconds:
            return False
        interval = snapshot.candles[0].close_time - snapshot.candles[0].timestamp
        if validate_candles(list(snapshot.candles), interval=interval, now=snapshot.available_at):
            return False
        # A fresh transport timestamp cannot make an old candle current.
        if now - snapshot.candles[-1].close_time > interval + timedelta(seconds=max_age_seconds):
            return False
        return True
    except (ValidationError, ValueError, TypeError, OverflowError):
        return False
