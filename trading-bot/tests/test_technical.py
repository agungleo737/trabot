"""Synthetic technical descriptions; no market performance or Claude claims."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal, DefaultContext, Inexact, ROUND_UP, localcontext

import pytest
from pydantic import ValidationError

from tradebot.data.validation import MarketSnapshot
from tradebot.domain import Candle, MarketId
from tradebot.features import build_features
from tradebot.technical import describe_technical, wait_summary


NOW = datetime(2026, 12, 5, 10, 30, tzinfo=UTC)
HOUR = timedelta(hours=1)


def inputs(kind="up", count=51):
    market = MarketId(venue="indodax", symbol="BTC/IDR")
    end = NOW.replace(minute=0)
    closes = [str(100 + i) for i in range(count)]
    if kind == "down": closes = [str(200 - i) for i in range(count)]
    if kind == "flat": closes = ["100"] * count
    if kind == "mixed": closes[-1] = "100"
    candles = tuple(Candle(market=market, timestamp=end - (count-i)*HOUR, close_time=end - (count-i-1)*HOUR,
        open=c, high=str(int(c)+1), low=str(int(c)-1), close=c, volume="10", final=True, source_sequence=i)
        for i,c in enumerate(closes))
    snapshot = MarketSnapshot(snapshot_id="synthetic-technical-test", market=market, candles=candles,
        bid="99", ask="151", available_at=NOW, server_time=NOW)
    features = build_features(snapshot, interval=HOUR, now=NOW, max_age_seconds=60)
    return snapshot, features


def report(kind="up", **kwargs):
    return describe_technical(*inputs(kind), interval=HOUR, now=NOW, **kwargs)


@pytest.mark.parametrize("kind,title", [("up","Susunan teknikal naik"),("down","Susunan teknikal turun"),
    ("flat","Harga dan EMA sejajar"),("mixed","Susunan teknikal campuran")])
def test_price_and_ema_relationships_are_descriptive_not_actions(kind,title):
    result = report(kind)
    assert result.status == "DESCRIPTIVE" and result.trend == kind
    assert result.title == title
    assert result.source == "python" and result.trading_enabled is False
    assert result.version == "technical-summary-v1"
    assert "bukan sinyal" in result.summary.lower()
    data = result.model_dump(mode="json")
    assert not {"action","quantity","confidence","model"}.intersection(data)


def test_known_indicators_and_derived_percent_have_explicit_evidence():
    result = report()
    evidence = {item.source_id:item for item in result.evidence}
    assert set(evidence)=={"price:close","feat:ema20","feat:ema50","feat:atr14","derived:atr_pct"}
    assert evidence["price:close"].value == Decimal("150")
    assert evidence["feat:ema20"].value == Decimal("140.5")
    assert evidence["feat:ema50"].value == Decimal("125.5")
    assert evidence["feat:atr14"].value == Decimal("2")
    assert str(evidence["derived:atr_pct"].value).startswith("1.3333333333333333333333333333")
    assert "1,33%" in result.summary
    assert result.snapshot_id == "synthetic-technical-test"
    assert result.candle_closed_at == datetime(2026,12,5,10,tzinfo=UTC)
    assert result.available_at == NOW and result.feature_version == "ema20-ema50-atr14-v1"
    assert all(isinstance(e["value"],str) for e in result.model_dump(mode="json")["evidence"])


def test_output_is_immutable():
    result=report()
    with pytest.raises(ValidationError): result.trend="down"
    with pytest.raises(ValidationError): result.evidence[0].value=Decimal("1")


@pytest.mark.parametrize("seconds,ready", [(-1,False),(0,True),(30,True),(60,True),(61,False)])
def test_current_cache_age_is_checked_without_rewriting_receipt(seconds,ready):
    snapshot,features=inputs()
    result=describe_technical(snapshot,features,interval=HOUR,now=NOW+timedelta(seconds=seconds))
    assert (result.status=="DESCRIPTIVE") is ready
    if ready: assert result.available_at == NOW
    else: assert not result.evidence and result.summary is None


@pytest.mark.parametrize("field,value", [("snapshot_id","another"),("market",MarketId(venue="paper",symbol="SIM/USDT")),
    ("available_at",NOW-timedelta(seconds=1)),("version","PRIVATE_SENTINEL"),("points",())])
def test_feature_metadata_mismatch_never_explains_another_snapshot(field,value):
    snapshot,features=inputs()
    bad=features.model_copy(update={field:value})
    result=describe_technical(snapshot,bad,interval=HOUR,now=NOW)
    assert result.status=="WAIT" and result.summary is None and result.evidence==()
    assert "PRIVATE_SENTINEL" not in result.model_dump_json()


def test_misaligned_feature_point_is_rejected():
    snapshot,features=inputs()
    point=features.points[-1].model_copy(update={"close_time":features.points[-1].close_time-HOUR})
    bad=features.model_copy(update={"points":features.points[:-1]+(point,)})
    assert describe_technical(snapshot,bad,interval=HOUR,now=NOW).status=="WAIT"


@pytest.mark.parametrize("count", [1,20,50])
def test_short_history_does_not_fabricate_a_description(count):
    snapshot,features=inputs(count=count)
    result=describe_technical(snapshot,features,interval=HOUR,now=NOW)
    assert result.status=="WAIT" and result.trend is None and result.evidence==()


def test_zero_atr_does_not_claim_readiness():
    snapshot,_=inputs("flat")
    snapshot=snapshot.model_copy(update={"candles":tuple(c.model_copy(update={"high":Decimal("100"),"low":Decimal("100")}) for c in snapshot.candles)})
    features=build_features(snapshot,interval=HOUR,now=NOW,max_age_seconds=60)
    result=describe_technical(snapshot,features,interval=HOUR,now=NOW)
    assert result.status=="WAIT" and result.evidence==()


@pytest.mark.parametrize("problem", ["drift","nonfinal","gap","old_candle","crossed","naive","overflow","float"])
def test_invalid_snapshot_and_clock_fail_closed(problem):
    snapshot,features=inputs()
    now=NOW
    if problem=="drift": snapshot=snapshot.model_copy(update={"server_time":NOW-timedelta(seconds=6)})
    elif problem=="nonfinal": snapshot=snapshot.model_copy(update={"candles":snapshot.candles[:-1]+(snapshot.candles[-1].model_copy(update={"final":False}),)})
    elif problem=="gap": snapshot=snapshot.model_copy(update={"candles":snapshot.candles[:5]+snapshot.candles[6:]})
    elif problem=="old_candle": snapshot=snapshot.model_copy(update={"candles":tuple(c.model_copy(update={"timestamp":c.timestamp-3*HOUR,"close_time":c.close_time-3*HOUR}) for c in snapshot.candles)})
    elif problem=="crossed": snapshot=snapshot.model_copy(update={"bid":Decimal("200")})
    elif problem=="naive": now=NOW.replace(tzinfo=None)
    elif problem=="overflow": now=datetime.min.replace(tzinfo=timezone(timedelta(hours=1)))
    elif problem=="float": snapshot=snapshot.model_copy(update={"bid":99.0})
    result=describe_technical(snapshot,features,interval=HOUR,now=now)
    assert result.status=="WAIT" and result.summary is None and result.evidence==()


@pytest.mark.parametrize("kwargs", [{"interval":timedelta(days=1)},{"interval":None},{"max_age_seconds":61},
    {"max_age_seconds":True},{"max_age_seconds":-1}])
def test_parameters_cannot_expand_freshness_or_timeframe(kwargs):
    snapshot,features=inputs()
    params={"interval":HOUR,"now":NOW,**kwargs}
    assert describe_technical(snapshot,features,**params).status=="WAIT"


def test_untrusted_reason_and_input_do_not_escape_public_fallback():
    result=describe_technical("PRIVATE_SENTINEL",None,interval=HOUR,now=NOW)
    assert result.status=="WAIT"
    assert "PRIVATE_SENTINEL" not in result.model_dump_json()
    assert "PRIVATE_SENTINEL" not in wait_summary("PRIVATE_SENTINEL").model_dump_json()


def test_decimal_caller_and_default_context_do_not_change_report():
    snapshot,features=inputs()
    expected=describe_technical(snapshot,features,interval=HOUR,now=NOW)
    original=DefaultContext.copy()
    try:
        DefaultContext.prec=4
        DefaultContext.Emax=2
        DefaultContext.rounding=ROUND_UP
        DefaultContext.traps[Inexact]=True
        with localcontext() as context:
            context.prec=4
            context.traps[Inexact]=True
            actual=describe_technical(snapshot,features,interval=HOUR,now=NOW)
        assert actual==expected
    finally:
        for name in ("prec","rounding","Emin","Emax","capitals","clamp"):
            setattr(DefaultContext,name,getattr(original,name))
        DefaultContext.traps=original.traps.copy()
        DefaultContext.flags=original.flags.copy()


def test_tiny_nonzero_atr_percent_is_not_displayed_as_zero():
    snapshot,features=inputs("flat")
    tiny=Decimal("0.001")
    # Feature input is the trusted Python producer contract, not LLM text.
    features=features.model_copy(update={"points":tuple(p.model_copy(update={"atr14":tiny}) for p in features.points)})
    result=describe_technical(snapshot,features,interval=HOUR,now=NOW)
    assert result.status=="DESCRIPTIVE" and "<0,01%" in result.summary
    assert result.evidence[-1].value==Decimal("0.001")


def test_unrepresentable_ratio_returns_wait_without_a_huge_public_string():
    snapshot,features=inputs("flat")
    huge=Decimal("1e999999")
    features=features.model_copy(update={"points":tuple(p.model_copy(update={"atr14":huge}) for p in features.points)})
    result=describe_technical(snapshot,features,interval=HOUR,now=NOW)
    assert result.status=="WAIT" and len(result.model_dump_json())<1000
