"""One process-owned polling worker and a truthful in-memory snapshot cache."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
import threading

from tradebot.data.validation import MarketSnapshot, validate_candles, validate_snapshot
from tradebot.domain import utc_datetime
from tradebot.feeds.indodax import FeedError, HOUR


@dataclass(frozen=True)
class FeedReading:
    snapshot: MarketSnapshot | None
    reason: str | None


class SnapshotPoller:
    def __init__(self, fetch: Callable[[], MarketSnapshot], *, interval_seconds: int = 30):
        if type(interval_seconds) is not int or not 30 <= interval_seconds <= 3600:
            raise ValueError("Polling interval must be at least 30 seconds")
        self.fetch = fetch
        self.interval_seconds = interval_seconds
        self._lock = threading.Lock()
        self._fetch_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._reading = FeedReading(None, "not_connected")

    def poll_once(self) -> None:
        if self._stop.is_set() or not self._fetch_lock.acquire(blocking=False):
            return
        try:
            try:
                snapshot = MarketSnapshot.model_validate(self.fetch())
                reading = FeedReading(snapshot, None)
            except FeedError as exc:
                reading = FeedReading(None, exc.reason)
            except Exception:
                reading = FeedReading(None, "source_unavailable")
            with self._lock:
                if not self._stop.is_set():
                    self._reading = reading
        finally:
            self._fetch_lock.release()

    def read(self, *, now: datetime) -> FeedReading:
        with self._lock:
            reading = self._reading
        snapshot = reading.snapshot
        if snapshot is None:
            return reading
        try:
            now = utc_datetime(now)
            age = now - snapshot.available_at
            if age < timedelta(0):
                return FeedReading(None, "invalid_clock")
            if (age > timedelta(seconds=60)
                    or now - snapshot.candles[-1].close_time > HOUR + timedelta(seconds=60)):
                return FeedReading(None, "stale_data")
            # Drift belongs to receipt time, not the later time a tab reads cache.
            if (not validate_snapshot(snapshot, snapshot.available_at, 60, 5)
                    or validate_candles(list(snapshot.candles), interval=HOUR, now=snapshot.available_at)):
                return FeedReading(None, "invalid_source_data")
            return reading
        except (ValueError, TypeError, OverflowError, IndexError):
            return FeedReading(None, "invalid_clock")

    def _run(self) -> None:
        while not self._stop.is_set():
            self.poll_once()
            if self._stop.wait(self.interval_seconds):
                return

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            if self._stop.is_set():
                raise RuntimeError("Stopped feed cannot restart")
            self._thread = threading.Thread(target=self._run, name="TradebotPublicFeed", daemon=True)
            self._thread.start()

    def stop(self, *, timeout: float = 35) -> bool:
        self._stop.set()
        with self._lock:
            self._reading = FeedReading(None, "stopped")
            worker = self._thread
        if worker is not None:
            worker.join(timeout=timeout)
        return worker is None or not worker.is_alive()
