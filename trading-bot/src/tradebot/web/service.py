"""Read-only dashboard state backed by the existing snapshot boundary."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import DecimalException
import json
from pathlib import Path

from pydantic import ValidationError

from tradebot.config import Settings
from tradebot.data.validation import MarketSnapshot
from tradebot.domain import utc_datetime
from tradebot.features import FeatureSet, build_features
from tradebot.technical import describe_technical, wait_summary


MAX_SNAPSHOT_BYTES = 2_000_000
MAX_CANDLES = 2_000
DISPLAY_CANDLES = 120


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ValueError("Non-finite JSON number")


def empty_state() -> dict:
    return {
        "trading_enabled": False, "checked_at": None,
        "connections": {"backend": "ready", "market": "disconnected",
                        "claude": "disconnected", "telegram": "disconnected"},
        "market": None,
        "features": {"version": FeatureSet(status="WAIT").version, "status": "WAIT",
                     "reason_codes": ["not_connected"], "latest": None, "series": []},
        "analysis": {"status": "unavailable", "summary": None},
        "technical_summary": wait_summary("not_connected").model_dump(mode="json"),
    }


def present_snapshot(state: dict, snapshot: MarketSnapshot, features: FeatureSet, *, source: str, timeframe: str, now: datetime) -> dict:
    points = [point.model_dump(mode="json") for point in features.points[-DISPLAY_CANDLES:]]
    state["connections"]["market"] = source
    state["market"] = {
        "source": source, "snapshot_id": snapshot.snapshot_id,
        "symbol": snapshot.market.symbol, "venue": snapshot.market.venue,
        "timeframe": timeframe, "available_at": snapshot.available_at.isoformat(),
        "total_candles": len(snapshot.candles),
        "candles": [candle.model_dump(mode="json", exclude={"market", "source_sequence", "final"})
                    for candle in snapshot.candles[-DISPLAY_CANDLES:]],
    }
    state["features"] = {
        "version": features.version, "status": features.status,
        "reason_codes": list(features.reason_codes), "latest": points[-1], "series": points,
    }
    interval = {"15m": timedelta(minutes=15), "1h": timedelta(hours=1)}[timeframe]
    state["technical_summary"] = describe_technical(snapshot, features, interval=interval, now=now).model_dump(mode="json")
    return state


class DashboardService:
    def __init__(
        self, settings: Settings, snapshot_path: Path | None = None, *,
        clock: Callable[[], datetime] | None = None,
    ):
        self.settings = Settings.model_validate(settings)
        self.snapshot_path = Path(snapshot_path) if snapshot_path is not None else None
        self.clock = clock or (lambda: datetime.now(UTC))

    @staticmethod
    def _features(reason: str) -> dict:
        return {
            "version": FeatureSet(status="WAIT").version,
            "status": "WAIT", "reason_codes": [reason], "latest": None, "series": [],
        }

    def _rejected(self, state: dict, reason: str) -> dict:
        state["connections"]["market"] = "rejected"
        state["features"] = self._features(reason)
        state["technical_summary"] = wait_summary("invalid_snapshot").model_dump(mode="json")
        return state

    def state(self) -> dict:
        state = empty_state()
        try:
            now = utc_datetime(self.clock())
            state["checked_at"] = now.isoformat()
        except (ValueError, TypeError, OverflowError):
            state["connections"]["backend"] = "clock_error"
            return self._rejected(state, "invalid_clock")
        if self.snapshot_path is None:
            return state
        try:
            with self.snapshot_path.open("rb") as handle:
                raw = handle.read(MAX_SNAPSHOT_BYTES + 1)
            if len(raw) > MAX_SNAPSHOT_BYTES:
                return self._rejected(state, "snapshot_too_large")
            document = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
            if not isinstance(document, dict) or not isinstance(document.get("candles"), list):
                return self._rejected(state, "invalid_snapshot")
            if len(document["candles"]) > MAX_CANDLES:
                return self._rejected(state, "too_many_candles")
            snapshot = MarketSnapshot.model_validate_json(raw)
            if not self.settings.allows_market(snapshot.market):
                return self._rejected(state, "market_not_allowed")
            interval = {"15m": timedelta(minutes=15), "1h": timedelta(hours=1)}[self.settings.timeframe]
            features = build_features(snapshot, interval=interval, now=now, max_age_seconds=60)
            if not features.points:
                reason = features.reason_codes[0] if features.reason_codes else "invalid_snapshot"
                return self._rejected(state, reason)
        except (OSError, UnicodeError, ValueError, TypeError, ValidationError,
                DecimalException, OverflowError, RecursionError):
            return self._rejected(state, "invalid_snapshot")
        return present_snapshot(state, snapshot, features, source="local_snapshot", timeframe=self.settings.timeframe, now=now)
