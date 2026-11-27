from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import sqlite3
from threading import Barrier

import pytest
from pydantic import ValidationError

from tradebot.config import Settings
from tradebot.domain import MarketId
from tradebot.portfolio.ledger import Fill, Ledger, LedgerError


AT = datetime(2026, 1, 1, tzinfo=UTC)
MARKET = MarketId(venue="paper", symbol="SIM/USDT")
D = Decimal


def new_ledger(path):
    return Ledger(path, Settings(symbols=["SIM/USDT"]), fee_currencies=("FEE",))


@pytest.fixture
def ledger(tmp_path):
    return new_ledger(tmp_path / "account.sqlite3")


def fund(ledger):
    ledger.transfer("funding", "USDT", "1000", at=AT)


def fill(trade_id="t1", **changes):
    values = dict(venue_trade_id=trade_id, order_id="o1", market=MARKET,
                  side="BUY", quantity="2", price="100", fee="0", fee_currency="USDT", timestamp=AT)
    values.update(changes)
    return Fill(**values)


def test_quote_fee_and_partial_sale_have_realized_and_unrealized_pnl(ledger):
    fund(ledger)
    assert ledger.apply_fill(fill(fee="1")) is True
    snap = ledger.snapshot({"SIM": "110"}, at=AT)
    assert snap.balances == {"USDT": D("799"), "SIM": D("2")}
    assert snap.equity == D("1019")
    assert snap.total_pnl == D("19")
    assert snap.realized_pnl == D("0")
    assert snap.unrealized_pnl == D("19")
    ledger.apply_fill(fill("t2", side="SELL", quantity="1", price="120", fee="1"))
    snap = ledger.snapshot({"SIM": "110"}, at=AT)
    assert snap.balances == {"USDT": D("918"), "SIM": D("1")}
    assert snap.realized_pnl == D("18.5")
    assert snap.unrealized_pnl == D("9.5")
    assert snap.total_pnl == D("28")


def test_base_currency_fee_reduces_net_acquired_quantity(ledger):
    fund(ledger)
    ledger.apply_fill(fill(fee="0.1", fee_currency="SIM"))
    snap = ledger.snapshot({"SIM": "100"}, at=AT)
    assert snap.balances["SIM"] == D("1.9")
    assert snap.total_pnl == D("-10")


def test_sell_with_base_fee_requires_quantity_plus_fee(ledger):
    fund(ledger)
    ledger.apply_fill(fill())
    ledger.apply_fill(fill("t2", side="SELL", quantity="1", price="120", fee="0.1", fee_currency="SIM"))
    snap = ledger.snapshot({"SIM": "100"}, at=AT)
    assert snap.balances == {"USDT": D("920"), "SIM": D("0.9")}
    assert snap.realized_pnl == D("10")
    assert snap.total_pnl == D("10")


def test_third_currency_fee_uses_funded_balance_and_explicit_valuation(ledger):
    fund(ledger)
    ledger.transfer("token-funding", "FEE", "10", at=AT, quote_price="2")
    ledger.apply_fill(fill(fee="1", fee_currency="FEE", fee_quote_rate="2"))
    snap = ledger.snapshot({"SIM": "100", "FEE": "2"}, at=AT)
    assert snap.balances == {"USDT": D("800"), "FEE": D("9"), "SIM": D("2")}
    assert snap.net_external_flow == D("1020")
    assert snap.total_pnl == D("-2")


def test_third_fee_disposal_gain_is_not_lost(ledger):
    fund(ledger)
    ledger.transfer("token-funding", "FEE", "10", at=AT, quote_price="2")
    ledger.apply_fill(fill())
    ledger.apply_fill(fill("t2", side="SELL", quantity="1", price="120", fee="1", fee_currency="FEE", fee_quote_rate="3"))
    snap = ledger.snapshot({"SIM": "100", "FEE": "3"}, at=AT)
    assert snap.realized_pnl == D("18")
    assert snap.unrealized_pnl == D("9")
    assert snap.total_pnl == D("27")


def test_external_cash_flows_are_not_profit(ledger):
    fund(ledger)
    ledger.transfer("deposit2", "USDT", "200", at=AT)
    ledger.transfer("withdraw", "USDT", "-100", at=AT)
    snap = ledger.snapshot({}, at=AT)
    assert snap.equity == D("1100")
    assert snap.net_external_flow == D("1100")
    assert snap.total_pnl == D("0")


def test_external_asset_withdrawal_preserves_existing_gain(ledger):
    ledger.transfer("asset-in", "SIM", "2", at=AT, quote_price="100")
    before = ledger.snapshot({"SIM": "110"}, at=AT)
    ledger.transfer("asset-out", "SIM", "-1", at=AT, quote_price="110")
    after = ledger.snapshot({"SIM": "110"}, at=AT)
    assert before.total_pnl == after.total_pnl == D("20")
    assert after.realized_pnl == D("10")
    assert after.unrealized_pnl == D("10")


def test_duplicate_numeric_values_ignore_insignificant_decimal_scale(ledger):
    ledger.transfer("funding", "USDT", "1000", at=AT)
    assert ledger.transfer("funding", "USDT", "1000.00", at=AT) is False
    ledger.apply_fill(fill())
    assert ledger.apply_fill(fill(quantity="2.00", price="100.0", fee="0.00")) is False
    assert len(ledger.audit()) == 2


def test_duplicate_ids_are_idempotent_but_conflicts_are_rejected(ledger):
    assert ledger.transfer("funding", "USDT", "1000", at=AT) is True
    assert ledger.transfer("funding", "USDT", "1000", at=AT) is False
    with pytest.raises(LedgerError):
        ledger.transfer("funding", "USDT", "2000", at=AT)
    assert ledger.apply_fill(fill()) is True
    assert ledger.apply_fill(fill()) is False
    with pytest.raises(LedgerError):
        ledger.apply_fill(fill(quantity="1"))
    assert len(ledger.audit()) == 2
    assert ledger.snapshot({"SIM": "100"}, at=AT).equity == D("1000")


@pytest.mark.parametrize("changes", [
    {"quantity": "11"},
    {"side": "SELL", "quantity": "1"},
    {"fee_currency": "FEE", "fee": "1", "fee_quote_rate": "2"},
    {"fee_currency": "FEE", "fee": "1"},
    {"fee_currency": "UNKNOWN", "fee": "1", "fee_quote_rate": "2"},
    {"fee_currency": "SIM", "fee": "2"},
    {"market": MarketId(venue="other", symbol="SIM/USDT")},
    {"market": MarketId(venue="paper", symbol="OTHER/USDT")},
])
def test_rejected_fills_are_atomic(ledger, changes):
    fund(ledger)
    before = ledger.audit()
    with pytest.raises(LedgerError):
        ledger.apply_fill(fill(**changes))
    assert ledger.audit() == before
    assert ledger.snapshot({}, at=AT).available_cash == D("1000")


def test_oversell_with_base_fee_and_missing_mark_prices_fail_closed(ledger):
    fund(ledger)
    ledger.apply_fill(fill())
    with pytest.raises(LedgerError):
        ledger.apply_fill(fill("t2", side="SELL", quantity="2", fee="0.1", fee_currency="SIM"))
    with pytest.raises(LedgerError):
        ledger.snapshot({}, at=AT)
    for price in ("0", "NaN", 100.1, True):
        with pytest.raises(LedgerError):
            ledger.snapshot({"SIM": price}, at=AT)


def test_reservation_partial_fill_and_confirmed_release(ledger):
    fund(ledger)
    ledger.reserve_cash("r1", "o1", "300", at=AT)
    ledger.reserve_cash("r2", "o2", "400", at=AT)
    assert ledger.snapshot({}, at=AT).available_cash == D("300")
    ledger.apply_fill(fill(quantity="1", fee="1", reservation_id="r1"))
    snap = ledger.snapshot({"SIM": "100"}, at=AT)
    assert snap.balances["USDT"] == D("899")
    assert snap.reserved_cash == D("599")
    assert snap.available_cash == D("300")
    with pytest.raises(LedgerError):
        ledger.release_reservation("r1", at=AT, terminal_status="UNKNOWN")
    ledger.release_reservation("r1", at=AT, terminal_status="PAPER_CANCELLED")
    assert ledger.snapshot({"SIM": "100"}, at=AT).available_cash == D("499")
    assert ledger.release_reservation("r1", at=AT, terminal_status="PAPER_CANCELLED") is False


def test_fill_cannot_spend_someone_elses_reservation(ledger):
    fund(ledger)
    ledger.reserve_cash("r1", "o1", "900", at=AT)
    before = ledger.audit()
    with pytest.raises(LedgerError):
        ledger.apply_fill(fill(order_id="o2"))
    with pytest.raises(LedgerError):
        ledger.apply_fill(fill(order_id="o2", reservation_id="r1"))
    with pytest.raises(LedgerError):
        ledger.transfer("withdraw", "USDT", "-101", at=AT)
    assert ledger.audit() == before


def test_oversized_reserved_fill_does_not_consume_other_funds(ledger):
    fund(ledger)
    ledger.reserve_cash("r1", "o1", "100", at=AT)
    with pytest.raises(LedgerError):
        ledger.apply_fill(fill(reservation_id="r1"))
    assert ledger.snapshot({}, at=AT).reserved_cash == D("100")


def test_reservation_ids_and_order_ids_cannot_be_reused(ledger):
    fund(ledger)
    assert ledger.reserve_cash("r1", "o1", "100", at=AT) is True
    assert ledger.reserve_cash("r1", "o1", "100", at=AT) is False
    with pytest.raises(LedgerError):
        ledger.reserve_cash("r1", "o1", "200", at=AT)
    with pytest.raises(LedgerError):
        ledger.reserve_cash("r2", "o1", "100", at=AT)


def test_two_connections_cannot_reserve_same_cash(tmp_path):
    path = tmp_path / "concurrent.sqlite3"
    first, second = new_ledger(path), new_ledger(path)
    fund(first)
    barrier = Barrier(2)
    def reserve(pair):
        ledger, name = pair
        barrier.wait(timeout=10)
        try:
            return ledger.reserve_cash(name, name, "700", at=AT)
        except LedgerError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(reserve, [(first, "a"), (second, "b")]))
    assert sorted(results) == [False, True]
    assert first.snapshot({}, at=AT).reserved_cash == D("700")
    assert first.snapshot({}, at=AT).available_cash == D("300")


def test_restart_replays_fills_and_reservations(tmp_path):
    path = tmp_path / "restart.sqlite3"
    original = new_ledger(path)
    fund(original)
    original.reserve_cash("r1", "o1", "300", at=AT)
    original.apply_fill(fill(quantity="1", reservation_id="r1"))
    restarted = new_ledger(path)
    assert restarted.snapshot({"SIM": "100"}, at=AT) == original.snapshot({"SIM": "100"}, at=AT)
    assert restarted.apply_fill(fill(quantity="1", reservation_id="r1")) is False


def test_full_sale_removes_all_remaining_basis_without_rounding_dust(ledger):
    fund(ledger)
    ledger.apply_fill(fill(quantity="3", price="1", fee="1"))
    ledger.apply_fill(fill("t2", side="SELL", quantity="1", price="2"))
    ledger.apply_fill(fill("t3", side="SELL", quantity="2", price="2"))
    snap = ledger.snapshot({}, at=AT)
    assert snap.balances.get("SIM", D("0")) == D("0")
    assert snap.total_pnl == snap.realized_pnl == D("2")
    assert snap.unrealized_pnl == D("0")


@pytest.mark.parametrize("changes", [
    {"quantity": 0.1}, {"quantity": "0"}, {"price": "NaN"},
    {"fee": "-1"}, {"timestamp": AT.replace(tzinfo=None)},
    {"quantity": "0.0000000000000000001"}, {"side": "SHORT"},
])
def test_fill_contract_rejects_invalid_inputs(changes):
    with pytest.raises(ValidationError):
        fill(**changes)


def test_append_only_audit_and_config_identity(tmp_path):
    path = tmp_path / "audit.sqlite3"
    ledger = new_ledger(path)
    fund(ledger)
    with closing(sqlite3.connect(path)) as connection:
        with pytest.raises(sqlite3.DatabaseError):
            connection.execute("DELETE FROM events")
    with pytest.raises(LedgerError):
        Ledger(path, Settings(symbols=["OTHER/USDT"]), fee_currencies=("FEE",))


def test_snapshot_cannot_be_backdated_before_ledger_state(ledger):
    fund(ledger)
    with pytest.raises(LedgerError):
        ledger.snapshot({}, at=AT - timedelta(seconds=1))


@pytest.mark.parametrize("invalid_at", [None, "2026-01-01T00:00:00Z", 0, True])
def test_snapshot_rejects_invalid_clock_with_ledger_error(ledger, invalid_at):
    fund(ledger)
    before = ledger.audit()
    with pytest.raises(LedgerError):
        ledger.snapshot({}, at=invalid_at)
    assert ledger.audit() == before
