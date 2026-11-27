"""Synthetic data/accounting demonstration, with no network or order submission."""

import argparse
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
import tempfile

from tradebot.config import load_settings
from tradebot.data.storage import load_history, save_history
from tradebot.data.validation import validate_candles
from tradebot.domain import Candle, MarketId
from tradebot.portfolio.ledger import Fill, Ledger


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", required=True, type=Path,
                        help="Artifact directory outside Git and cloud-sync folders")
    args = parser.parse_args()
    args.output_root.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="tradebot-offline-", dir=args.output_root)).resolve()
    settings = load_settings(Path(__file__).resolve().parents[1] / "configs" / "paper.yaml")
    market = MarketId(venue=settings.venue, symbol=settings.symbols[0])
    start = datetime(2026, 1, 1, tzinfo=UTC)
    interval = timedelta(hours=1)
    now = start + 3 * interval
    candles = [
        Candle(market=market, timestamp=start + i * interval,
               close_time=start + (i + 1) * interval, open=price,
               high=price, low=price, close=price, volume=Decimal("10"),
               final=True, source_sequence=i)
        for i, price in enumerate(map(Decimal, ("100", "101", "102")))
    ]
    issues = validate_candles(candles, interval=interval, now=now)
    if issues:
        raise RuntimeError("Synthetic historical sequence failed validation")
    history = save_history(candles, run / "history.parquet", interval=interval, now=now)
    loaded = load_history(history)
    if loaded != candles:
        raise RuntimeError("Historical roundtrip changed candle data")

    database = run / "account.sqlite3"
    ledger = Ledger(database, settings)
    ledger.transfer("demo-funding", market.quote, "1000", at=now)
    ledger.reserve_cash("demo-reservation", "demo-order", "150", at=now)
    ledger.apply_fill(Fill(
        venue_trade_id="demo-trade", order_id="demo-order", market=market,
        side="BUY", quantity=Decimal("1"), price=loaded[0].close, fee=Decimal("1"),
        fee_currency=market.quote, timestamp=now,
        reservation_id="demo-reservation",
    ))
    # Caller-supplied offline evidence, not confirmation from any real venue.
    ledger.release_reservation("demo-reservation", at=now, terminal_status="PAPER_CANCELLED")
    prices = {market.base: loaded[-1].close}
    snapshot = ledger.snapshot(prices, at=now)
    reopened = Ledger(database, settings)
    replayed = reopened.snapshot(prices, at=now)
    replay_matches = snapshot == replayed and ledger.audit() == reopened.audit()
    if not replay_matches:
        raise RuntimeError("Replayed account differs from original state")
    report = {
        "synthetic": True, "trading_enabled": False,
        "history_rows": len(loaded), "replay_matches": replay_matches,
        "equity": str(replayed.equity), "total_pnl": str(replayed.total_pnl),
        "available_cash": str(replayed.available_cash),
        "reserved_cash": str(replayed.reserved_cash),
        "realized_pnl": str(replayed.realized_pnl),
        "unrealized_pnl": str(replayed.unrealized_pnl),
        "event_count": replayed.event_count,
        "database": str(database), "history": str(history),
        "manifest": str(history.with_suffix(history.suffix + ".manifest.json")),
    }
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
