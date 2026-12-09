# Workflow AI Trading Bot (v2): Claude + Broker API + Telegram

## 0. Status dokumen

- Ini **desain dan roadmap**, bukan klaim seluruh sistem sudah berjalan. Checklist bagian 12 membedakan fondasi/fitur yang sudah diverifikasi dari integrasi yang masih direncanakan; nama dan signature modul rancangan tidak otomatis sama dengan kode aktual.
- Dokumen ini **tidak** mengaktifkan live trading, tidak membeli API, dan tidak mengubah akun apa pun.
- Bot **bisa rugi**. Tidak ada janji profit, win rate tinggi, atau AI yang tahu harga berikutnya.
- Perubahan dari v1: ditambah lapisan **Telegram** (sinyal + perintah), mode operasi bertahap, dan urutan **MVP** yang lebih ringkas.
- Dokumen ini bukan nasihat keuangan. Keputusan pasar, modal, dan risiko tetap di tangan pemilik bot.

## 1. Tujuan

Aplikasi trading dengan alur:

1. Data pasar nyata masuk, divalidasi, dan dihitung indikatornya oleh Python.
2. Claude (lewat Anthropic API) menganalisis snapshot data tersebut dan menghasilkan **sinyal terstruktur** (BUY / SELL / WAIT + alasan).
3. Sinyal dikirim ke **Telegram**. Pemilik bot menyetujui atau menolak.
4. Sinyal yang disetujui masuk ke **risk engine** lalu **executor** yang berbicara ke API broker/exchange.
5. Semua kejadian dicatat (audit) dan dilaporkan kembali ke Telegram.

Prinsip utama:

- Claude adalah **analis**, bukan eksekutor. Teks dari Claude atau dari Telegram tidak pernah langsung menjadi order.
- Tidak ada training ulang atau fine-tuning. API key Anthropic hanya kredensial akses.
- "Canggih" di sini = data bersih, risiko terkendali, eksekusi bisa dipulihkan, hasil bisa diaudit.

## 2. Arsitektur

```text
Data pasar (REST/WebSocket)
        |
Validasi: timestamp, candle final, stale, outlier
        |
Feature engine (Python): return, ATR, MA, volatilitas, regime
        |
Claude analyst (Anthropic API, read-only, JSON ketat)
        |
Signal (BUY/SELL/WAIT, TTL, evidence)
        |
Telegram bot --> pemilik: [Approve] [Reject]
        |
Risk engine (deterministik) + reservasi cash
        |
Persist order intent (DB) + idempotency
        |
Executor --> API broker/exchange
        |
Order events + fills --> ledger --> reconciliation
        |
Monitoring, alert (Telegram), jurnal harian
```

Aturan arsitektur:

- LLM ada di jalur **analisis**, bukan jalur emergency stop. Kalau API Claude down, risk monitoring dan proteksi posisi tetap jalan.
- Claude **tidak** memegang key broker dan tidak bisa memanggil executor.
- Telegram bot hanya **antarmuka**. Logika order ada di executor dan risk engine.
- LLM tidak dipanggil tiap tick. Panggil hanya saat candle final atau event relevan, dan cache hasil per snapshot.

## 3. Dua jenis API key (plus token Telegram)

| Kredensial | Dipakai oleh | Catatan |
|---|---|---|
| API key Anthropic | AI gateway | Dari console Anthropic, bayar per token. **Terpisah** dari langganan Claude.ai. Pasang spending cap dan rate limit. |
| API key broker/exchange | Executor saja | Mulai dari read-only dan sandbox/paper. Untuk live: permission minimum, **tanpa izin withdraw**, IP allowlist bila tersedia. |
| Token bot Telegram | Telegram handler saja | Dari BotFather. Kalau bocor: revoke di BotFather. |

Aturan:

- Tiga kredensial ini tidak boleh digabung, tidak masuk prompt, dan tidak diberikan ke Claude sebagai input tool.
- Simpan di environment variable atau secret store (`.env` di luar Git). Jangan di file MD, Git, screenshot, log, atau chat.
- Kalau key pernah bocor: stop proses, revoke/rotate di provider, audit order dan usage. Mengganti nama file tidak cukup.

## 4. Mode operasi (bertahap)

| Mode | Fungsi | Order ke broker? |
|---|---|---|
| `ANALYZE_ONLY` | Hitung fitur, Claude analisis, kirim sinyal ke Telegram | Tidak |
| `PAPER` | Sinyal disetujui dieksekusi di akun demo/sandbox | Hanya paper |
| `LIVE_CONFIRM` | Live kecil, **setiap order** wajib di-approve manual lewat Telegram | Ya, dengan konfirmasi |
| `LIVE_AUTO` | Order otomatis dalam batas risk policy | Ya. **Ditunda**, tidak bagian MVP |

Aturan mode:

- Default saat start: `ANALYZE_ONLY` atau `PAPER`, tidak pernah live.
- Naik mode harus lewat konfigurasi eksplisit dan konfirmasi dua langkah, bukan dari teks AI.
- Perubahan strategi, model, prompt, risk policy, atau exchange mengembalikan sistem ke gate paper.

## 5. Lapisan Telegram

### 5.1 Alur kerja

1. Strategi/feature engine menghasilkan kandidat, Claude menambah analisis.
2. Bot mengirim pesan sinyal ke chat pemilik: pair, sisi, harga referensi, stop, alasan ringkas, `signal_id`, dan **waktu kadaluarsa**.
3. Pemilik menekan tombol inline **Approve** atau **Reject** (atau perintah `/approve <signal_id>`).
4. Handler memverifikasi: pengirim sah, sinyal belum kadaluarsa, belum pernah diproses, snapshot masih valid.
5. Sinyal lolos ke risk engine. Jika ditolak risk engine, bot melaporkan alasannya dan **nol order** terkirim.
6. Hasil order (diterima, partial fill, filled, ditolak, UNKNOWN) dikirim balik ke Telegram.

### 5.2 Perintah yang disarankan

| Perintah | Fungsi |
|---|---|
| `/status` | Mode, saldo/equity dari ledger, posisi, order terbuka, status feed |
| `/signals` | Sinyal aktif yang belum kadaluarsa |
| `/approve <id>` | Setujui sinyal (juga tersedia sebagai tombol) |
| `/reject <id>` | Tolak sinyal |
| `/mode paper` atau `/mode live` | Minta ganti mode. Live butuh konfirmasi kedua (kode sekali pakai atau tombol "YA, LIVE") |
| `/pause` | Berhenti menerima entry baru |
| `/resume` | Lanjut, hanya jika health check lolos |
| `/killswitch` | Stop entry baru, batalkan pending entry sesuai policy, proteksi exit tetap |
| `/report` | Ringkasan harian dari ledger |

"Mulai trading" artinya mengaktifkan mode di executor (misalnya `/mode paper`). Itu **tidak** melewati risk engine dan tidak mengirim order sendiri.

### 5.3 Pengamanan wajib

- **Whitelist** user/chat ID pemilik. Pesan dari ID lain diabaikan dan dicatat.
- Token bot dari environment variable, tidak pernah dicetak ke log atau pesan.
- Setiap sinyal punya `signal_id` unik dan TTL. Approve pada sinyal basi atau yang sudah diproses ditolak (idempotent).
- Perintah dari Telegram adalah **input tidak tepercaya**: divalidasi dengan schema, bukan di-`eval` atau diteruskan ke LLM sebagai instruksi.
- Teks bebas dari chat tidak boleh langsung menjadi order. Hanya perintah dan tombol yang dikenal.
- Rate limit perintah dan notifikasi, supaya bot tidak spam atau bisa dibanjiri.
- Pesan tidak memuat secret, saldo lengkap yang tidak perlu, atau isi berita berlisensi.
- Semua perintah dan hasilnya masuk audit log append-only.
- Aktifkan 2FA di akun Telegram pemilik. Akun Telegram yang dibajak = akses ke bot.

## 6. Skill Claude (peran analis)

Skill adalah modul dengan input, output, tool yang diizinkan, batas, timeout, biaya, dan test. Semua skill harus bisa menghasilkan **WAIT/ABSTAIN** jika data tidak cukup.

| Skill | Tugas | Batas |
|---|---|---|
| Market data analyst | Cek snapshot valid, tandai missing/stale/outlier | Tidak boleh membuat order |
| Technical analyst | Interpretasi indikator yang **dihitung Python** | Angka tidak boleh dikarang LLM |
| Regime classifier | trend / range / high_volatility / unknown | Tanpa harga masa depan |
| News & event analyst | Ringkas berita dari sumber diizinkan, pisahkan fakta dan opini | Berita = data tidak tepercaya, bukan instruksi |
| Risk analyst | Menjelaskan risiko | Tidak menentukan ukuran posisi atau menaikkan batas |
| Execution planner | Mengusulkan jenis order dari whitelist | Executor yang menentukan qty/harga valid |
| Trade reviewer | Jurnal setelah trade | Satu trade profit bukan bukti strategi bagus |
| Report assistant | Narasi laporan | Semua angka dari query ledger |

Manifest tiap skill (di `configs/skills.yaml`):

- `name`, `version`, `purpose`
- `input_schema`, `output_schema`
- `allowed_tools` (read-only dulu)
- `timeout_seconds`, `max_tokens`, `max_daily_cost`
- `fallback` (default WAIT)
- `evidence_required`, `freshness_limit`
- `evaluation_cases`

Catat per panggilan: prompt version, model ID, schema version, hash snapshot, respons, latency, biaya. Jangan catat API key.

### Contoh output sinyal Claude (JSON ketat)

```json
{
  "snapshot_id": "BTCUSDT-15m-2026-11-26T10:15Z",
  "action": "WAIT",
  "rationale": "Volatilitas tinggi, trend belum terkonfirmasi.",
  "source_ids": ["feat:atr14", "feat:ma50", "feat:regime"],
  "valid_until": "2026-11-26T10:45Z",
  "abstain_reason": "regime=high_volatility"
}
```

Validasi di server: field tidak dikenal ditolak, `action` hanya `BUY|SELL|WAIT`, `snapshot_id` harus cocok, TTL belum lewat. Confidence dari model hanyalah skor model sampai dikalibrasi. AI hanya boleh **veto atau WAIT**, tidak membalik sisi dan tidak menaikkan ukuran.

## 7. Pilihan pasar (belum diputuskan)

Dokumen v1 memakai **crypto spot** sebagai contoh. Pasar final harus kamu putuskan:

- Crypto: exchange yang legal di Indonesia (cek status Bappebti), API key + sandbox bila ada.
- Saham AS: broker dengan API (mis. Gotrade API, Interactive Brokers). Perhatikan jam pasar, corporate actions, settlement.
- Forex/CFD: MT5/EA atau API broker. Cek legalitas dan perizinan broker.

Jangan mengganti simbol crypto dengan saham lalu menganggap mesinnya sama. Adapter, kalender sesi, tick size, komisi, dan aturan legal berbeda.

Batas awal yang disarankan:

- Spot saja. Tanpa leverage, short, margin, futures, opsi.
- Simbol likuid dan di-whitelist.
- Keputusan berbasis **candle tertutup**, timeframe awal 15 menit atau 1 jam.
- Tanpa martingale, menggandakan posisi untuk mengejar rugi, atau averaging down tanpa aturan teruji.
- Strategi tidak boleh ditulis ulang atau diaktifkan sendiri oleh AI saat live.

## 8. Risk engine (harus lebih kuat daripada AI)

Contoh konfigurasi konservatif untuk **paper/uji**, bukan rekomendasi pengelolaan modal pribadi:

- Maks risiko rencana per trade 0,25% equity (jarak entry-stop). Kerugian aktual bisa lebih besar karena gap/slippage.
- Maks notional per aset 10% equity.
- Maks total notional posisi 20% equity.
- Maks 2 posisi. Pending order ikut dihitung exposure dan cash.
- Daily loss cap 1% (realized + unrealized, hari UTC).
- Drawdown circuit breaker 5% terhadap high-water equity.
- Jika ukuran aman di bawah minimum order venue: **jangan trade**.
- Stop/exit harus punya implementasi nyata (native stop/OCO bila didukung dan diuji). Stop order spot tidak menjamin harga exit.
- Fail closed: saldo/state/data tidak bisa dipercaya berarti tidak ada entry.
- Reset circuit breaker mengikuti aturan waktu/review eksplisit, bukan karena AI bilang pasar membaik.

Cash tersedia = saldo bebas terverifikasi dikurangi reservasi lokal. Dua strategi tidak boleh memakai saldo yang sama (reservasi atomik, dites dengan transaksi konkuren).

## 9. Lifecycle order dan recovery

State minimum:

`CREATED -> RISK_APPROVED -> PERSISTED -> SUBMITTING -> OPEN -> PARTIALLY_FILLED -> FILLED`

Cabang: `REJECTED`, `CANCEL_REQUESTED`, `CANCELLED`, `EXPIRED`, `UNKNOWN`, `RECONCILING`.

Aturan penting:

- Simpan intent ke DB **sebelum** kirim ke jaringan.
- Timeout submit tidak membuktikan order gagal. **Jangan blind retry.** Cek order/trade/saldo di venue dulu.
- Pakai `client_order_id` unik. Kalau venue tidak mendukung lookup/idempotency memadai, jangan jalankan live tanpa pengawasan.
- Partial fill mengubah posisi, cash, dan kebutuhan exit.
- Event cancel, order, dan fill bisa datang tidak berurutan. Rekonsiliasi cumulative fills dan trade ID.
- Setelah restart: baca intent lokal + order/fill/saldo remote sebelum entry baru.
- WebSocket tidak selalu lengkap: gabungkan dengan REST reconciliation terjadwal.
- Satu proses pemilik submit order per akun (MVP).
- Kill switch: stop entry baru, **tidak** otomatis market-sell semua aset.

## 10. Struktur proyek (versi ringkas untuk MVP)

```text
trading-bot/
  pyproject.toml
  .env.example            # contoh nama variabel, tanpa nilai asli
  configs/
    settings.yaml         # mode, simbol, timeframe, risk policy
    skills.yaml
  src/tradebot/
    config.py             # load_settings, live gate
    domain.py             # Candle, Signal, RiskDecision, OrderIntent, ...
    data.py               # fetch/stream + validasi candle
    features.py           # indikator + regime (Python)
    ai_gateway.py         # panggil Claude, parse + validasi JSON, budget
    telegram_bot.py       # whitelist, tombol approve/reject, perintah
    risk.py               # sizing, limit, reservasi
    executor.py           # adapter broker (paper dulu), state machine order
    ledger.py             # SQLite: intents, fills, saldo, audit
    app.py                # orkestrasi
  tests/
```

Catatan:

- Proyek ini **terpisah** dari scanner AegisStrike. Dependency dan permission-nya berbeda.
- Stack: Python, Pydantic, `Decimal` untuk uang/qty/harga, pandas/NumPy, SQLite, pytest, library Telegram bot, broker SDK resmi atau CCXT (cek dukungan per exchange).
- Data besar, secrets, DB live, dan cache di luar Git dan folder sinkronisasi.
- Untuk live 24/7 pakai host stabil (VPS), bukan laptop yang bisa sleep.

Contoh `.env.example`:

```text
ANTHROPIC_API_KEY=
BROKER_API_KEY=
BROKER_API_SECRET=
TELEGRAM_BOT_TOKEN=
TELEGRAM_ALLOWED_CHAT_ID=
```

## 11. Backtest yang tidak menipu (ringkas)

- Pakai data venue yang relevan, UTC, candle final, dan informasi yang tersedia **pada saat itu**.
- Sinyal dari close candle paling cepat dieksekusi pada event berikutnya, bukan di close yang baru diketahui.
- Masukkan fee, spread, slippage, min notional, lot size, latency, partial fill, gap.
- Jika stop dan target tersentuh di candle yang sama dan urutannya tidak diketahui, pakai asumsi konservatif.
- Pisahkan development, validation, dan final holdout. Catat **semua** percobaan, bukan hasil terbaik saja.
- Berita hari ini tidak sah untuk menjelaskan keputusan masa lalu. LLM bisa tahu kejadian setelah periode backtest (knowledge leakage). Uji komponen berita/LLM dengan **forward paper test**.
- Bandingkan dengan: tanpa trading, buy-and-hold (exposure sama), dan strategi yang sama tanpa AI.
- Metrik: net return setelah biaya (termasuk biaya API), max drawdown, profit factor, expectancy, jumlah trade, fill/reject rate, slippage, valid-JSON rate, biaya per keputusan, performa dengan vs tanpa AI.
- Win rate saja tidak cukup. Paper profit bukan jaminan live profit.

## 12. Urutan pengerjaan (MVP)

Centang berarti kemampuan terbatas tersebut sudah diimplementasikan dan diuji, bukan seluruh tahap selesai atau izin live. Bukti terbaru: `trading-bot/README.md`, `trading-bot/docs/technical-features.md` dan ledger perbaikan feature. Suite perbaikan: 230 tes lulus; CLI tetap `trading_enabled: false`. Review historis foundation/data-ledger tetap OPEN. Ekspor Graphify belum diperbarui setelah milestone feature.

### Tahap 1: Keputusan dan fondasi

- [ ] Pilih pasar, broker/exchange legal, simbol, timeframe, modal uji, batas rugi.
- [ ] Buat akun demo/sandbox dan API key broker **read-only** dulu.
- [ ] Buat akun Anthropic API, set spending cap. Buat bot Telegram lewat BotFather, catat chat ID sendiri.
- [x] `config.py` + `domain.py`: konfigurasi fixture paper, tolak live dan key di config publik; bukan state machine mode operasional v2.

### Tahap 2: Data dan fitur

- [ ] Hubungkan feed/provider pasar nyata dan ambil candle; venue/simbol aktual belum dipilih.
- [x] Validasi history/snapshot offline: duplikat, gap, candle belum final, timestamp, stale dan clock drift. Tidak mengklaim feed nyata terhubung.
- [x] Simpan/muat ulang Parquet lossless dengan checksum manifest.
- [x] Hitung EMA20, EMA50 dan ATR14 di Python; data kurang menghasilkan WAIT, bukan sinyal trading.
- [x] Perbaiki boundary feature untuk overflow UTC dan isolasi seluruh parameter Decimal dari DefaultContext; 11 kasus regresi baru RED lalu GREEN.
- [ ] Tambahkan indikator/regime lain dan integrasikan alur feed nyata -> feature -> analyst; belum ada signal combiner/strategi runtime.

### Tahap 3: Claude analyst (read-only)

- [ ] Gateway Claude: timeout, budget, JSON ketat, versi prompt.
- [ ] Test: JSON rusak, snapshot tidak cocok, proposal kadaluarsa, timeout/429, prompt injection lewat berita.
- [ ] Pastikan model tidak punya akses ke executor atau key broker.

### Tahap 4: Telegram `ANALYZE_ONLY`

- [ ] Kirim sinyal ke Telegram dengan TTL dan tombol Approve/Reject (belum ada order).
- [ ] Test: chat ID asing ditolak, approve sinyal basi ditolak, approve ganda tidak diproses dua kali.

### Tahap 5: Risk engine dan executor paper

- [x] Fondasi akuntansi offline: ledger SQLite, reservasi cash atomik, fill idempotent dan replay; belum merupakan order lifecycle atau risk engine akun.
- [ ] Sizing, limit, integrasi reservasi ke lifecycle order, daily loss dan drawdown akun.
- [ ] Persist intent, submit, fill dedup, UNKNOWN, reconciliation.
- [ ] Test: risk menolak berarti nol panggilan create-order; timeout submit tidak bikin order ganda; restart saat partial fill; kill switch.

### Tahap 6: Paper trading forward

- [ ] Jalankan beberapa minggu melewati beberapa kondisi pasar. Durasi saja bukan bukti cukup, perlu jumlah trade memadai.
- [ ] Ukur fill, lag, biaya AI, reconnect, restart, rate limit. Latih drill API down dan DB gagal.
- [ ] Ingat: paper fill biasanya lebih optimistis daripada live.

### Tahap 7: Live kecil (opt-in)

- [ ] Persetujuan terpisah soal venue/akun, modal, batas rugi, versi policy.
- [ ] Key tanpa withdraw, akun/subaccount khusus, IP allowlist bila ada. Cek legalitas dan ketentuan platform.
- [ ] Mulai `LIVE_CONFIRM` (approve tiap order). Jangan otomatis menaikkan modal saat profit.
- [ ] `LIVE_AUTO` hanya dipertimbangkan setelah bukti panjang. Tidak bagian MVP.

## 13. Kriteria penerimaan

Engineering:

- Default paper. Live tidak mungkin aktif hanya dari teks AI atau pesan Telegram.
- Semua keputusan risk yang ditolak menghasilkan **nol** create-order call.
- Uang/qty/harga memakai `Decimal`, precision sesuai venue.
- Tidak ada duplicate fill atau double reservation.
- Recovery dari UNKNOWN tidak membuka exposure baru sebelum rekonsiliasi.
- AI atau Telegram down tidak mematikan risk monitoring dan proteksi exit.
- Secrets tidak muncul di prompt, log, audit, exception, atau pesan Telegram.
- Kill switch **diuji**, bukan sekadar tombol.

Riset:

- Tidak ada lookahead pada test yang didefinisikan; keterbatasan deteksi dilaporkan.
- Return dihitung net biaya dan dibandingkan baseline.
- Final holdout tidak dipakai memilih parameter.
- Komponen AI dipertahankan hanya jika peningkatannya terukur.
- Hasil negatif adalah deliverable yang sah.

## 14. Runbook insiden

| Kejadian | Tindakan |
|---|---|
| Feed stale | Stop entry, tandai snapshot invalid, reconnect + backfill, verifikasi sebelum lanjut |
| LLM timeout/429 | Analisis dianggap tidak tersedia, entry yang bergantung AI jadi WAIT. Jangan ganti provider otomatis |
| Order UNKNOWN | Freeze entry terkait, cek order/trade/saldo di venue, reconcile, alert. **Jangan kirim order kedua** |
| Exchange down | Jangan spam retry. Laporkan exposure dan status order terakhir yang diketahui |
| DB gagal | Stop submission baru. Jangan trading tanpa persist intent |
| Limit rugi harian/drawdown tercapai | Stop entry, alert Telegram. Exit mengikuti aturan proteksi, bukan panic sell |
| Token Telegram bocor | Revoke di BotFather, ganti token, audit perintah terakhir |
| API key bocor | Stop proses, revoke/rotate di provider, audit order dan usage |

## 15. Anggaran API dan resource

- Estimasi biaya = jumlah request x rata-rata token input/output x tarif model **yang diverifikasi saat setup**, ditambah data pasar, hosting, fee broker, storage.
- Tetapkan spending cap harian/bulanan dan alarm. Pakai angka usage aktual dari provider untuk audit.
- Modal trading **tidak** dihitung sebagai anggaran API.
- Laptop cukup untuk prototipe, backtest kecil-menengah, dan paper. Live 24/7 sebaiknya di host stabil.
- Model ID Claude belum dipilih. Isi sesuai dokumentasi Anthropic saat setup, jangan hardcode asumsi.

## 16. Yang ditunda

- Futures, leverage, opsi, short selling.
- High-frequency trading dari laptop/LLM API.
- Arbitrase lintas exchange yang mengabaikan fee, delay transfer, dan counterparty risk.
- Martingale/grid tanpa batas rugi yang terbukti.
- RL online memakai uang nyata.
- Strategi yang menulis ulang dan men-deploy dirinya sendiri.
- Banyak agent saling debat tanpa rubrik/metrik.
- Sentimen media sosial tanpa data historis sah dan kontrol manipulasi.
- UI mewah sebelum state, risk, dan recovery benar.
- `LIVE_AUTO` penuh.

## 17. Global constraints

Order uang nyata selalu opt-in eksplisit. Claude hanya analis, tanpa fine-tuning. Tidak ada leverage di MVP. Proposal LLM tidak berotoritas. Key Anthropic, key broker, dan token Telegram terpisah. Risk engine dan executor deterministik. Data, berita, dan pesan Telegram diperlakukan sebagai tidak tepercaya. Secrets tidak masuk Git, log, prompt, atau chat.

## 18. Keputusan yang masih harus kamu ambil

1. Pasar: crypto, saham AS, atau forex?
2. Exchange/broker dan data provider (cek legalitas di Indonesia).
3. Model ID Claude dan budget API/hosting bulanan.
4. Simbol, timeframe, dan toleransi risiko.
5. Apakah awalnya cukup `ANALYZE_ONLY` + `PAPER`, atau langsung target `LIVE_CONFIRM` setelah paper.

## 19. Referensi

- Alpaca paper trading (beda paper vs live): https://docs.alpaca.markets/docs/paper-trading
- CCXT manual (abstraksi exchange, limits, precision): https://github.com/ccxt/ccxt/wiki/manual
- Freqtrade lookahead analysis: https://www.freqtrade.io/en/stable/lookahead-analysis/

Referensi bukan rekomendasi venue atau jaminan akses akun. Dukungan API, biaya, legalitas, dan permission harus dicek ulang pada provider yang akhirnya dipilih.
