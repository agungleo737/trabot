from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
import json

import pytest
from pydantic import ValidationError

from tradebot.domain import Candle, MarketId
from tradebot.data.validation import MarketSnapshot, validate_candles, validate_snapshot
from tradebot.data.storage import DataStorageError, load_history, save_history


NOW = datetime(2026, 1, 1, 3, tzinfo=UTC)
HOUR = timedelta(hours=1)
MARKET = MarketId(venue="paper", symbol="SIM/USDT")


def candles():
    return [Candle(
        market=MARKET, timestamp=NOW - HOUR * (3 - i), close_time=NOW - HOUR * (2 - i),
        open="100", high="110", low="90", close="100.12345678901234567890123456789",
        volume="0.00000000000000000000000000001", final=True, source_sequence=i,
    ) for i in range(3)]


def snapshot(**changes):
    values = dict(snapshot_id="s1", market=MARKET, candles=tuple(candles()),
                  bid="100", ask="101", available_at=NOW, server_time=NOW)
    values.update(changes)
    return MarketSnapshot(**values)


def test_valid_final_candles_are_accepted():
    assert validate_candles(candles(), interval=HOUR, now=NOW) == []


@pytest.mark.parametrize("change,issue", [
    (lambda c: [c[0], c[0], c[1]], "duplicate"),
    (lambda c: [c[0], c[2]], "gap"),
    (lambda c: list(reversed(c)), "out_of_order"),
    (lambda c: [c[0].model_copy(update={"final": False})], "not_final"),
    (lambda c: [c[-1].model_copy(update={"close_time": NOW + HOUR})], "future"),
    (lambda c: [c[0].model_copy(update={"high": Decimal("1")})], "invalid"),
    (lambda c: [c[0], c[1].model_copy(update={"market": MarketId(venue="paper", symbol="OTHER/USDT")})], "mixed_market"),
])
def test_bad_sequences_are_flagged(change, issue):
    assert any(issue in item for item in validate_candles(change(candles()), interval=HOUR, now=NOW))


def test_empty_data_and_invalid_interval_are_rejected():
    assert "empty" in validate_candles([], interval=HOUR, now=NOW)
    with pytest.raises(ValueError):
        validate_candles(candles(), interval=timedelta(0), now=NOW)
    with pytest.raises(ValueError):
        validate_candles(candles(), interval=HOUR, now=NOW.replace(tzinfo=None))


def test_aware_source_timezone_is_normalized():
    source = candles()[0].model_dump()
    tz = timezone(timedelta(hours=7))
    source["timestamp"] = source["timestamp"].astimezone(tz)
    source["close_time"] = source["close_time"].astimezone(tz)
    assert validate_candles([Candle(**source)], interval=HOUR, now=NOW) == []


def test_quote_accepts_only_fresh_point_in_time_data():
    assert validate_snapshot(snapshot(), NOW, 30)
    assert not validate_snapshot(snapshot(available_at=NOW - timedelta(seconds=31)), NOW, 30)
    assert not validate_snapshot(snapshot(available_at=NOW + timedelta(seconds=1)), NOW, 30)
    assert not validate_snapshot(snapshot(server_time=NOW + timedelta(seconds=6)), NOW, 30)
    assert not validate_snapshot(snapshot(server_time=NOW - timedelta(seconds=6)), NOW, 30)
    assert not validate_snapshot(snapshot(), NOW.replace(tzinfo=None), 30)
    assert not validate_snapshot(snapshot(), NOW, -1)


def test_snapshot_does_not_accept_unavailable_or_unfinished_candles():
    assert not validate_snapshot(snapshot(available_at=NOW - timedelta(seconds=1)), NOW, 30)
    changed = candles()
    changed[-1] = changed[-1].model_copy(update={"final": False})
    with pytest.raises(ValidationError):
        snapshot(candles=tuple(changed))


def test_crossed_or_nonpositive_quotes_are_rejected():
    for change in ({"bid": "102", "ask": "101"}, {"bid": "0"}, {"ask": 100.1}):
        with pytest.raises(ValidationError):
            snapshot(**change)


def test_parquet_roundtrip_is_lossless_with_manifest(tmp_path):
    path = save_history(candles(), tmp_path / "data.parquet", interval=HOUR, now=NOW)
    assert path.read_bytes()[:4] == b"PAR1"
    assert load_history(path) == candles()
    manifest = json.loads(path.with_suffix(".parquet.manifest.json").read_text())
    assert manifest["rows"] == 3
    assert manifest["interval_seconds"] == 3600
    assert len(manifest["sha256"]) == 64
    assert manifest["symbol"] == "SIM/USDT"


def test_storage_does_not_overwrite_or_save_invalid_history(tmp_path):
    path = tmp_path / "data.parquet"
    save_history(candles(), path, interval=HOUR, now=NOW)
    before = path.read_bytes()
    with pytest.raises(DataStorageError):
        save_history(candles(), path, interval=HOUR, now=NOW)
    assert path.read_bytes() == before
    with pytest.raises(DataStorageError):
        save_history([candles()[0], candles()[2]], tmp_path / "bad.parquet", interval=HOUR, now=NOW)
    assert not (tmp_path / "bad.parquet").exists()


def test_corrupted_or_incomplete_data_is_rejected(tmp_path):
    path = save_history(candles(), tmp_path / "data.parquet", interval=HOUR, now=NOW)
    with path.open("ab") as handle:
        handle.write(b"corruption")
    with pytest.raises(DataStorageError):
        load_history(path)
    path.with_suffix(".parquet.manifest.json").unlink()
    with pytest.raises(DataStorageError):
        load_history(path)


def test_manifest_metadata_must_match_data(tmp_path):
    path = save_history(candles(), tmp_path / "data.parquet", interval=HOUR, now=NOW)
    manifest_path = path.with_suffix(".parquet.manifest.json")
    data = json.loads(manifest_path.read_text())
    data["rows"] = 99
    manifest_path.write_text(json.dumps(data))
    with pytest.raises(DataStorageError):
        load_history(path)


def test_parquet_roundtrip_ignores_hive_style_parent_directories(tmp_path):
    path = save_history(candles(), tmp_path / "batch=offline" / "data.parquet", interval=HOUR, now=NOW)
    assert load_history(path) == candles()


def test_parquet_decodes_the_same_bytes_that_passed_checksum(tmp_path, monkeypatch):
    import tradebot.data.storage as storage

    original = candles()
    changed = [Candle(**{**item.model_dump(), "close": "101"}) for item in original]
    path = save_history(original, tmp_path / "data.parquet", interval=HOUR, now=NOW)
    replacement = save_history(changed, tmp_path / "replacement.parquet", interval=HOUR, now=NOW)
    read_table = storage.pq.read_table

    def replace_file_before_decode(source, *args, **kwargs):
        # Exercise a real replacement between checksum and Parquet decoding.
        path.write_bytes(replacement.read_bytes())
        return read_table(source, *args, **kwargs)

    monkeypatch.setattr(storage.pq, "read_table", replace_file_before_decode)
    assert load_history(path) == original
    with pytest.raises(DataStorageError):
        load_history(path)


@pytest.mark.parametrize("field,value", [
    ("format_version", True), ("format_version", 1.0), ("rows", 3.0),
])
def test_manifest_integer_metadata_rejects_bool_and_float(tmp_path, field, value):
    path = save_history(candles(), tmp_path / "data.parquet", interval=HOUR, now=NOW)
    sidecar = path.with_suffix(".parquet.manifest.json")
    manifest = json.loads(sidecar.read_text(encoding="utf-8"))
    manifest[field] = value
    sidecar.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(DataStorageError):
        load_history(path)


@pytest.mark.parametrize("invalid_now", [None, "2026-01-01T03:00:00Z", 0, True])
def test_snapshot_rejects_non_datetime_clock_without_crashing(invalid_now):
    assert validate_snapshot(snapshot(), invalid_now, 30) is False


@pytest.mark.parametrize("invalid_now", [None, "2026-01-01T03:00:00Z", 0, True])
def test_candle_validation_rejects_non_datetime_clock(invalid_now):
    with pytest.raises(ValueError):
        validate_candles(candles(), interval=HOUR, now=invalid_now)
