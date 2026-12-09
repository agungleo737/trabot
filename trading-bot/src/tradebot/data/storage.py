"""Lossless Parquet history with a required integrity manifest."""

from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
from typing import Iterable

import pyarrow as pa
import pyarrow.parquet as pq

from tradebot.domain import Candle, utc_datetime
from tradebot.data.validation import validate_candles


class DataStorageError(ValueError):
    """History unavailable, incomplete or invalid; do not use it."""


_SCHEMA = pa.schema([
    (name, pa.string()) for name in (
        "venue", "symbol", "asset_class", "timestamp", "close_time",
        "open", "high", "low", "close", "volume", "source_sequence",
    )
] + [("final", pa.bool_())])


def _facts(candles: list[Candle], interval: timedelta) -> dict:
    return {
        "format_version": 1, "rows": len(candles),
        "interval_seconds": int(interval.total_seconds()),
        "venue": candles[0].market.venue, "symbol": candles[0].market.symbol,
        "asset_class": candles[0].market.asset_class,
        "start": candles[0].timestamp.isoformat(),
        "end": candles[-1].close_time.isoformat(),
    }


def save_history(
    candles: Iterable[Candle], output: Path, *, interval: timedelta, now: datetime,
) -> Path:
    output = Path(output)
    sidecar = output.with_suffix(output.suffix + ".manifest.json")
    created_output = created_sidecar = False
    try:
        rows = [Candle.model_validate(item) for item in candles]
        now = utc_datetime(now)
        if interval.microseconds or validate_candles(rows, interval=interval, now=now):
            raise ValueError("Invalid historical sequence")
        if output.exists() or sidecar.exists():
            raise FileExistsError("History already exists")
        records = []
        for candle in rows:
            record = candle.model_dump(mode="json")
            record.update(record.pop("market"))
            record["source_sequence"] = str(record["source_sequence"])
            records.append(record)
        table = pa.Table.from_pylist(records, schema=_SCHEMA)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as handle:
            created_output = True
            pq.write_table(table, handle, compression="zstd")
            handle.flush()
            os.fsync(handle.fileno())
        manifest = _facts(rows, interval)
        manifest.update(sha256=hashlib.sha256(output.read_bytes()).hexdigest(), validated_as_of=now.isoformat())
        with sidecar.open("x", encoding="utf-8") as handle:
            created_sidecar = True
            json.dump(manifest, handle, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        return output
    except Exception:
        if created_sidecar:
            sidecar.unlink(missing_ok=True)
        if created_output:
            output.unlink(missing_ok=True)
        raise DataStorageError("History not saved: invalid input, existing output or storage failure") from None


def load_history(path: Path) -> list[Candle]:
    path = Path(path)
    sidecar = path.with_suffix(path.suffix + ".manifest.json")
    try:
        if sidecar.stat().st_size > 65536:
            raise ValueError("Oversized manifest")
        manifest = json.loads(sidecar.read_text(encoding="utf-8"))
        if any(type(manifest[name]) is not int or manifest[name] <= 0
               for name in ("format_version", "rows", "interval_seconds")):
            raise ValueError("Manifest integer metadata must be positive integers")
        payload = path.read_bytes()
        if hashlib.sha256(payload).hexdigest() != manifest["sha256"]:
            raise ValueError("Checksum mismatch")
        # Decode the verified snapshot, not a second, potentially changed file.
        table = pq.read_table(pa.BufferReader(payload))
        if not table.schema.equals(_SCHEMA):
            raise ValueError("Unexpected storage schema")
        candles = []
        for record in table.to_pylist():
            record["market"] = {key: record.pop(key) for key in ("venue", "symbol", "asset_class")}
            record["source_sequence"] = int(record["source_sequence"])
            candles.append(Candle.model_validate_json(json.dumps(record)))
        if type(manifest["interval_seconds"]) is not int or manifest["interval_seconds"] <= 0:
            raise ValueError("Invalid interval")
        interval = timedelta(seconds=manifest["interval_seconds"])
        now = utc_datetime(datetime.fromisoformat(manifest["validated_as_of"]))
        if validate_candles(candles, interval=interval, now=now):
            raise ValueError("Invalid stored history")
        expected = _facts(candles, interval)
        expected.update(sha256=manifest["sha256"], validated_as_of=now.isoformat())
        if manifest != expected:
            raise ValueError("Manifest metadata mismatch")
        return candles
    except Exception:
        raise DataStorageError("History unavailable or failed integrity validation") from None
