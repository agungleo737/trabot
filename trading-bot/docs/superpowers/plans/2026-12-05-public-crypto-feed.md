# Public crypto feed implementation plan

> For agentic workers: use executing-plans for native execution in this session. Steps use checkbox syntax.

Goal: BTC/IDR Indodax, candle 1h, tampil di dashboard lokal dari API publik tanpa kemampuan transaksi.
Architecture: adapter HTTP lossless -> MarketSnapshot tervalidasi -> worker/cache in-memory bersama -> service read-only -> dashboard lama. Settings/ledger paper tidak diperluas.
Tech stack: Python 3.13, standard-library HTTP/threading, Pydantic/Decimal yang sudah ada, HTML/JS dashboard, pytest/Node.
Spec: ../specs/2026-12-05-public-crypto-feed-design.md (disetujui pengguna melalui pesan "iya").

## Global constraints

- BTC/IDR, Indodax, 1h; refresh 30 detik; freshness 60 detik; clock drift 5 detik.
- trading_enabled=false; tidak ada akun, credential broker, endpoint private/order, AI, Telegram, scheduler sistem, commit/push atau perubahan hermes-market.
- Konfigurasi paper, data validation dan ledger tetap terpisah/tidak dilonggarkan.
- Harga/volume tidak melalui float; UTC dan timestamp provider asli dipertahankan; hanya candle tertutup, tanpa pengisian gap.
- Network hanya ketika --public-feed indodax eksplisit. Snapshot lokal tetap kompatibel.
- HTTP bounded, error publik tanpa payload/path/secret. Data basi/gagal tidak mempertahankan harga lama.
- Server tetap loopback dengan guard Host/Origin dan CSP. Data/evidence besar hanya di scratch di luar OneDrive.

## Review focus

- Cache berumur 30 detik tidak boleh ditolak hanya karena server_time asli sudah lebih dari 5 detik: validasi drift di saat penerimaan, freshness di saat penyajian, tanpa mengubah timestamp.
- Bar berjalan, timestamp masa depan/urutan salah/gap dan beda satuan detik/milidetik harus ditolak atau dikeluarkan sesuai finalitas, bukan disortir/diperbaiki diam-diam.
- Gagal setelah sukses, clock mundur, restart, dan request banyak tab tidak boleh menampilkan stale data atau membuat network call per request browser.
- Parser HTTP harus menolak redirect, JSON duplikat/nonfinite, respons oversized dan identitas/quote salah; exception tidak mengeluarkan payload provider.
- Entry point tidak boleh menggabungkan feed nyata dengan Settings/ledger paper atau mengaktifkan API tanpa opsi eksplisit; shutdown menghentikan worker.

## Files and interfaces

Create src/tradebot/feeds/__init__.py and indodax.py: FeedError(reason), read_public_json(url), IndodaxClient(get_json=None, clock=None).fetch() -> MarketSnapshot. Only hard-coded public Indodax paths; injected transport is test-only Python dependency injection, not a user URL option.
Create src/tradebot/feeds/polling.py: frozen FeedReading(snapshot, reason); SnapshotPoller(fetch, interval_seconds=30).poll_once(), read(now=...), start(), stop(timeout=35) -> bool. read is in-memory only, with a lock and receipt-relative validation plus current freshness.
Modify web/service.py: extract present_snapshot(state, snapshot, features, source=..., timeframe=...) -> dict; preserve existing local-snapshot behavior.
Create web/public.py: PublicDashboardService(poller, clock=None).state() -> dict; consumes FeedReading and present_snapshot; feature calculation is as-of original available_at after current freshness gate.
Modify web/__main__.py: exclusive --config / --public-feed indodax; --snapshot allowed only with config; start/stop one worker owned by server process. Default invocation still never connects automatically.
Modify web/server.py: type service via a minimal state() Protocol, no HTTP behavior change.
Modify assets/app.js and index.html: public source label, closed-candle time, failure state and accurate guide. No visual redesign.
Tests: tests/feeds/conftest.py, test_indodax.py, test_polling.py, tests/web/test_public.py; extend existing HTTP tests/CLI tests as needed.

## Task 1: Public adapter

Consumes: MarketId/Candle/MarketSnapshot, validate_snapshot, UTC/Decimal contracts.
Produces: IndodaxClient.fetch and FeedError for Task 2.

- [x] Write synthetic, labeled provider fixtures and tests: valid BTC/IDR / 1h / exact decimal; finality; identity; shape; duplicate/gap/order/alignment; quote/ticker age; server clock; timestamp units; transport failures; HTTP redirects/byte limit/duplicate JSON/nonfinite.
- [x] Run targeted tests; observe missing-module RED before production files exist.
- [x] Implement adapter and bounded standard-library transport. Validate pairs -> history/ticker -> server time fetched last; 200 closed bars maximum, provider timestamps preserved.
- [x] Run all adapter tests; expected zero failures. Record actual evidence, not a claim of independent mutation coverage.

## Task 2: Shared worker and public service

Consumes: fetch() -> MarketSnapshot from Task 1.
Produces: SnapshotPoller and PublicDashboardService for Task 3.

- [x] Write tests showing no network during read(), cache still valid at +30s, invalid after +60s, backward clock/future cache rejected, current last-bar age enforced, drift checked at receipt without retimestamping, success->failure clears state, one worker/idempotent start and bounded stop.
- [x] Write public service tests for Decimal JSON, actual venue/source, 200-bar warmup with 120 displayed, stale/failure clear, no Claude/Telegram/order; shared formatter preserves local service tests.
- [x] Run targeted tests; expected RED for missing worker/service.
- [x] Implement worker/store, public service and minimal shared presenter.
- [x] Run targeted tests and full Python suite; expected all passing, old snapshot behavior unchanged.

## Task 3: Entry point and existing UI

Consumes: SnapshotPoller/IndodaxClient/PublicDashboardService, unchanged create_server HTTP contract.
Produces: runnable python -m tradebot.web --public-feed indodax.

- [x] Write CLI/HTTP tests for explicit opt-in, forbidden config/snapshot combinations, unavailable state before fetch, valid public state and HTTP write/origin rejection. Test start/stop via injected server/poller without external API.
- [x] Run targeted tests; expect unsupported-flag/branch RED, not a missing-package false positive.
- [x] Implement exclusive entry-point branch, source-specific renderer labels, last closed-candle time, failure clearing and guide text. Keep all routes read-only.
- [x] Run full Python suite, Node chart suite and pip check. Expected zero failures; validation CLI remains paper/trading_enabled=false.

## Task 4: Real verification, docs, final review

Consumes: runnable dashboard from Task 3.
Produces: exercised artifact and honest handoff.

- [x] Fetch once through production adapter, save emitted state/evidence outside OneDrive, verify actual source/timestamps/Decimal and closed history.
- [x] Run real server and browser; verify public source/candles/indicators, no uncaught errors/overflow and no external browser requests. Exercise controlled source failure/staleness and recovery; no synthetic fixture may be claimed as real price evidence.
- [x] Update README, local-dashboard.md, LANJUTKAN.md and this plan/ledger. Record Graphify refresh pending, not a completed graph rebuild.
- [x] Send one fresh-context read-only whole-change review with spec, plan, file list, rulings and real test evidence. Fix Important/Critical findings once via RED->GREEN and rerun whole suite; document deferred minors.
- [x] Final full suite and dependency/CLI/HTTP checks; preserve HEAD/no commits and verify core/config/ledger/hermes-market unchanged. Report run command/URL and limitations in simple Indonesian.

## Execution notes

Baseline: 284 Python tests passed before implementation; code worktree clean except approved design doc. No Git branch/worktree/commit operations are part of the approved scope; changes remain uncommitted in the inspected application directory. Execution ledger and scratch evidence preserve the baseline and decisions. Do not run Git commands against the workspace's inherited home repository.

Final review refinement: added feeds/isolated.py and feeds/_indodax_worker.py for a hard20s process lifetime bound beneath the poller35s stop budget; fixed partial body reads and finally/exit status. Added real-child shutdown and safe-environment regressions. Final suite379, Node6, live HTTP and post-fix desktop/mobile checks passed; see ledger for observed RED/GREEN and remaining historical review gates.
