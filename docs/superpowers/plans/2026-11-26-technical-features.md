# Technical Features Implementation Plan

> For agentic workers: execute inline with executing-plans and test-driven-development. No Git operations or paid integrations.

Goal: implement the Python feature calculation slice of workflow v2 stage 2 without selecting a venue or implementing signals/execution.

Architecture: pure Decimal calculations consume the existing MarketSnapshot and validation functions. Immutable output distinguishes feature readiness from a trading decision.

Tech Stack: existing Python >=3.13, Pydantic, pytest; no new dependencies.

Spec: ../specs/2026-11-26-technical-features-design.md; ../../../../WORKFLOW_AI_TRADING_BOT_v2.md sections 2, 6, 12; ../../../strategy_cards/trend.md indicator definitions only.

## Global Constraints
- No network, credentials, paid API, broker, Telegram, BUY/SELL signal or order.
- Preserve validation-only CLI and current settings/domain/data/ledger contracts.
- Use Decimal with private 80-digit ROUND_HALF_EVEN context; no floats for indicator arithmetic.
- No source/DB/data changes outside this standalone project and designated scratch evidence; do not use unrelated ancestor Git history.
- Do not resolve signal-authority or operational-default ambiguities; do not close old review gates.

## Review Focus
- Warmup off-by-one and first-candle ATR contamination must not yield READY early.
- Gaps, future/unclosed/corrupted/mixed-market history and stale transport must yield WAIT and no points.
- UTC clock/config type errors and wrong expected interval fail closed without input echoes.
- Future observations and caller Decimal context must not change earlier calculations.
- Gap true range, Wilder smoothing, zero ATR and numeric overflow must not silently generate usable features.

## Task 1: Feature contract, calculations and boundary tests
Files: create src/tradebot/features.py and tests/test_features.py.
Consumes: MarketSnapshot; validate_snapshot(snapshot, now, max_age_seconds, max_clock_drift_seconds); validate_candles(candles, *, interval, now); existing immutable domain types.
Produces: build_features(snapshot: MarketSnapshot, *, interval: timedelta, now: datetime, max_age_seconds: int, max_clock_drift_seconds: int = 5) -> FeatureSet; FeaturePoint(timestamp, close_time, ema20, ema50, atr14); FeatureSet(version, status, reason_codes, snapshot_id, market, available_at, points).
- [x] Write tests first for literal seeds, Wilder gap cases, 19/20/49/50/51 warmup, zero ATR, invalid snapshot/history/parameters, UTC metadata, immutability, prefix invariance and hostile Decimal context.
- [x] Run targeted tests and observe missing-feature RED. Distinguish collection RED from individual assertion evidence.
- [x] Implement minimal versioned immutable output and guarded pure calculations; no strategy action.
- [x] Run targeted tests and full suite; require all PASS.

## Task 2: Existing storage integration and truthful documentation
Files: create tests/integration/test_features_history.py and docs/technical-features.md; update README.md, docs/CLAUDE_TRADING_ARCHITECTURE.md and docs/WORKFLOW_V2_ALIGNMENT.md only for this capability. User follow-up authorizes status/checklist-only edits to ../WORKFLOW_AI_TRADING_BOT_v2.md (path relative to project root).
Consumes: build_features from Task 1 and existing save_history/load_history. No new public runtime interface.
- [x] Write integration test first: persist 51 final synthetic candles to real Parquet+manifest, reload and assert READY with literal last EMA20=140.5, EMA50=125.5 and ATR14=2.
- [x] Run integration and regression; integration uses existing storage and feature APIs without additional production behavior.
- [x] Update docs to distinguish working technical features from missing feed/strategy/gateway/Telegram/execution; preserve old ledgers. The later user-authorized workflow edits are status/checklist only, not changes to risk or account permissions.
- [x] Run full pytest, pip check, compileall and validation CLI; final review-fix regression: 230 passed, no broken requirements, compileall exit 0 and trading_enabled=false.
- [x] Obtain a fresh source reviewer for only the feature deliverable; record the two Important findings. The original verdict required fixes, not unconditional approval; historical review gates remain OPEN.
- [x] Reproduce UTC min/max conversion overflow in metadata/candles: eight new failing assertions; add the narrow OverflowError guard; eight cases GREEN.
- [x] Reproduce mutable DefaultContext traps/Emin/Emax affecting output: three new failing assertions; specify every context setting; three cases GREEN.
- [x] Update the README/workflow/feature checklist using only verified capabilities. Paid integrations, feed, strategies, risk/execution and old review gates remain unchecked. No independent second review is claimed.
- [x] Record that the pre-existing Graphify export is not rebuilt by this coding task and mark refresh pending, rather than claiming freshness from unrelated ancestor Git.

## Execution
See technical-features-progress.md beside this plan. No commits: the verified Git root is the unrelated user home.
