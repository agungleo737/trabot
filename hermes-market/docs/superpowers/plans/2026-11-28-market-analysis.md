# Hermes Market Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Install a free personal crypto and stock research workflow usable by Hermes, with real data and no execution capability.

**Architecture:** Standalone Python CLI; CCXT spot daily data and yfinance daily equity data feed a validated OHLCV pipeline. Local indicators, charts, source-stamped JSON and optional fundamentals are exposed to Hermes through a user-owned skill.

**Tech Stack:** Python 3.13 virtualenv; ccxt, yfinance, pandas, ta, mplfinance, requests, pytest.

**Spec:** ../specs/2026-11-28-market-analysis-design.md

## Global Constraints
- Do not modify the existing Claude/trading-bot project or Hermes managed runtime.
- Public read-only data only; no keys, account access, orders, paid calls or scheduled jobs.
- Daily completed bars only, minimum 60 bars, no synthetic fallback. Failed data retrieval must not become an analysis result.
- Data/cache outside OneDrive. Do not touch unrelated ancestor Git state or create commits without approval.
- Price and metadata timestamps/sources and data-quality warnings must be visible. Indicators are not trading advice.

## Review Focus
- Malformed, duplicate, nonfinite, future and still-forming OHLCV rows: reject or explicitly remove only known forming rows.
- Equity local trading day versus UTC, weekends, historical gap/freshness: preserve correct dates and disclose age.
- API/region/rate-limit failures and unavailable fundamentals: no fabricated fallback; preserve successful technical analysis only when valid.
- Safe filenames, JSON nonfinite serialization, source provenance and chart/CSV consistency.
- Skill persistence and runnable absolute Windows interpreter paths without secrets or changes to the existing project.

## Task 1: Isolated data and analysis CLI
**Files:** `market.py`, `tests/test_market.py`, `requirements.txt`, `pytest.ini`, `README.md`, `.gitignore`.
**Interfaces:** `validate_bars(frame, now, market) -> DataFrame`, `add_indicators(frame) -> DataFrame`, `describe(frame, now, market) -> dict`, `collect_stock(symbol, limit) -> (DataFrame, dict)`, `collect_crypto(exchange, symbol, limit) -> (DataFrame, dict)`, `run_analysis(...) -> dict`, `main(argv=None) -> int`.
- [x] Create isolated venv and install dependencies; pin observed versions in lock file.
- [x] Write tests for validation, closed bars, indicator correctness, stale status, source metadata and errors; watch them fail before production implementation.
- [x] Implement minimal daily read-only fetch/validate/indicators/report/chart CLI.
- [x] Run complete local suite and pip check. Keep CLI explicitly analysis_only/trading_enabled=false.

## Task 2: Fundamentals, live verification and Hermes integration
**Files:** `tests/test_market.py`, `README.md`, skill `market-analysis`, run artifacts outside OneDrive.
**Interfaces:** optional stock metadata and crypto coin metadata with fetched_at/source/status; skill runs same verified CLI then reads chart/report.
- [x] Cover unavailable metadata, wrong crypto symbol/coin-id and real report contents in tests, including subprocess --help and failing CLI.
- [x] Fetch crypto and both IDX/US equities over real public endpoints, save and reopen actual reports and charts. Unsupported/failed sources remain explicit blockers.
- [ ] BLOCKED: Inspect chart pixels; Vision provider rejected image analysis with HTTP 403 client_not_allowed. PNG decoding/dimensions pass, visual interpretation remains unverified.
- [x] Install/load Hermes skill and exercise its documented command.
- [x] Fresh-context review with explicit file list; fix material findings with RED->GREEN and rerun full suite. Reviewer inspected source only, not runtime; all three Important findings reproduced/fixed with nine new regression cases, 42/42 tests pass.
- [x] Update README/ledger with observed commands and limitations; report only verified abilities.

## Execution ledger
See `progress.md`. No project Git operations: standalone setup is deliberately separate from unrelated ancestor Git history.
