from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tradebot.domain import Candle, MarketId, Signal


@pytest.fixture
def candle_data():
    return dict(
        market=MarketId(venue="paper", symbol="SIM/USDT"),
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        close_time=datetime(2026, 1, 1, 1, tzinfo=UTC),
        open="100", high="110", low="90", close="105", volume="12.34567890123456789",
        final=True, source_sequence=1,
    )


def test_candle_preserves_decimal_precision(candle_data):
    candle = Candle(**candle_data)
    assert candle.volume == Decimal("12.34567890123456789")
    assert candle.close == Decimal("105")
    assert isinstance(candle.close, Decimal)


@pytest.mark.parametrize("field,value", [
    ("open", 100.1), ("open", True), ("open", "NaN"),
    ("open", "sNaN"), ("open", "Infinity"), ("open", "0"),
    ("volume", "-1"), ("volume", 0.1), ("high", "99"),
    ("low", "106"), ("close", "111"), ("low", "120"),
    ("final", "true"), ("source_sequence", True), ("source_sequence", -1),
    ("timestamp", datetime(2026, 1, 1)),
    ("close_time", datetime(2026, 1, 1, tzinfo=UTC)),
])
def test_invalid_candle_cannot_enter_domain(candle_data, field, value):
    candle_data[field] = value
    with pytest.raises(ValidationError):
        Candle(**candle_data)


def test_aware_timestamps_are_normalized_to_utc(candle_data):
    local = timezone(timedelta(hours=7))
    candle_data["timestamp"] = datetime(2026, 1, 1, 7, tzinfo=local)
    candle_data["close_time"] = datetime(2026, 1, 1, 8, tzinfo=local)
    candle = Candle(**candle_data)
    assert candle.timestamp == datetime(2026, 1, 1, tzinfo=UTC)
    assert candle.timestamp.tzinfo is UTC


def test_zero_volume_and_unfinished_candles_can_be_represented(candle_data):
    candle_data.update(volume="0", final=False)
    candle = Candle(**candle_data)
    assert candle.volume == Decimal("0")
    assert not candle.final


@pytest.mark.parametrize("symbol", ["", "sim/usdt", "SIM", "SIM/USDT:USDT", "SIM/SIM", "SIM /USDT"])
def test_market_requires_canonical_spot_symbol(symbol):
    with pytest.raises(ValidationError):
        MarketId(venue="paper", symbol=symbol)


def test_market_rejects_derivatives():
    with pytest.raises(ValidationError):
        MarketId(venue="paper", symbol="SIM/USDT", asset_class="futures")


def test_market_exposes_base_and_quote():
    market = MarketId(venue="paper", symbol="SIM/USDT")
    assert market.base == "SIM"
    assert market.quote == "USDT"


@pytest.fixture
def signal_data():
    return dict(
        strategy_id="trend", strategy_version="0.1.0",
        market=MarketId(venue="paper", symbol="SIM/USDT"), action="BUY",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        expiry=datetime(2026, 1, 1, 1, tzinfo=UTC),
        evidence=("closed-candle-cross",), stop="95.00000001",
    )


def test_signal_preserves_stop_precision(signal_data):
    assert Signal(**signal_data).stop == Decimal("95.00000001")


@pytest.mark.parametrize("field,value", [
    ("action", "SHORT"), ("action", "buy"), ("stop", 95.1),
    ("stop", "0"), ("stop", "NaN"), ("strategy_id", ""),
    ("timestamp", datetime(2026, 1, 1)),
    ("expiry", datetime(2026, 1, 1, tzinfo=UTC)),
    ("expiry", datetime(2025, 1, 1, tzinfo=UTC)),
])
def test_invalid_signal_is_rejected(signal_data, field, value):
    signal_data[field] = value
    with pytest.raises(ValidationError):
        Signal(**signal_data)


def test_signal_and_candle_reject_unknown_fields(candle_data, signal_data):
    with pytest.raises(ValidationError):
        Candle(**candle_data, bypass_risk=True)
    with pytest.raises(ValidationError):
        Signal(**signal_data, execute_now=True)
