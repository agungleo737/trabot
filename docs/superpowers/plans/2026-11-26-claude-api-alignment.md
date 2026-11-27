# Claude API Direction Alignment Implementation Plan

> **For agentic workers:** Execute inline with executing-plans. Prioritize MD, then Graphify; keep code alignment localized. No paid model calls or live orders.

**Goal:** Align project documentation, user-visible code descriptions and knowledge graph with the approved Claude-powered real-market trading application.

**Architecture:** Claude via Anthropic API is the analyst brain. The application supplies real-market snapshots, technical calculations, fundamental-research skills, tools and persisted research context. No model training or fine-tuning. Runtime integrations remain unimplemented in this documentation-first task.

**Tech Stack:** existing Python/Pydantic/pytest and installed Graphify; no new dependencies.

**Spec:** ../../CLAUDE_TRADING_ARCHITECTURE.md and the user's request to update MD, code and Graphify, prioritizing MD.

## Global Constraints

- No API key reads, paid Claude calls, market/exchange account changes, live orders or Git operations.
- Preserve config/domain/ledger interfaces and tests. Do not rename the installed distribution or remove fixtures without a migration/deletion scope.
- Do not claim planned web/PDF tools, memory or real-market/Claude integrations are implemented.
- Keep historical execution records intact and old blocked review gates OPEN.

## Review Focus

- Does the latest architecture clearly distinguish target product from implemented code?
- Could CLI help mislead users into believing it calls Claude or submits orders?
- Do main workflow/README still incorrectly defer provider selection or require simulator-first work?
- Does Graphify index active MD as well as code, including explicit no-training and planned/incomplete status?
- Do graph outputs have missing endpoints, stale stamps or collapsed relationships?

## Task 1: Active MD

- [x] Add docs/CLAUDE_TRADING_ARCHITECTURE.md; update main workflow, README and active offline milestone follow-up.
- [x] Mark simulator-first roadmap as historical/non-priority; keep test fixtures separate from product intent.
- [x] Verify local MD paths: 5 active MD files checked, 0 broken local Markdown links. Official Claude docs used as future-integration references; no API compatibility claim.

## Task 2: Localized code descriptions

Files: src/tradebot/{__init__,cli}.py, pyproject.toml.
Interfaces: consume existing main(argv) and load_settings; preserve CLI JSON, exit codes and paper fixture behavior.

- [x] Update package description and CLI help to identify Claude application intent while stating no Claude calls or trading occur.
- [x] Existing full suite: 155 passed in 7.07s. CLI --help names Claude while stating no model/data/trading calls. Validation returned configuration_valid=true and trading_enabled=false; pip check clean; compileall -q src exited 0. No behavior added; prose-only descriptions require no manufactured RED tests.

## Task 3: Graphify

- [x] Resolved Graphify owner as C:/laragon/bin/python/python-3.13/python.exe. Corpus: 24 files (19 code, 5 active MD), 13,721 words, no sensitive skips. AST: 209 nodes/622 raw relationships; semantic extraction dispatched through host agents, not provider API keys.
- [ ] Read all five active docs in one semantic-extraction batch with coverage and clear current/planned/historical labels. Exclude historical plan/ledger directory from active graph, rather than reopening previously blocked reviews or treating old checklists as current requirements.
- [ ] Merge preserved AST with semantic docs, label communities, write graph.json/GRAPH_REPORT.md/graph.html and verify integrity plus no pending corpus changes.
- [ ] Record real extraction usage when supplied; otherwise label semantic token usage unknown, not zero.

## Execution ledger

Pre-flight: user-visible code wording and docs share product identity; no signature or runtime behavior change needed. Existing graph is code-only; active MD must be added explicitly.

Ruling: preserve paper/SIM fixture configuration and tests — no real venue/model budget has been selected and they are test artifacts, not the intended product — cost: no real feed or paid Claude integration is delivered by this alignment task.

Ruling: retain historical plan/ledger files but exclude that directory from the active Graphify corpus — old review access was blocked and stale records must not override current architecture — cost: the graph is an active architecture/code map, not a complete archive of every project note.

Status: MD and localized code-description alignment verified. CLI smoke initially used an incorrect relative config path from project parent and correctly returned exit 2; rerun with trading-bot/configs/paper.yaml returned exit 0. No source defect was involved.

Limited independent review: read eight currently authorized files; no Critical/Important findings, alignment accepted with one minor. Reviewer did not rerun tests and did not approve the unbuilt graph or historical milestones.

Final: minor (deferred): WORKFLOW_AI_TRADING_BOT.md around line 253 still says all proposed signatures are unavailable; clarify in a future documentation pass that some capabilities now exist with different actual signatures. Current architecture/README already state current implementation truthfully.

Graphify BLOCKED/INCOMPLETE: semantic worker read all five active MD files completely (566/62/87/49/44 lines), but writing .graphify_chunk_01.json was blocked because no approval channel was available. No semantic artifact or verified node/edge counts were produced. No retry, alternate tool or fabricated graph content was used. The assembly script was not run; existing graph.json, GRAPH_REPORT.md and graph.html were NOT overwritten and remain the previous code-only graph. AST preparation/cache and code+MD detection settings are ready, not a completed graph update.

Final: Ruling: keep the previous graph intact rather than publish an AST-only refresh as completion of requested code+MD Graphify update — cost: graph remains stale until authorized semantic output/export can complete.

