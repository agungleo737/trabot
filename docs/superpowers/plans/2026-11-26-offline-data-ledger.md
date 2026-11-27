# Offline Data and Ledger Implementation Plan

> **For agentic workers:** Execute inline with test-driven-development. No Git commits, live orders, paid API calls or account changes.

**Goal:** Deliver the next approved offline data/accounting milestone, not a trading strategy or exchange adapter.
**Architecture:** Validate final 1h/15m candle sequences and point-in-time quotes, store lossless Parquet with checksum manifest, then apply paper fills to a transactional event-sourced SQLite account. Replay is the single accounting implementation; BEGIN IMMEDIATE serializes balance checks and append-only events across connections.
**Tech Stack:** existing Python/Pydantic/pytest plus PyArrow for Parquet and stdlib sqlite3/Decimal.
**Spec:** `../../../../WORKFLOW_AI_TRADING_BOT.md`, Data dan ledger milestone, domain/data/portfolio/reservations contracts.

## Global Constraints

- Paper only, synthetic fixtures, no network or real orders; existing configuration CLI remains validation-only.
- All money/quantity/fees use Decimal. Ledger event inputs max 38 digits and 18 decimal places; accounting context precision 80, full disposals remove exact remaining cost basis.
- One configured quote currency and explicit spot market whitelist per database. Third fee currencies explicitly allowed and funded, with quote valuation provided when needed.
- External transfers valued at event time are cash flows, not new profit. Snapshot equity requires explicit positive prices for every held nonquote asset; no invented prices.
- Data and SQLite demo artifacts live outside source/OneDrive, under the runtime scratch directory.
- Preserve existing domain/config behavior and all previous tests; no broad Git operations in the unrelated ancestor repository.

## Review Focus

- Duplicate/conflicting fills and transfers cannot change balances twice.
- Two concurrent consumers cannot reserve the same quote cash; fills cannot consume another reservation.
- Failed multi-asset fee application must leave no partial event or balance change.
- Historical validation rejects duplicate/gap/out-of-order/future/unclosed/mixed-market candles; quotes reject stale/future availability, crossed prices, clock drift.
- Corrupt/tampered/mismatched storage and unknown currencies/valuations must fail closed; deposits/withdrawals cannot inflate PnL.

## Task 1: Offline data contracts/storage

Files: `src/tradebot/data/{__init__,validation,storage}.py`, `tests/data/test_data.py`.
Interfaces: `validate_candles(candles, *, interval, now) -> list[str]`; `MarketSnapshot`; `validate_snapshot(snapshot, now, max_age_seconds, max_clock_drift_seconds=5) -> bool`; `save_history(candles, output, *, interval, now) -> Path`; `load_history(path) -> list[Candle]`.
- [ ] Write and run failing tests for chronology, UTC/finality/availability, stale/gap detection and lossless/tamper-detecting Parquet roundtrip.
- [x] Implement validated data boundaries and immutable metadata/checksum sidecar. Refuse overwrites; ignore incomplete outputs without matching manifest.
- [x] Run data tests and prior suite.

## Task 2: Persistent spot ledger and shared reservations

Files: `src/tradebot/portfolio/{__init__,ledger}.py`, `tests/portfolio/test_ledger.py`.
Interfaces: `Fill`; `Ledger(path, settings, *, fee_currencies=())`; `transfer`, `reserve_cash`, `release_reservation`, `apply_fill`, `snapshot`, `audit`.
- [ ] Write failing tests with literal expected balances/PnL for quote/base/third fee, idempotency/conflict, deposits/withdrawals, partial fill, cash reservation, rejection/rollback and process restart.
- [x] Implement strict ledger events, append-only SQLite audit and deterministic replay. External asset withdrawals realize existing holding gains at supplied flow valuation rather than creating profit.
- [x] Reserve quote cash by reservation_id and order_id. Partial BUY fills consume actual quote debit, leave unused reservation locked; only explicit paper-terminal evidence permits release. This is offline evidence only, not a venue-confirmed order lifecycle.
- [x] Run genuine multi-connection concurrent reservation test and full regression suite.

## Task 3: Reproducible end-to-end evidence

Files: `examples/offline_demo.py`, `docs/offline-data-ledger.md`, dependency pins and this plan.
- [x] Provide a runnable synthetic example: validate/store/reload candles, deposit, reserve, partial fill, release, mark-to-market, reopen/replay. Output real computed JSON; no hand-written performance results.
- [x] Run demo and whole suite, dependency check, and compileall. Existing exact dependency lock was verified against all 14 installed pins; no refresh needed and no ancestor editable Git URL.
- [x] Request a read-only independent review of this milestone. Previous foundation review remains incomplete; do not retry previously denied old-doc/test reads.
- [ ] Fix important findings with regression tests; record actual results and any blocked review explicitly.

## Execution rulings/progress

Resumed evidence is recorded in `offline-data-ledger-progress.md`. Task 1/2 failing-test-first checkboxes remain open because their original RED runs were not observed in the resumed session; existing implementation/tests pass current verification. This is an evidence gap, not a claim those features are missing.

- Ruling: historical fetch/provider pagination is deferred because no venue or dataset has been approved; this milestone accepts offline candle iterables and real Parquet storage. Cost: no market download yet.
- Ruling: one quote currency per account, weighted-average cost basis, explicit third-fee valuations; not tax accounting. Cost: cross-quote portfolio routing and jurisdiction-specific tax lots remain unsupported.
- Ruling: event replay on each transaction favors consistency over throughput. Cost: O(number of events) per write/snapshot, appropriate only for bounded offline research.
- Ruling: no new branch/worktree because Git root is the unrelated user home. All edits confined to trading-bot/; no commit/push.
