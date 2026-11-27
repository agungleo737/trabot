"""Feature behavior tests; all market observations are synthetic fixtures."""

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal, DefaultContext, Inexact, ROUND_UP, localcontext
from typing import Any

import pytest
from pydantic import ValidationError

from tradebot.data.validation import MarketSnapshot
from tradebot.domain import Candle, MarketId
from tradebot.features import build_features


D = Decimal
HOUR = timedelta(hours=1)
START = datetime(2026, 1, 1, tzinfo=UTC)
MARKET = MarketId(venue="paper", symbol="SIM/USDT")


def history(count=60, *, closes=None, flat=False):
    values = closes if closes is not None else [D(100 + i) for i in range(count)]
    width = D(0) if flat else D(1)
    return tuple(
        Candle(
            market=MARKET, timestamp=START + i * HOUR,
            close_time=START + (i + 1) * HOUR,
            open=price, high=price + width, low=price - width, close=price,
            volume=D("10"), final=True, source_sequence=i,
        )
        for i, price in enumerate(values)
    )


def snapshot_for(candles):
    return MarketSnapshot(
        snapshot_id="synthetic-features", market=MARKET, candles=candles,
        bid=D("99"), ask=D("101"),
        available_at=candles[-1].close_time, server_time=candles[-1].close_time,
    )


def calculate(snapshot, **overrides):
    options: dict[str, Any] = dict(interval=HOUR, now=snapshot.available_at, max_age_seconds=60)
    options.update(overrides)
    return build_features(snapshot, **options)


def test_mean_seeded_emas_use_all_prior_closes():
    result = calculate(snapshot_for(history(51)))
    assert result.status == "READY"
    assert result.reason_codes == ()
    assert result.points[18].ema20 is None
    assert result.points[19].ema20 == D("109.5")
    assert result.points[48].ema50 is None
    assert result.points[49].ema50 == D("124.5")
    assert result.points[49].ema20 == pytest.approx(D("139.5"), abs=D("1e-70"))
    assert result.points[50].ema20 == pytest.approx(D("140.5"), abs=D("1e-70"))
    assert result.points[50].ema50 == pytest.approx(D("125.5"), abs=D("1e-70"))
    assert result.points[13].atr14 is None
    assert result.points[14].atr14 == D("2")
    assert result.points[-1].atr14 == D("2")


@pytest.mark.parametrize("count", [1, 14, 19, 20, 49, 50])
def test_fewer_than_51_final_candles_wait(count):
    result = calculate(snapshot_for(history(count)))
    assert result.status == "WAIT"
    assert result.reason_codes == ("insufficient_history",)
    assert len(result.points) == count


def test_atr_uses_previous_close_for_gaps_and_wilder_smoothing():
    closes = [D("100")] * 51
    closes[15] = D("110")
    result = calculate(snapshot_for(history(closes=closes)))
    # First 14 true ranges are 2; upward/downward gaps each have TR=11.
    assert result.points[14].atr14 == D("2")
    assert result.points[15].atr14 == pytest.approx(
        D("2.6428571428571428571428571428571428571428571428571428571428571428571428571428571"),
        abs=D("1e-70"),
    )
    assert result.points[16].atr14 == pytest.approx(
        D("3.2397959183673469387755102040816326530612244897959183673469387755102040816326531"),
        abs=D("1e-70"),
    )


def test_nonlinear_prices_use_exponential_not_rolling_mean_updates():
    closes = [D("100")] * 51
    closes[20] = D("121")
    result = calculate(snapshot_for(history(closes=closes)))
    assert result.points[19].ema20 == D("100")
    assert result.points[20].ema20 == D("102")
    assert result.points[21].ema20 == pytest.approx(
        D("101.80952380952380952380952380952380952380952380952380952380952380952380952380952"),
        abs=D("1e-70"),
    )
    assert result.points[49].ema50 == D("100.42")
    assert result.points[50].ema50 == pytest.approx(
        D("100.40352941176470588235294117647058823529411764705882352941176470588235294117647"),
        abs=D("1e-70"),
    )


@pytest.mark.parametrize("age, expected", [(0, "READY"), (60, "READY"), (61, "WAIT")])
def test_transport_freshness_boundary_is_independent_of_clock_drift(age, expected):
    snapshot = snapshot_for(history(51))
    now = snapshot.available_at + timedelta(seconds=age)
    snapshot = snapshot.model_copy(update={"server_time": now})
    result = calculate(snapshot, now=now)
    assert result.status == expected
    if expected == "WAIT":
        assert result.reason_codes == ("invalid_snapshot",)
        assert result.points == ()


def test_zero_atr_waits_without_inventing_volatility():
    result = calculate(snapshot_for(history(closes=[D("100")] * 51, flat=True)))
    assert result.status == "WAIT"
    assert result.reason_codes == ("zero_atr",)
    assert result.points[-1].atr14 == D("0")


def test_result_retains_snapshot_lineage_and_is_immutable():
    snapshot = snapshot_for(history(51))
    result = calculate(snapshot)
    assert result.snapshot_id == snapshot.snapshot_id
    assert result.market == MARKET
    assert result.available_at == snapshot.available_at
    assert result.version == "ema20-ema50-atr14-v1"
    assert result.points[0].timestamp == START
    assert result.points[-1].close_time == snapshot.available_at
    with pytest.raises(ValidationError):
        result.status = "WAIT"
    with pytest.raises(ValidationError):
        result.points[-1].ema20 = D("1")
    assert snapshot.candles == history(51)


def test_appending_future_candles_never_changes_prefix_features():
    candles = history(65)
    full = calculate(snapshot_for(candles))
    for count in (1, 19, 20, 49, 50, 51, 60):
        prefix = calculate(snapshot_for(candles[:count]))
        assert prefix.points == full.points[:count]


def test_decimal_precision_and_rounding_do_not_depend_on_caller():
    snapshot = snapshot_for(history(65))
    expected = calculate(snapshot)
    with localcontext() as context:
        context.prec = 4
        context.rounding = ROUND_UP
        context.Emax = 5
        context.Emin = -5
        context.traps[Inexact] = True
        actual = calculate(snapshot)
        assert context.prec == 4
        assert context.rounding == ROUND_UP
    assert actual == expected


def test_fractional_price_digits_are_not_converted_to_float():
    closes = [D("100") + D(i) * D("0.000000000000000001") for i in range(51)]
    result = calculate(snapshot_for(history(closes=closes)))
    assert result.points[19].ema20 == D("100.0000000000000000095")
    assert result.points[-1].ema50 == pytest.approx(
        D("100.0000000000000000255"), abs=D("1e-70"),
    )


@pytest.mark.parametrize(
    "fault",
    ["duplicate", "gap", "overlap", "reverse", "mixed_market", "nonfinal", "future_candle",
     "stale", "future_availability", "clock_drift", "old_candles", "crossed", "empty", "bad_ohlc"],
)
def test_untrusted_or_unavailable_data_waits_without_feature_points(fault):
    snapshot = snapshot_for(history(51))
    candles = list(snapshot.candles)
    options = {}
    if fault == "duplicate":
        candles[25] = candles[24]
    elif fault == "gap":
        del candles[25]
    elif fault == "overlap":
        candles[25] = candles[25].model_copy(update={
            "timestamp": candles[25].timestamp + timedelta(minutes=30),
            "close_time": candles[25].close_time + timedelta(minutes=30),
        })
    elif fault == "reverse":
        candles[24], candles[25] = candles[25], candles[24]
    elif fault == "mixed_market":
        candles[25] = candles[25].model_copy(update={
            "market": MarketId(venue="paper", symbol="OTHER/USDT"),
        })
    elif fault == "nonfinal":
        candles[-1] = candles[-1].model_copy(update={"final": False})
    elif fault == "future_candle":
        candles[-1] = candles[-1].model_copy(update={
            "close_time": candles[-1].close_time + HOUR,
        })
    elif fault == "stale":
        options["now"] = snapshot.available_at + timedelta(seconds=61)
    elif fault == "future_availability":
        snapshot = snapshot.model_copy(update={"available_at": snapshot.available_at + timedelta(seconds=1)})
        options["now"] = snapshot.server_time
    elif fault == "clock_drift":
        snapshot = snapshot.model_copy(update={"server_time": snapshot.server_time - timedelta(seconds=6)})
    elif fault == "old_candles":
        clock = snapshot.available_at + HOUR + timedelta(seconds=61)
        snapshot = snapshot.model_copy(update={"available_at": clock, "server_time": clock})
    elif fault == "crossed":
        snapshot = snapshot.model_copy(update={"bid": D("102"), "ask": D("101")})
    elif fault == "empty":
        candles = []
    elif fault == "bad_ohlc":
        candles[25] = candles[25].model_copy(update={"high": D("1")})
    snapshot = snapshot.model_copy(update={"candles": tuple(candles)})
    result = calculate(snapshot, **options)
    assert result.status == "WAIT"
    assert result.points == ()
    assert result.reason_codes == ("invalid_snapshot",)


def test_expected_timeframe_is_not_silently_inferred_from_input():
    result = calculate(snapshot_for(history(51)), interval=timedelta(minutes=15))
    assert result.status == "WAIT"
    assert result.points == ()
    assert result.reason_codes == ("invalid_history",)


@pytest.mark.parametrize(
    "overrides",
    [{"interval": timedelta(0)}, {"interval": "1h"}, {"interval": True},
     {"max_age_seconds": -1}, {"max_age_seconds": True}, {"max_age_seconds": 60.0},
     {"max_clock_drift_seconds": -1}, {"max_clock_drift_seconds": False},
     {"now": datetime(2026, 1, 1)}, {"now": None}, {"now": "2026-01-01"}, {"now": True}],
)
def test_invalid_clock_or_limits_fail_closed(overrides):
    result = calculate(snapshot_for(history(51)), **overrides)
    assert result.status == "WAIT"
    assert result.points == ()
    assert result.reason_codes == ("invalid_parameters",)


def test_arithmetic_overflow_waits_instead_of_exposing_invalid_numbers():
    huge = D("1e999999")
    candles = tuple(c.model_copy(update={"open": huge, "high": huge, "low": huge, "close": huge})
                    for c in history(51))
    result = calculate(snapshot_for(candles))
    assert result.status == "WAIT"
    assert result.points == ()
    assert result.reason_codes == ("numeric_error",)


def test_malformed_input_does_not_echo_user_data():
    untrusted: Any = {"snapshot_id": "private-do-not-echo", "unexpected": "secret-placeholder"}
    result = build_features(
        untrusted,
        interval=HOUR, now=START, max_age_seconds=60,
    )
    assert result.status == "WAIT"
    assert result.points == ()
    assert result.reason_codes == ("invalid_snapshot",)
    assert "private-do-not-echo" not in result.model_dump_json()
    assert "secret-placeholder" not in result.model_dump_json()


@pytest.mark.parametrize("field", ["available_at", "server_time", "candle.timestamp", "candle.close_time"])
@pytest.mark.parametrize("extreme", [
    datetime.min.replace(tzinfo=timezone(timedelta(hours=1))),
    datetime.max.replace(tzinfo=timezone(timedelta(hours=-1))),
], ids=["utc-underflow", "utc-overflow"])
def test_utc_normalization_overflow_in_snapshot_returns_wait(field, extreme):
    snapshot = snapshot_for(history(51))
    now = snapshot.available_at
    if field.startswith("candle."):
        candles = list(snapshot.candles)
        candles[25] = candles[25].model_copy(update={field.split(".")[1]: extreme})
        snapshot = snapshot.model_copy(update={"candles": tuple(candles)})
    else:
        snapshot = snapshot.model_copy(update={field: extreme})
    result = calculate(snapshot, now=now)
    assert result.status == "WAIT"
    assert result.reason_codes == ("invalid_snapshot",)
    assert result.points == ()


def context_state(context):
    return (
        context.prec, context.rounding, context.Emin, context.Emax,
        context.capitals, context.clamp,
        tuple(context.flags.items()), tuple(context.traps.items()),
    )


@pytest.mark.parametrize("setting", ["inexact_trap", "exponent_floor", "exponent_ceiling"])
def test_global_decimal_defaults_cannot_change_feature_results(setting, monkeypatch):
    if setting == "exponent_floor":
        closes = [D("1e-70")] * 65
        closes[20] = D("1.21e-70")
        width = D("1e-72")
        candles = tuple(
            candle.model_copy(update={"open": close, "high": close + width,
                                      "low": close - width, "close": close})
            for candle, close in zip(history(65), closes)
        )
    else:
        closes = [D("100")] * 65
        closes[20] = D("121")
        candles = history(closes=closes)
    snapshot = snapshot_for(candles)
    expected = calculate(snapshot)
    assert expected.status == "READY"
    original_state = context_state(DefaultContext)
    with monkeypatch.context() as patcher:
        if setting == "inexact_trap":
            patcher.setitem(DefaultContext.traps, Inexact, True)
        elif setting == "exponent_floor":
            patcher.setattr(DefaultContext, "Emin", 0)
        else:
            patcher.setattr(DefaultContext, "Emax", 2)
        changed_state = context_state(DefaultContext)
        actual = calculate(snapshot)
        assert context_state(DefaultContext) == changed_state
    assert context_state(DefaultContext) == original_state
    assert actual == expected
