"""Transactional, replayable accounting for a bounded OFFLINE paper account."""

from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, DecimalException, localcontext
import json
from pathlib import Path
import sqlite3
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, TypeAdapter, ValidationError

from tradebot.config import Settings
from tradebot.domain import DecimalValue, DomainModel, MarketId, Name, UtcDatetime, utc_datetime


D = Decimal
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]{1,20}$")]
Amount = Annotated[DecimalValue, Field(max_digits=38, decimal_places=18)]
Positive = Annotated[Amount, Field(gt=0)]
Nonnegative = Annotated[Amount, Field(ge=0)]
_PRICE = TypeAdapter(Positive)
_CURRENCY = TypeAdapter(Currency)


class LedgerError(ValueError):
    """Rejected accounting operation; caller must not assume it was applied."""


class Fill(DomainModel):
    venue_trade_id: Name
    order_id: Name
    market: MarketId
    side: Literal["BUY", "SELL"]
    quantity: Positive
    price: Positive
    fee: Nonnegative = D("0")
    fee_currency: Currency
    fee_quote_rate: Positive | None = None
    timestamp: UtcDatetime
    reservation_id: Name | None = None


class _Transfer(DomainModel):
    event_id: Name
    currency: Currency
    amount: Amount
    quote_price: Positive
    at: UtcDatetime


class _Reserve(DomainModel):
    reservation_id: Name
    order_id: Name
    amount: Positive
    at: UtcDatetime


class _Release(DomainModel):
    reservation_id: Name
    terminal_status: Literal["PAPER_FILLED", "PAPER_CANCELLED", "PAPER_EXPIRED", "PAPER_REJECTED"]
    at: UtcDatetime


@dataclass(frozen=True)
class AccountSnapshot:
    timestamp: datetime
    balances: dict[str, Decimal]
    cost_basis: dict[str, Decimal]
    reserved_cash: Decimal
    available_cash: Decimal
    equity: Decimal
    net_external_flow: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    total_pnl: Decimal
    event_count: int


@dataclass
class _State:
    balances: dict[str, Decimal] = field(default_factory=dict)
    basis: dict[str, Decimal] = field(default_factory=dict)
    reservations: dict[str, dict] = field(default_factory=dict)
    flow: Decimal = D("0")
    realized: Decimal = D("0")
    latest: datetime | None = None
    count: int = 0

    def add(self, currency: str, quantity: Decimal, cost: Decimal) -> None:
        self.balances[currency] = self.balances.get(currency, D("0")) + quantity
        self.basis[currency] = self.basis.get(currency, D("0")) + cost

    def take(self, currency: str, quantity: Decimal) -> Decimal:
        held = self.balances.get(currency, D("0"))
        if quantity < 0 or quantity > held:
            raise LedgerError("Insufficient verified asset balance")
        if not quantity:
            return D("0")
        cost = self.basis.get(currency, D("0"))
        removed = cost if quantity == held else cost * quantity / held
        self.balances[currency] = held - quantity
        self.basis[currency] = cost - removed
        return removed

    @property
    def reserved(self) -> Decimal:
        return sum((item["remaining"] for item in self.reservations.values()), D("0"))


class Ledger:
    """One paper account, one quote currency. Each operation uses a new DB connection."""

    def __init__(self, path: Path, settings: Settings, *, fee_currencies: tuple[str, ...] = ()):
        try:
            self.settings = Settings.model_validate(settings)
            self.path = Path(path)
            markets = [MarketId(venue=self.settings.venue, symbol=s) for s in self.settings.symbols]
            quotes = {market.quote for market in markets}
            if len(quotes) != 1:
                raise LedgerError("Only one quote currency per offline account is supported")
            self.quote = quotes.pop()
            fees = {_CURRENCY.validate_python(item, strict=True) for item in fee_currencies}
            self.currencies = {self.quote, *(market.base for market in markets), *fees}
            identity = json.dumps({"schema": 1, "venue": self.settings.venue,
                                   "symbols": sorted(self.settings.symbols), "fees": sorted(fees)}, sort_keys=True)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(self._connect()) as connection:
                connection.execute("PRAGMA journal_mode=WAL")
                connection.execute("BEGIN IMMEDIATE")
                connection.execute("CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
                connection.execute("CREATE TABLE IF NOT EXISTS events (sequence INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT UNIQUE NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL)")
                connection.execute("CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'append-only'); END")
                connection.execute("CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'append-only'); END")
                row = connection.execute("SELECT value FROM metadata WHERE key='identity'").fetchone()
                if row is not None and row[0] != identity:
                    raise LedgerError("Account configuration does not match stored identity")
                connection.execute("INSERT OR IGNORE INTO metadata VALUES ('identity', ?)", (identity,))
                connection.commit()
        except (sqlite3.Error, OSError, ValidationError, ValueError) as exc:
            if isinstance(exc, LedgerError):
                raise
            raise LedgerError("Unable to initialize offline account") from None

    def _connect(self):
        connection = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute("PRAGMA busy_timeout=10000")
        return connection

    def _check_currency(self, currency: str) -> None:
        if currency not in self.currencies:
            raise LedgerError("Currency is not authorized for this paper account")

    def _check_cash(self, state: _State) -> None:
        if state.balances.get(self.quote, D("0")) < state.reserved:
            raise LedgerError("Insufficient unreserved quote cash")

    def _apply(self, state: _State, kind: str, event) -> None:
        at = event.timestamp if kind == "fill" else event.at
        if state.latest is not None and at < state.latest:
            raise LedgerError("Out-of-order accounting event requires explicit reconciliation")
        if kind == "transfer":
            self._check_currency(event.currency)
            if not event.amount:
                raise LedgerError("Zero external transfer is invalid")
            if event.currency == self.quote and event.quote_price != 1:
                raise LedgerError("Quote currency valuation must be one")
            value = abs(event.amount) * event.quote_price
            if event.amount > 0:
                state.add(event.currency, event.amount, D("0") if event.currency == self.quote else value)
                state.flow += value
            else:
                removed = state.take(event.currency, -event.amount)
                if event.currency != self.quote:
                    state.realized += value - removed
                state.flow -= value
        elif kind == "reserve":
            if event.reservation_id in state.reservations or any(
                item["order_id"] == event.order_id for item in state.reservations.values()
            ):
                raise LedgerError("Reservation/order identifier already used")
            state.reservations[event.reservation_id] = {
                "order_id": event.order_id, "remaining": event.amount, "terminal": False,
            }
        elif kind == "release":
            item = state.reservations.get(event.reservation_id)
            if item is None or item["terminal"]:
                raise LedgerError("No active reservation to release")
            item["remaining"] = D("0")
            item["terminal"] = True
        elif kind == "fill":
            self._apply_fill(state, event)
        else:
            raise LedgerError("Unsupported audit event")
        self._check_cash(state)
        state.latest = at
        state.count += 1

    def _apply_fill(self, state: _State, fill: Fill) -> None:
        if not self.settings.allows_market(fill.market):
            raise LedgerError("Fill market is outside account whitelist")
        self._check_currency(fill.fee_currency)
        base, quote = fill.market.base, fill.market.quote
        notional = fill.quantity * fill.price
        quote_fee = fill.fee if fill.fee_currency == quote else D("0")
        base_fee = fill.fee if fill.fee_currency == base else D("0")
        third_fee = fill.fee_currency not in (base, quote) and fill.fee > 0
        fee_value = D("0")
        if third_fee:
            if fill.fee_quote_rate is None:
                raise LedgerError("Third-currency fee requires explicit quote valuation")
            fee_value = fill.fee * fill.fee_quote_rate
        if fill.reservation_id is not None:
            reservation = state.reservations.get(fill.reservation_id)
            if (fill.side != "BUY" or reservation is None or reservation["terminal"]
                    or reservation["order_id"] != fill.order_id):
                raise LedgerError("Fill does not match an active quote reservation")
            debit = notional + quote_fee
            if debit > reservation["remaining"]:
                raise LedgerError("Fill exceeds its reserved cash")
            reservation["remaining"] -= debit
        elif any(item["order_id"] == fill.order_id for item in state.reservations.values()):
            raise LedgerError("Reserved order fill must reference its reservation")
        if fill.side == "BUY":
            if base_fee >= fill.quantity:
                raise LedgerError("Base fee must leave positive acquired quantity")
            state.take(quote, notional + quote_fee)
            state.add(base, fill.quantity - base_fee, notional + quote_fee + fee_value)
        else:
            removed = state.take(base, fill.quantity + base_fee)
            proceeds = notional - quote_fee
            if proceeds >= 0:
                state.add(quote, proceeds, D("0"))
            else:
                state.take(quote, -proceeds)
            state.realized += proceeds - removed - fee_value
        if third_fee:
            removed = state.take(fill.fee_currency, fill.fee)
            state.realized += fee_value - removed

    @staticmethod
    def _event_key(kind: str, event) -> str:
        if kind == "fill":
            return "fill:" + event.market.venue + ":" + event.venue_trade_id
        if kind == "transfer":
            return "transfer:" + event.event_id
        return kind + ":" + event.reservation_id

    def _replay(self, connection) -> _State:
        state = _State()
        types = {"transfer": _Transfer, "reserve": _Reserve, "release": _Release, "fill": Fill}
        for key, kind, payload in connection.execute("SELECT event_id, kind, payload FROM events ORDER BY sequence"):
            if kind not in types:
                raise LedgerError("Unsupported stored event")
            event = types[kind].model_validate_json(payload)
            if key != self._event_key(kind, event):
                raise LedgerError("Stored event identity mismatch")
            self._apply(state, kind, event)
        return state

    def _append(self, kind: str, event) -> bool:
        key = self._event_key(kind, event)
        payload = json.dumps(event.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        try:
            with localcontext() as context, closing(self._connect()) as connection:
                context.prec = 80
                connection.execute("BEGIN IMMEDIATE")
                old = connection.execute("SELECT kind, payload FROM events WHERE event_id=?", (key,)).fetchone()
                if old is not None:
                    if old[0] != kind or type(event).model_validate_json(old[1]) != event:
                        raise LedgerError("Conflicting duplicate event identifier")
                    connection.rollback()
                    return False
                state = self._replay(connection)
                self._apply(state, kind, event)
                connection.execute("INSERT INTO events(event_id,kind,payload) VALUES (?,?,?)", (key, kind, payload))
                connection.commit()
                return True
        except (sqlite3.Error, ValidationError, DecimalException, OSError):
            raise LedgerError("Accounting operation rejected; no event committed") from None

    def transfer(self, event_id: str, currency: str, amount, *, at: datetime, quote_price=None) -> bool:
        try:
            if quote_price is None:
                if currency != self.quote:
                    raise LedgerError("Nonquote transfers require explicit quote valuation")
                quote_price = D("1")
            event = _Transfer(event_id=event_id, currency=currency, amount=amount, quote_price=quote_price, at=at)
            return self._append("transfer", event)
        except ValidationError:
            raise LedgerError("Invalid external transfer") from None

    def reserve_cash(self, reservation_id: str, order_id: str, amount, *, at: datetime) -> bool:
        try:
            return self._append("reserve", _Reserve(reservation_id=reservation_id, order_id=order_id, amount=amount, at=at))
        except ValidationError:
            raise LedgerError("Invalid cash reservation") from None

    def release_reservation(self, reservation_id: str, *, at: datetime, terminal_status: str) -> bool:
        try:
            return self._append("release", _Release(reservation_id=reservation_id, at=at, terminal_status=terminal_status))
        except ValidationError:
            raise LedgerError("Only explicit paper-terminal evidence permits release") from None

    def apply_fill(self, fill: Fill) -> bool:
        try:
            return self._append("fill", Fill.model_validate(fill))
        except ValidationError:
            raise LedgerError("Invalid fill") from None

    def snapshot(self, prices: dict, *, at: datetime) -> AccountSnapshot:
        try:
            at = utc_datetime(at)
            with localcontext() as context, closing(self._connect()) as connection:
                context.prec = 80
                connection.execute("BEGIN")
                state = self._replay(connection)
                if state.latest is not None and at < state.latest:
                    raise LedgerError("Snapshot cannot predate account events")
                equity = state.balances.get(self.quote, D("0"))
                unrealized = D("0")
                for currency, quantity in state.balances.items():
                    if currency == self.quote or quantity == 0:
                        continue
                    if currency not in prices:
                        raise LedgerError("Missing mark price for a held asset")
                    price = _PRICE.validate_python(prices[currency])
                    value = quantity * price
                    equity += value
                    unrealized += value - state.basis.get(currency, D("0"))
                connection.rollback()
                return AccountSnapshot(
                    timestamp=at, balances=dict(state.balances), cost_basis=dict(state.basis),
                    reserved_cash=state.reserved, available_cash=state.balances.get(self.quote, D("0")) - state.reserved,
                    equity=equity, net_external_flow=state.flow, realized_pnl=state.realized,
                    unrealized_pnl=unrealized, total_pnl=equity - state.flow, event_count=state.count,
                )
        except (sqlite3.Error, ValidationError, DecimalException, ValueError, OSError) as exc:
            if isinstance(exc, LedgerError):
                raise
            raise LedgerError("Unable to value verified account state") from None

    def audit(self) -> tuple[dict, ...]:
        try:
            with closing(self._connect()) as connection:
                return tuple({"sequence": row[0], "event_id": row[1], "kind": row[2], "payload": row[3]}
                             for row in connection.execute("SELECT sequence,event_id,kind,payload FROM events ORDER BY sequence"))
        except sqlite3.Error:
            raise LedgerError("Audit is unavailable") from None
