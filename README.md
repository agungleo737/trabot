# Tradebot: aplikasi trading dengan Claude API

Target proyek adalah aplikasi yang mengikuti pasar nyata dengan bot analis teknikal/fundamental berotak Claude melalui Anthropic API. Tidak ada training ulang atau fine-tuning. Workflow utama terbaru: [workflow v2 — Claude, broker API dan Telegram](../WORKFLOW_AI_TRADING_BOT_v2.md). Penjelasan pendamping: [arsitektur Claude](docs/CLAUDE_TRADING_ARCHITECTURE.md) dan [pemetaan v2](docs/WORKFLOW_V2_ALIGNMENT.md).

Status kode saat ini mencakup fondasi domain/config/data/ledger offline, feature EMA20/EMA50/ATR14 di Python dan dashboard browser lokal read-only. Claude API, feed pasar nyata, Telegram, tool web/PDF dan executor belum terhubung. Fixture sintetis hanya alat pengembangan, bukan produk simulator atau data pasar nyata.

## Yang sudah ada (bukan klaim integrasi live)

- `src/tradebot/domain.py`: MarketId, Candle, Signal, RiskPolicy; nilai uang/harga/quantity berikutnya memakai kontrak Decimal, timestamp aware dinormalisasi UTC, OHLC dan expiry divalidasi.
- `src/tradebot/config.py`: YAML fail-closed; paper saja, tanpa leverage/short, whitelist eksplisit, risiko paper dibatasi, model immutable. Unknown fields, duplicate keys, YAML aliases/merge, tag berbahaya, float untuk angka keuangan dan konfigurasi terlalu besar ditolak.
- `configs/paper.yaml`: contoh sintetis SIM/USDT pada venue paper. Bukan pilihan exchange/instrumen yang sudah disetujui.
- `tradebot` / `python -m tradebot`: validasi saja. Output `trading_enabled: false` selalu. Tidak ada order, API key, koneksi exchange atau pemakaian LLM.
- `strategy_cards/trend.md`: hipotesis EMA trend dengan entry/exit/stop, warmup dan batas evaluasi. Kodenya belum diimplementasikan.
- Data final/point-in-time validation, Parquet lossless dengan checksum manifest, serta ledger SQLite replayable dan reservasi cash bersama.
- `examples/offline_demo.py`: artefak pengembangan untuk menguji akuntansi; bukan arah produk dan bukan eksekusi pasar. Lihat [bukti data/ledger](docs/offline-data-ledger.md).
- `src/tradebot/features.py`: feature EMA20/EMA50/ATR14 dari snapshot tervalidasi, Decimal dan output READY/WAIT immutable; READY bukan sinyal atau izin order. Lihat [kontrak feature](docs/technical-features.md).
- Test konfigurasi/domain/CLI/data/ledger/feature dan demo tanpa API key dan tanpa jaringan.

RiskPolicy saat ini hanya kontrak konfigurasi, BUKAN risk engine akun. Candle yang belum final bisa direpresentasikan untuk transport data, tetapi boundary validasi history/snapshot menolaknya; freshness, missing interval, available_at dan clock drift diperiksa di lapisan data. Ledger menolak saldo tidak cukup/oversell saat mengaplikasikan fill offline. Signal SELL tetap tidak mengeksekusi order; sizing, protective exit dan order lifecycle menjadi milestone berikutnya.

## Buka dashboard lokal

```bash
python -m tradebot.web --config configs/paper.yaml
```

Buka `http://127.0.0.1:8765`. Default data/Claude belum terhubung; tidak ada harga contoh atau order. Snapshot JSON lokal dapat disediakan lewat `--snapshot`, lalu divalidasi dengan modul yang sudah ada. [Cara pakai dan batasan](docs/local-dashboard.md).

## Checklist progres

Centang berikut menyatakan implementasi dan verifikasi pada cakupan yang disebutkan, bukan persetujuan live atau penutupan review historis.

- [x] Domain/config ketat, fixture paper dan CLI validasi saja.
- [x] Validasi history/snapshot offline serta Parquet+checksum manifest.
- [x] Ledger SQLite, reservasi cash, fill idempotent dan replay offline.
- [x] Feature EMA20/EMA50/ATR14 versioned, immutable dan fail-closed.
- [x] Timestamp snapshot/candle yang overflow saat normalisasi UTC menghasilkan WAIT/invalid_snapshot; delapan kasus regresi lulus.
- [x] Seluruh parameter context Decimal eksplisit; perubahan DefaultContext tidak mengubah hasil/status; tiga kasus regresi lulus.
- [x] Dua temuan Important review feature diperbaiki lewat RED -> GREEN; bukan klaim review independen kedua.
- [x] Verifikasi perbaikan: 230 tes lulus, pip check bersih, compileall berhasil; CLI tetap trading_enabled=false.
- [ ] Feed pasar nyata dan keputusan venue/simbol/timeframe aktual.
- [ ] Gateway Claude beserta model ID, budget, timeout dan kontrak respons.
- [ ] Telegram, whitelist pemilik, approval dan state machine mode.
- [ ] Strategi/signal combiner, risk engine akun dan executor PAPER/reconciliation.
- [ ] Forward paper/drill gangguan dan opt-in LIVE_CONFIRM terpisah; LIVE_AUTO di luar MVP.
- [x] Kerangka dashboard browser lokal; status koneksi, grafik/tabel dari snapshot valid, tanpa data dummy atau order.
- [ ] Tool web/PDF, memori riset dan integrasi UI dengan feed/Claude.
- [ ] Refresh ekspor Graphify untuk dashboard baru dan lengkapi semantik dokumen.
- [ ] Review historis foundation/data-ledger yang sebelumnya diblokir; tetap OPEN, tidak ditutup oleh review feature.

## Setup Windows (Git Bash)

Butuh Python >=3.13 dan akses indeks paket saat instalasi pertama. Untuk Python Laragon yang tersedia di mesin ini:

```bash
cd 'C:/Users/Agungleo/OneDrive/Documents/gitub/Trading/trading-bot'
export TMPDIR='C:/Users/Agungleo/AppData/Local/hermes/cache/scratch'
export TMP="$TMPDIR" TEMP="$TMPDIR"
C:/laragon/bin/python/python-3.13/python.exe -m venv "$TMPDIR/tradebot-foundation-venv"
source "$TMPDIR/tradebot-foundation-venv/Scripts/activate"
python -m pip install -r requirements-dev.lock
python -m pip install --no-build-isolation --no-deps -e .
python -m pytest -q
python -m tradebot --config configs/paper.yaml
```

Lingkungan verifikasi awal dibuat di direktori scratch di luar OneDrive; scratch dapat dibersihkan otomatis, jadi buat ulang bila hilang. Jika memakai instalasi Python lain, ganti executable pembuat venv. Jangan instal dependency ke environment Hermes global.

CLI berhasil berarti konfigurasi valid saja, bukan izin/readiness untuk trading. Exit code konfigurasi ditolak adalah 2. Pesan error publik sengaja tidak menyertakan nilai/path input, supaya secrets yang salah ditempel tidak ikut tercetak. Periksa struktur secara lokal; jangan menempelkan config berisi kredensial ke chat.

Pydantic dapat melewati validasi melalui API trusted seperti `model_construct` atau `model_copy(update=...)`; jangan gunakan API tersebut untuk input tidak tepercaya. Gunakan `load_settings` pada boundary konfigurasi dan konstruktor/model_validate untuk domain. Jangan serialisasi raw validation errors yang menyertakan input.

## Konfigurasi

Whitelist wajib nonkosong, simbol kanonis `BASE/QUOTE` uppercase, tanpa wildcard, duplikat atau suffix derivatif. Venue milestone ini hanya `paper`; variabel lingkungan tidak bisa mengaktifkan live. Tidak ada pengambilan key dari environment karena belum ada konsumen API.

Semua fraksi risiko dalam YAML wajib berupa string desimal berpetik, bukan float. Default dan batas atas contoh paper: per-trade `0.0025`, per-aset `0.10`, total `0.20`, daily loss `0.01`, drawdown `0.05`, maksimal dua posisi. Boleh lebih ketat, tidak lebih longgar. Bukan rekomendasi modal/risk pribadi, dan batas ini belum diterapkan ke akun mana pun.

## Prioritas berikutnya

1. Putuskan pasar/venue/simbol/timeframe, model Claude, budget dan pemilik Telegram. Tidak membuat akun atau kredensial pada tugas dokumentasi ini.
2. Pilih dan hubungkan feed pasar nyata tervalidasi. Perhitungan feature EMA20/EMA50/ATR14 sudah tersedia; indikator tambahan dan regime belum tersedia.
3. Claude analyst read-only dengan JSON ketat, batas biaya, timeout dan validasi snapshot/TTL.
4. Telegram ANALYZE_ONLY: sinyal, Approve/Reject, whitelist pemilik dan audit; persetujuan pada mode ini tetap tidak mengirim order.
5. Risk engine, reservasi, persistent intent, executor PAPER dan reconciliation.
6. Forward paper serta drill gangguan sebelum persetujuan LIVE_CONFIRM kecil; tiap order live memerlukan konfirmasi.
7. LIVE_AUTO ditunda dan bukan MVP. Skill web/PDF dan memori riset tetap rancangan pendamping, bukan kemampuan yang telah tersedia.

Workflow v2 kembali menetapkan PAPER/forward paper sebagai gate sebelum LIVE_CONFIRM, bukan produk simulator tersendiri. Mode ANALYZE_ONLY/PAPER/LIVE_CONFIRM/LIVE_AUTO di workflow adalah kontrak target; konfigurasi paper fixture saat ini belum mengimplementasikan state machine mode tersebut. Tes dan pengaman dipertahankan; tidak ada order, token Telegram atau biaya API yang diaktifkan oleh pembaruan MD/graph.

Real venue/symbol, dataset range, holdout, biaya, modal dan batas risiko live masih belum dipilih. Tidak ada live adapter/opt-in dalam paket ini. Tidak ada commit/push dilakukan. Jangan simpan secrets, SQLite live, data pasar besar atau cache di Git/OneDrive.

## Panduan agent

Baca skill Graphify sebelum pertanyaan/perubahan proyek. Bila `graphify-out/graph.json` tersedia, query graph yang ada lebih dulu; jangan membuat graph baru hanya karena diminta membaca skill. Graph harus mencakup kode DAN MD, termasuk keputusan produk terbaru; graph bukan memori riset pasar milik bot. Graph yang diperiksa sudah mencakup modul EMA/ATR; ekstraksi semantik MD belum lengkap. Modul/dashboard lokal baru pada tahap berikutnya belum di-refresh ke Graphify. Periksa source dan manifest, bukan catatan milestone lama saja.

Saat memperbarui graph, pertahankan `.graphify_build.json` dengan `code_only: false`, baca `.graphifyignore`, dan cek perubahan dokumen juga. Perubahan Markdown memerlukan ekstraksi semantik; keberhasilan AST saja tidak membuktikan workflow v2 sudah terindeks. Verifikasi coverage setiap MD, endpoint/relasi, hasil ekspor dan manifest tanpa perubahan tertunda. Detail prosedur ada pada skill Graphify (`references/update.md`).

Folder ini belum memiliki repositori Git sendiri; root Git yang diwarisi dari direktori home bukan riwayat proyek. Jangan menandai graph fresh berdasarkan commit induk tersebut. Pemakaian token semantik yang tidak disediakan runtime harus dicatat **unknown**, bukan nol. Status fitur implemented/planned/ambiguous harus tetap dibedakan; dua ambiguitas v2 tidak boleh diputuskan oleh pembaruan graph.

