# SDD ledger — plan: 2026-11-26-technical-features.md

Read Graphify skill/query, existing graph/report/reflections and all 11 project Markdown documents before coding. The existing graph has 323 nodes and 687 edges; queried v2 stages/status/next priorities. Historical plans are context, not current integration proof.

Baseline: dedicated scratch Python 3.13 virtualenv exists. python -m pytest -q -> 172 passed in 8.22s. This differs from stale older 155-test records; no old result is being reused as current evidence. Git rev-parse --show-toplevel -> C:/Users/Agungleo, not this project.

Pre-flight: Task 2 consumes FeatureSet/build_features from Task 1 and existing save_history/load_history; signatures match the inspected data/domain source. No existing code needs restructuring.

Ruling: continue the venue-independent Python indicator slice, using the trend card only for indicator definitions — real venue/model/budget and BUY/SELL authority are unresolved — cost: this milestone cannot receive real data, call Claude or trade.

Ruling: execute inline in the standalone project without Git branch/worktree/commit operations — inherited root is unrelated — cost: no branch isolation; retain this ledger and targeted evidence.

Ruling: preserve the existing graph exports and explicitly mark refresh pending after code/doc changes — this task requests reading the graph before coding, not a semantic rebuild — cost: graph queries remain based on the pre-feature export until refreshed.

Task 1 RED: targeted tests first -> two collection errors, ModuleNotFoundError: tradebot.features. This is missing-module RED only, not a claim each behavior assertion was independently mutation-tested.

Task 1 GREEN: targeted feature + real Parquet integration -> 43 passed in 0.78s. Full regression -> 215 passed in 8.01s (baseline 172). Implemented versioned immutable feature outputs, private Decimal context, strict snapshot/timeframe boundary and no signals or execution.

Task 2 local verification: added four nonlinear/freshness-boundary coverage cases. Targeted suite -> 47 passed in 0.69s; whole suite -> 219 passed in 7.07s. pip check: No broken requirements found; compileall -q src tests exit 0; validation CLI configuration_valid=true and trading_enabled=false. No new dependencies.

Scratch-copy mutation checks: initial harness incorrectly used native backslashes in pytest pythonpath ini override, so all six runs accidentally used the original module. Diagnosed via pytest getini: backslashes were stripped. Corrected overrides to forward slashes and asserted the imported module path in each subprocess. Verified result: 6/6 mutants detected (wrong EMA alpha, Wilder weight, early readiness, missing snapshot gate, caller context and missing expected-interval gate); original source unchanged. This is separate mutation evidence, not reconstructed original TDD evidence.

Actual API/storage smoke: 51 synthetic candles saved to Parquet+manifest, loaded and calculated -> READY, 51 points, final EMA20=140.5/EMA50=125.5/ATR14=2. JSON evidence and actual artifacts: C:/Users/Agungleo/AppData/Local/hermes/cache/scratch/tradebot-feature-evidence-gid5yo_9/verification.json. JUnit parsed 219 cases, zero failures/errors, including 47 feature cases. Active local Markdown links: zero broken.

Task 2 fresh review: completed read-only source review of the feature, new tests, active docs/spec/plan/ledger and dependency contracts. Reviewer found no Critical or Minor findings and two Important defects: uncaught UTC normalization overflow and Context inheriting unspecified DefaultContext settings. The initial verdict required fixes. Reviewer ran in-memory probes but not pytest/CLI/Parquet. Old foundation/data-ledger review gates remain OPEN. An initial attempt to start fixes timed out at approval before any tool executed; it made no file changes.

## User-authorized review fixes and checklist update

The user explicitly requested fixing both findings, updating Markdown and checking off verified progress. Baseline rerun before changes: 219 passed in 7.63s.

- [x] Regression RED before production edits: 11 failed, 46 deselected in 1.21s. Eight cases raised OverflowError during UTC normalization; three showed status or numeric output changed by DefaultContext. Evidence: scratch/tradebot-feature-review-fixes-red.xml.
- [x] Timestamp fix: catch OverflowError only at snapshot revalidation; min/max conversions for available_at, server_time, candle timestamp and close_time now return WAIT/invalid_snapshot with no points. Targeted GREEN: eight passed, 49 deselected in 0.42s.
- [x] Decimal fix: all Context fields explicit, including traps/flags/exponent limits/capitals/clamp. Targeted GREEN: three passed, 54 deselected in 0.32s; DefaultContext mutations are restored by each test.
- [x] Full GREEN: 230 passed in 7.40s; pip check: No broken requirements found; compileall -q src tests exit 0; validation CLI configuration_valid=true and trading_enabled=false. No dependency, account or runtime mode changes.
- [x] Markdown/checklists updated to distinguish implemented offline slices from unimplemented feed/Claude/Telegram/strategy/risk/execution. Prior failing-test evidence and old review gates were not converted into completed historical review approvals.

Final: fixed UTC-boundary and global-Decimal-context findings with new RED -> GREEN regressions and a green full suite. This is author verification of the fixes, not a second independent approval. Freshness tolerance and snapshot-only availability stay as documented; there is no per-row historical availability, provider/Claude/Telegram/risk/execution integration or Graphify rebuild in this scope.

Ruling: update only the original workflow status/checklist under the user's explicit follow-up permission — the earlier preservation ruling applied before that request — cost: checked sub-capabilities must not be read as entire stages or live readiness. Original substantive requirements and historical review verdicts remain intact.

Final Markdown read-back and structured evidence checks: PASS. Parsed the actual JUnit files: 11 regressions failed before fixes and all are present in the 230-case green suite; 58 feature/integration cases, zero failures/errors. All eight updated Markdown files checked: README 8 done/8 pending, workflow 6 done/20 pending, feature contract 4 done, feature plan 13 done. Zero broken local Markdown links; historical unchecked review items preserved; graph still lacks the new feature module and refresh is explicitly pending. Final whole-suite rerun after documentation edits: 230 passed in 10.42s; pip check/compileall/validation CLI also passed. Machine-readable evidence: C:/Users/Agungleo/AppData/Local/hermes/cache/scratch/tradebot-review-fixes-evidence-741vu7ts/verification.json. Work remains uncommitted; no paid API, account, order or Graphify export change.
