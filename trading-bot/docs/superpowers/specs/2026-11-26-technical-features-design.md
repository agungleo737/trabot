# Technical features: bounded continuation

## Intent and authority
Continue workflow v2 stage 2 using its Python-calculated technical features and the existing trend card's exact EMA/ATR definitions. The user requested reading Graphify, then Markdown, then continuing the program; this is not approval for paid integrations or real orders.

## Approach and scope
Use a pure Decimal module on the existing validated MarketSnapshot boundary. A pandas/TA dependency adds no value for these three indicators; a provider adapter requires a venue choice that has not been made. This bounded approach is the implementer's choice, not a new market/model decision attributed to the user.

Create tradebot.features.build_features(snapshot, *, interval, now, max_age_seconds, max_clock_drift_seconds=5). Return an immutable FeatureSet with version ema20-ema50-atr14-v1, snapshot/market/availability provenance, chronological FeaturePoint values and status READY or WAIT. READY means feature history is usable, never approval to trade. No BUY/SELL signal generation or strategy implementation.

EMA20 and EMA50 use arithmetic-mean seeds of the first N closes and then previous + 2 * (close - previous) / (N + 1). ATR14 ignores the first candle (no previous close), seeds from the next 14 true ranges, then uses Wilder (previous * 13 + TR) / 14. True range includes gaps relative to previous close. Arithmetic uses a dedicated context with every setting explicit: precision 80, ROUND_HALF_EVEN, Emin=-999999, Emax=999999, capitals=1, clamp=0, initially clear flags and only InvalidOperation/DivisionByZero/Overflow trapped. Results do not inherit caller context or mutable decimal.DefaultContext settings.

At least 51 consecutive valid final candles are required, retaining prior/current EMA50. Missing warmup gives WAIT/insufficient_history with partial legitimate values. A final ATR of zero gives WAIT/zero_atr. Invalid parameters, stale/future/crossed/unfinal/gapped/mixed data or numeric failure give WAIT with stable input-free reason codes and no feature points. Supplied interval must match history; no silent sorting, filling gaps, synthetic substitution or shortened warmup.

Each point depends only on that candle and its prefix. This computational property does not establish historical per-row availability: MarketSnapshot only provides snapshot-level available_at. No claim of a real feed, historical strategy performance, risk enforcement, AI/Telegram integration or live readiness.

## Constraints and acceptance
Preserve existing domain/config/data/ledger, CLI behavior, fixture and substantive workflow requirements. The user follow-up explicitly authorizes updating the original workflow status/checklist to reflect verified partial completion. No new dependency, account, credentials, network, API cost, Git branch/commit/push or ancestor-repository change. Tests/artifacts use the established scratch virtualenv outside OneDrive.

Acceptance: literal indicator seeds and gap-aware/Wilder values; exact warmup boundaries; invalid-data WAIT including UTC conversion overflow at datetime limits; immutable output with lineage; prefix invariance; caller-context and DefaultContext independence; Parquet roundtrip integration; full regression and validation-only CLI. Old blocked review gates remain OPEN.
