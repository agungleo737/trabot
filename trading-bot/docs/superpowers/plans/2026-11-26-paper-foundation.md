# Paper Foundation Implementation Plan

> **For agentic workers:** Use executing-plans to implement this plan task-by-task. No commit or push without user approval.

**Goal:** Deliver the first offline-only milestone approved in conversation, not a trading engine.

**Architecture:** A standalone `trading-bot/` Python package owns validated domain objects and a fail-closed YAML settings boundary. A validation-only CLI reports readiness of configuration, never submits orders or calls external services.

**Tech Stack:** Python >=3.13, Pydantic 2, PyYAML 6, pytest, setuptools. Pin the tested environment after smoke tests.

**Spec:** `../../../../WORKFLOW_AI_TRADING_BOT.md` from this file's directory, especially lines 19–42, 228–249, 384–395 and 540–556. Scope: initial specification/configuration milestone only.

## Global Constraints

- Paper default; live opt-in eksplisit. This milestone has no live path at all.
- No leverage, margin, futures, short selling, paid API use or real orders.
- Money, price, quantity and risk fractions use Decimal; reject float/non-finite inputs.
- Secrets never enter config output, validation errors or logs. No API keys are needed.
- Preserve the existing workflow document. No commit/push or changes to the parent Git repository.
- Synthetic `SIM/USDT`, paper venue and 1h candles are development fixtures, not a market recommendation or approved venue.

## Review Focus

- YAML duplicate keys, unsafe tags and wrong top-level structures must fail closed.
- Strings/bools masquerading as mode flags and unknown fields must be rejected.
- Validation and parser exceptions must not echo user-provided secrets.
- NaN/infinity, float rounding and invalid timezone/OHLC data must not enter domain objects.
- A valid configuration must not be described as permission or readiness to trade.

## Task 1: Failing boundary tests and package setup

**Files:** `pyproject.toml`, `tests/test_config.py`, `tests/test_domain.py`, `tests/test_cli.py`.
**Interfaces produced:** tests of `tradebot.config.load_settings(Path) -> Settings`, `ConfigurationError`, and `tradebot.domain.{MarketId,Candle,Signal,RiskPolicy}`. CLI: `python -m tradebot --config PATH`.

- [x] Write behavior tests for paper defaults, strict validation, whitelist authorization, risk bounds, safe error messages, Decimal/UTC/OHLC invariants, and CLI exit codes.
- [x] Run `python -m pytest -q`; confirm missing implementation, then use the same tests as the acceptance gate. Import failures are the initial missing-module RED only; exercise actual assertions after implementation.

## Task 2: Minimal validated implementation

**Files:** `src/tradebot/__init__.py`, `domain.py`, `config.py`, `cli.py`, `__main__.py`, `configs/paper.yaml`.
**Interfaces consumed:** exactly those specified in Task 1.

- [x] Implement immutable Pydantic domain types, bounded paper risk policy and strict settings. Reject unsupported operations rather than simulating live support.
- [x] Implement safe YAML loading with duplicate-key rejection and input-free public errors.
- [x] Implement a validation-only CLI: successful configuration prints mode/venue/symbols/timeframe and `trading_enabled: false`; invalid config exits nonzero without raw input.
- [x] Run the full pytest suite and resolve failures without weakening the tests.

## Task 3: Document, independently review and verify

**Files:** `strategy_cards/trend.md`, `README.md`, `.gitignore`, `requirements-dev.lock`, this plan and `progress.md` beside it.

- [x] Document a research-only EMA trend hypothesis with fixed closed-candle entry, next-event execution, stop/exit rules, warmup and conservative ambiguous-fill policy; no implementation/performance claims.
- [x] Document Windows setup/test/CLI commands, synthetic defaults and milestones still missing.
- [x] Perform editable-install and validation CLI smoke tests, then freeze tested dependency versions.
- [x] Request an independent read-only review against the original workflow and the Review Focus above. Request completed, but review itself was blocked before tests/docs by withdrawn tool approval; NO approval verdict.
- [ ] Complete independent review and address any important findings. BLOCKED by withdrawn read approval; no retry or alternate access. No important defect was established in the partial review.
- [x] Record actual commands/results and mark verified steps complete; leave all work uncommitted.
