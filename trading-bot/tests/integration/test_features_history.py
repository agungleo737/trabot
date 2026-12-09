"""Exercise actual history artifacts, not a mock provider or price feed."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from tradebot.data.storage import load_history, save_history
from tradebot.data.validation import MarketSnapshot
from tradebot.domain import Candle, MarketId
from tradebot.features import build_features


def test_lossless_history_roundtrip_produces_known_technical_features(tmp_path):
    market = MarketId(venue="paper", symbol="SIM/USDT")
    start = datetime(2026, 1, 1, tzinfo=UTC)
    interval = timedelta(hours=1)
    candles = [
        Candle(
            market=market, timestamp=start + index * interval,
            close_time=start + (index + 1) * interval,
            open=Decimal(100 + index), high=Decimal(101 + index),
            low=Decimal(99 + index), close=Decimal(100 + index),
            volume=Decimal("10"), final=True, source_sequence=index,
        )
        for index in range(51)
    ]
    now = candles[-1].close_time
    artifact = tmp_path / "synthetic-candles.parquet"
    save_history(candles, artifact, interval=interval, now=now)
    loaded = load_history(artifact)
    snapshot = MarketSnapshot(
        snapshot_id="synthetic-parquet-feature-check", market=market,
        candles=tuple(loaded), bid=Decimal("149"), ask=Decimal("151"),
        available_at=now, server_time=now,
    )
    result = build_features(snapshot, interval=interval, now=now, max_age_seconds=60)
    assert artifact.is_file()
    assert artifact.with_suffix(".parquet.manifest.json").is_file()
    assert loaded == candles
    assert result.status == "READY"
    assert len(result.points) == 51
    assert result.points[-1].ema20 == pytest.approx(Decimal("140.5"), abs=Decimal("1e-70"))
    assert result.points[-1].ema50 == pytest.approx(Decimal("125.5"), abs=Decimal("1e-70"))
    assert result.points[-1].atr14 == Decimal("2")
