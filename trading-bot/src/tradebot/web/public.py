"""Public-data presentation, independent of paper-account configuration."""

from collections.abc import Callable
from datetime import UTC, datetime

from tradebot.domain import utc_datetime
from tradebot.features import build_features
from tradebot.feeds.indodax import HOUR
from tradebot.feeds.polling import SnapshotPoller
from tradebot.web.service import DashboardService, empty_state, present_snapshot
from tradebot.technical import wait_summary


class PublicDashboardService:
    def __init__(self, poller: SnapshotPoller, *, clock: Callable[[], datetime] | None = None):
        self.poller = poller
        self.clock = clock or (lambda: datetime.now(UTC))

    @staticmethod
    def _unavailable(state: dict, reason: str) -> dict:
        state["connections"]["market"] = "unavailable"
        state["features"] = DashboardService._features(reason)
        state["technical_summary"] = wait_summary("source_unavailable").model_dump(mode="json")
        return state

    def state(self) -> dict:
        state = empty_state()
        state["feed"] = {"source": "indodax_public_rest", "symbol": "BTC/IDR", "timeframe": "1h",
                         "refresh_seconds": self.poller.interval_seconds}
        try:
            now = utc_datetime(self.clock())
            state["checked_at"] = now.isoformat()
        except (ValueError, TypeError, OverflowError):
            state["connections"]["backend"] = "clock_error"
            return self._unavailable(state, "invalid_clock")
        reading = self.poller.read(now=now)
        snapshot = reading.snapshot
        if snapshot is None:
            return self._unavailable(state, reading.reason or "source_unavailable")
        if snapshot.market.venue != "indodax" or snapshot.market.symbol != "BTC/IDR":
            return self._unavailable(state, "market_not_allowed")
        # The cache gate checked current freshness; calculate as of real receipt.
        features = build_features(snapshot, interval=HOUR, now=snapshot.available_at, max_age_seconds=60)
        if not features.points:
            return self._unavailable(state, features.reason_codes[0] if features.reason_codes else "invalid_source_data")
        return present_snapshot(state, snapshot, features, source="indodax_public_rest", timeframe="1h", now=now)
