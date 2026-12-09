"""Deterministic indicator descriptions, not Claude output or trade signals."""

from datetime import datetime, timedelta
from decimal import Context, Decimal, DecimalException, DivisionByZero, InvalidOperation, Overflow, ROUND_HALF_EVEN, localcontext
from typing import Annotated, Literal, cast

from pydantic import Field, ValidationError

from tradebot.data.validation import MarketSnapshot, validate_candles, validate_snapshot
from tradebot.domain import DecimalValue, DomainModel, MarketId, Name, UtcDatetime, utc_datetime
from tradebot.features import FeatureSet


Reason = Literal["not_connected", "invalid_parameters", "invalid_snapshot", "invalid_features",
                 "feature_mismatch", "not_ready", "stale_data", "numeric_error", "source_unavailable"]
REASONS = {"not_connected", "invalid_parameters", "invalid_snapshot", "invalid_features", "feature_mismatch",
           "not_ready", "stale_data", "numeric_error", "source_unavailable"}


EvidenceId = Literal["price:close", "feat:ema20", "feat:ema50", "feat:atr14", "derived:atr_pct"]


class TechnicalEvidence(DomainModel):
    source_id: EvidenceId
    value: Annotated[DecimalValue, Field(gt=0)]
    unit: Literal["quote", "percent"]


class TechnicalSummary(DomainModel):
    version: Literal["technical-summary-v1"] = "technical-summary-v1"
    source: Literal["python"] = "python"
    trading_enabled: Literal[False] = False
    status: Literal["DESCRIPTIVE", "WAIT"]
    reason_codes: tuple[Reason, ...] = ()
    trend: Literal["up", "down", "flat", "mixed"] | None = None
    title: Annotated[str, Field(max_length=80)] | None = None
    summary: Annotated[str, Field(max_length=512)] | None = None
    snapshot_id: Name | None = None
    market: MarketId | None = None
    feature_version: Literal["ema20-ema50-atr14-v1"] | None = None
    available_at: UtcDatetime | None = None
    candle_closed_at: UtcDatetime | None = None
    evidence: tuple[TechnicalEvidence, ...] = ()


def wait_summary(reason: str) -> TechnicalSummary:
    return TechnicalSummary(status="WAIT", reason_codes=(cast(Reason, reason) if reason in REASONS else "invalid_snapshot",))


def describe_technical(
    snapshot: MarketSnapshot, features: FeatureSet, *, interval: timedelta,
    now: datetime, max_age_seconds: int = 60,
) -> TechnicalSummary:
    """Describe trusted Python features only after identity/time alignment checks."""
    try:
        now = utc_datetime(now)
        if interval not in (timedelta(minutes=15), timedelta(hours=1)):
            return wait_summary("invalid_parameters")
        if type(max_age_seconds) is not int or not 0 <= max_age_seconds <= 60:
            return wait_summary("invalid_parameters")
    except (ValueError, TypeError, OverflowError):
        return wait_summary("invalid_parameters")
    try:
        snapshot = MarketSnapshot.model_validate(snapshot)
    except (ValidationError, ValueError, TypeError, OverflowError, DecimalException):
        return wait_summary("invalid_snapshot")
    try:
        age = now - snapshot.available_at
        if not timedelta(0) <= age <= timedelta(seconds=max_age_seconds):
            return wait_summary("stale_data")
        if (now - snapshot.candles[-1].close_time > interval + timedelta(seconds=max_age_seconds)
                or not validate_snapshot(snapshot, snapshot.available_at, max_age_seconds, 5)
                or validate_candles(list(snapshot.candles), interval=interval, now=snapshot.available_at)):
            return wait_summary("invalid_snapshot")
        features = FeatureSet.model_validate(features)
    except (ValidationError, ValueError, TypeError, OverflowError, DecimalException, IndexError):
        return wait_summary("invalid_features")
    if (features.snapshot_id != snapshot.snapshot_id or features.market != snapshot.market
            or features.available_at != snapshot.available_at or len(features.points) != len(snapshot.candles)
            or any(p.timestamp != c.timestamp or p.close_time != c.close_time
                   for p,c in zip(features.points, snapshot.candles))):
        return wait_summary("feature_mismatch")
    if features.status != "READY" or features.reason_codes or len(features.points) < 51:
        return wait_summary("not_ready")
    point = features.points[-1]
    if point.ema20 is None or point.ema50 is None or point.atr14 is None or point.atr14 <= 0:
        return wait_summary("not_ready")
    try:
        with localcontext(Context(prec=80, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999,
                                  capitals=1, clamp=0, flags=[], traps=[InvalidOperation, DivisionByZero, Overflow])):
            close = snapshot.candles[-1].close
            ema20, ema50, atr = point.ema20, point.ema50, point.atr14
            trend = ("up" if close > ema20 > ema50 else "down" if close < ema20 < ema50
                     else "flat" if close == ema20 == ema50 else "mixed")
            title = {"up":"Susunan teknikal naik", "down":"Susunan teknikal turun",
                     "flat":"Harga dan EMA sejajar", "mixed":"Susunan teknikal campuran"}[trend]
            relation = lambda left,right: "di atas" if left>right else "di bawah" if left<right else "sama dengan"
            percent = atr / close * Decimal(100)
            shown = "<0,01" if 0 < percent < Decimal("0.01") else format(percent.quantize(Decimal("0.01")), ".2f").replace(".", ",")
            text = (f"Close {relation(close,ema20)} EMA20 dan {relation(close,ema50)} EMA50. "
                    f"EMA20 {relation(ema20,ema50)} EMA50. ATR14 setara {shown}% dari close. "
                    "Ini deskripsi indikator, bukan sinyal atau prediksi harga.")
            evidence = tuple(TechnicalEvidence(source_id=cast(EvidenceId,key), value=value, unit="percent" if key=="derived:atr_pct" else "quote")
                             for key,value in (("price:close",close),("feat:ema20",ema20),("feat:ema50",ema50),
                                               ("feat:atr14",atr),("derived:atr_pct",percent)))
            return TechnicalSummary(status="DESCRIPTIVE", trend=trend, title=title, summary=text,
                                    snapshot_id=snapshot.snapshot_id, market=snapshot.market, feature_version=features.version,
                                    available_at=snapshot.available_at, candle_closed_at=point.close_time, evidence=evidence)
    except (DecimalException, ValidationError, ValueError, OverflowError):
        return wait_summary("numeric_error")
