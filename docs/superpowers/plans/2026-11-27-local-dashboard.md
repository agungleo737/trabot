# Local Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Aplikasi analisis lokal yang bisa dibuka di browser, memakai modul yang ada tanpa data palsu atau order.

**Architecture:** DashboardService membaca snapshot opsional dan menghasilkan state fail-closed. HTTP loopback menyajikan JSON dan aset allowlist; browser merender status dan data valid.

**Tech Stack:** Python >=3.13, dependency proyek yang sudah ada, stdlib HTTP server, HTML/CSS/JavaScript/SVG.

**Spec:** docs/superpowers/specs/2026-11-27-local-dashboard-design.md

## Global Constraints
- Tidak ada dependency baru, credential, request API berbayar, feed live, order, perubahan Settings/risk atau state machine v2.
- Default disconnected; tidak ada harga dummy. Decimal tetap string. UI bahasa Indonesia sederhana, responsif, aksesibel.
- Server 127.0.0.1 saja; bukan deployment produksi. Source historis dan review gates dipertahankan. Tidak memakai Git induk home untuk commit/worktree.
- User meminta langsung dibuat; eksekusi native di sesi ini tanpa putaran konfirmasi tambahan.

## Review Focus
- Snapshot hilang/invalid/stale sesudah sebelumnya valid: data lama hilang, pesan tanpa input/path.
- Warmup pendek dan zero ATR: WAIT bukan order; candle valid tetap terbaca.
- Host/Origin asing, traversal, write methods: ditolak tanpa membaca file arbitrary atau mengubah state.
- Browser fetch error/timeout dan layar sempit: tidak mempertahankan angka lama, navigasi/panduan dapat dipakai.
- Instalasi wheel non-editable: semua aset UI ada, entry point tidak bergantung cwd source.

## Task 1: Service dan HTTP read-only
**Files:** Create src/tradebot/web/{__init__,service,server,__main__}.py; tests/web/test_service.py; tests/web/test_server.py.
**Interfaces:** DashboardService(settings, snapshot_path=None, clock=None).state() -> dict; create_server(service, port=8765) -> ThreadingHTTPServer; main(argv=None) -> int.
- [x] Tulis tes default disconnected, snapshot valid dengan nilai literal EMA/ATR, warmup, invalid/stale/future/whitelist/interval, file bounds dan sanitasi; jalankan RED.
- [x] Implementasikan service memakai MarketSnapshot dan build_features; jalankan GREEN.
- [x] Tulis tes HTTP GET state/health, Host/Origin/duplicate headers, traversal, write methods, headers dan CLI fail-safe; jalankan RED.
- [x] Implementasikan HTTP loopback, batas request/file, routes dan CLI; jalankan tes task dan full suite.

## Task 2: Dashboard browser dan packaging
**Files:** Create src/tradebot/web/assets/{index.html,styles.css,app.js,chart.js,favicon.svg}; tests/web/test_chart.cjs. Modify pyproject.toml, README.md.
**Interfaces:** GET /api/state menjadi satu sumber state. Chart helper menghasilkan koordinat dari candle+feature strings, tidak pernah mengubah data backend.
- [x] Tes perilaku chart geometry/invalid/nonfinite/constant prices dan asset HTTP sebelum implementasi; jalankan RED.
- [x] Buat UI empty-first, status, candle/EMA chart dari data valid, ATR/tabel, Claude placeholder, refresh/polling, error clearing, navigasi dan dialog panduan. Jalankan GREEN dan cek JS syntax.
- [x] Tambahkan tradebot-web script dan package-data; dokumentasikan cara jalan dan batasan saat ini tanpa mengklaim integrasi tersedia.

## Task 3: Verifikasi dan review
- [x] Jalankan full pytest, node tests, pip check; bangun wheel ke scratch dan cek aset/entry point.
- [x] Jalankan server lokal yang sebenarnya; buka browser, periksa desktop/mobile, klik navigasi/panduan/refresh, empty/error/snapshot states, screenshot serta console.
- [ ] Review source baru dengan reviewer fresh, tangani Critical/Important memakai RED->GREEN. Catat minor tersisa dan hasil aktual di ledger.
- [ ] Pastikan source inti yang tidak ditarget tetap sama; server user tersisa hanya yang sengaja dijalankan. Laporkan alamat lokal dan batas yang belum tersedia.

Tidak ada langkah commit: Git root adalah direktori home yang tidak terkait proyek.
