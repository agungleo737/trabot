# Technical summary implementation plan

> For agentic workers: use executing-plans, native in this session; user requested "lanjut aja". Preserve existing changes, no commits.

Goal: deskripsi teknikal Python dari data nyata tampil di dashboard tanpa berpura-pura sebagai Claude/sinyal order.
Architecture: MarketSnapshot + FeatureSet -> immutable TechnicalSummary -> presenter/API -> small JS view model -> existing analysis panel. Claude analysis field remains unavailable.
Tech stack: Python3.13/Pydantic/Decimal; vanilla HTML/JS; pytest/Node; no dependencies.
Spec: ../specs/2026-12-05-technical-summary-design.md.

## Global constraints

- source=python, trading_enabled=false; no action/qty/model/network/order/Telegram/keys/budget activation.
- Existing indicator/feed/config/domain/data/ledger unchanged. Existing dirty worktree is baseline, not disposable.
- Freshness<=60s, receipt drift5s, 15m/1h, >=51 ready points, ATR>0, Decimal private context80. No retimestamping.
- Plain Indonesian; preserve layout/theme. Evidence ids and feature/snapshot/market/time binding must match.
- No commit/push/branch reset/graph rebuild. Evidence outside OneDrive.

## Review focus

- A valid30s cache stays descriptive without changing provider timestamps; consumer staleness/clock reversal clears all report data.
- Wrong market/id/feature version/point alignment cannot yield a plausible report for another series.
- WAIT/warmup/zeroATR and source/backend failure clear previous summary, not only chart/price.
- Global Decimal context and extreme magnitudes cannot change status/numbers or escape the public fallback.
- UI never labels Python as Claude, accepts mismatched evidence, inserts HTML, or implies an order/forecast.

## Files/interfaces

Create src/tradebot/technical.py: TechnicalEvidence/TechnicalSummary immutable models; wait_summary(reason:str)->TechnicalSummary; describe_technical(snapshot:MarketSnapshot, features:FeatureSet, *, interval:timedelta, now:datetime, max_age_seconds:int=60)->TechnicalSummary.
Modify web/service.py: empty/rejected technical_summary fallback; present_snapshot(..., now:datetime) attaches describe_technical JSON; local caller passes current now.
Modify web/public.py: unavailable fallback; presenter passes current now (features remain evaluated as-of receipt).
Create assets/technical.js: technicalView(report,market,features)->{available,title,summary,closedAt}, exported to Node/window; reject unbound/unsafe report.
Modify assets/app.js,index.html and server asset allowlist: use technicalView and existing panel; preserve Claude unavailable metadata, textContent only, clear on failures.
Create tests/test_technical.py, tests/web/test_technical.cjs; extend tests/web/test_service.py,test_public.py,test_server.py/browser_checks.js as needed.
Docs: README, docs/local-dashboard.md, workspace LANJUTKAN.md; ledger technical-summary-progress.md.

## Task1: Core report

Consumes: existing MarketSnapshot, FeatureSet/build_features, validation/domain; produces describe_technical/TechnicalSummary.

- [ ] Write synthetic labeled fixtures and tests: known ascending/descending/flat/mixed/equality arrangements, numeric evidence, percent rounding/tiny value, immutable output, no signal/Claude; clock/metadata/feature/freshness/warmup/extreme/context boundaries.
- [ ] Run and observe missing-module RED before implementation.
- [ ] Implement models, sanitised WAIT, binding and validation, Decimal computation/text; expected all targeted tests passing.
- [ ] Run targeted suite and record actual results.

## Task2: API and UI

Consumes: Task1 report; produces technical_summary in both service modes and rendered text.

- [ ] Extend service tests for report, source=python, Claude unavailable, cache+30s, warmup/stale/provider failure/corruption clearing. Write Node technicalView valid/invalid version/source/binding/time/WAIT/length assertions.
- [ ] Observe missing state/module RED; implement presenter/callers/view model and existing panel updates. Add fixed asset route without widening HTTP methods/origins.
- [ ] Run full pytest and both Node suites; expect zero failures and original feed/config/CLI behavior intact.

## Task3: Real execution and review

Consumes: runnable updated server; produces verified artifact/handoff.

- [ ] Restart only owned server; fetch actual BTC/IDR state, check summary/source/binding/quotes and false trading flag against reported features.
- [ ] Browser desktop/mobile: summary visible, Python label, Claude disconnected, no overflow/uncaught errors; controlled invalid/stale/failure clears and recovery real GET restores. Keep fixture and real-market evidence separate.
- [ ] Capture task-only diff from saved dirty baseline; one fresh read-only source review. Fix Important/Critical once via RED->GREEN/full suite, record deferred/declined items.
- [ ] Update docs/ledger/checklists; final suite, raw JUnit counts, hashes of protected source, local links/HEAD and running HTTP readback. No commits; graph refresh explicitly pending.
