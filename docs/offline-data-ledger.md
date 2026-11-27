# Data dan ledger offline

Milestone ini memvalidasi candle sintetis, menyimpan/membaca Parquet dan mencatat transaksi akun paper dalam SQLite. Tidak ada market download, strategi, order submission, koneksi exchange, atau API berbayar. CLI utama tetap validasi konfigurasi saja.

## Menjalankan bukti end-to-end

Dari folder `trading-bot/`, gunakan virtualenv pada README, lalu:

```bash
export TMPDIR='C:/Users/Agungleo/AppData/Local/hermes/cache/scratch'
export TEMP="$TMPDIR" TMP="$TMPDIR"
python -m pytest -q
python examples/offline_demo.py --output-root "$TMPDIR/tradebot-offline-evidence"
python -m pip check
python -m compileall -q src examples
```

Setiap pemanggilan demo membuat subfolder unik. Parquet, manifest dan SQLite berada di bawah output-root, bukan source atau OneDrive. Pilih lokasi yang tidak tersinkronisasi; parameter ini tidak otomatis menolak folder cloud. Scratch bersifat sementara, bukan penyimpanan state live.

Demo membuat tiga candle 1h final SIM/USDT, memvalidasi dan melakukan roundtrip Parquet, lalu mencatat deposit sintetis 1000 USDT, reservasi 150, BUY parsial 1 SIM seharga 100 dengan fee 1 USDT, dan pelepasan sisa reservasi melalui PAPER_CANCELLED. Fill ditentukan secara eksplisit sebagai fixture akuntansi, BUKAN hasil simulasi eksekusi; harga candle lama tidak boleh dianggap harga yang dapat dieksekusi saat ini. Mark akhir memakai close candle terakhir. Akun kemudian dibuka ulang dan snapshot/audit dibandingkan dengan hasil sebelumnya.

Output JSON dihasilkan dari state aktual: tersedia path `database`, `history`, `manifest`, jumlah baris, event count, equity/PnL, cash dan `replay_matches`. Hasil run verifikasi awal: 3 candle, 4 events, equity 1001, available cash 899, reserved cash 0, realized PnL 0 dan unrealized/total PnL 1. Ini aritmetika fixture sintetis, bukan return strategi atau bukti profit. `trading_enabled` tetap false.

## Kontrak data

- `validate_candles(candles, *, interval, now)` mengembalikan reason codes; valid berarti list kosong. Interval harus positif dan clock timezone-aware. Menolak sequence kosong, duplikat, gap, overlap, out-of-order, mixed-market, future dan candle nonfinal/OHLC tidak valid.
- `MarketSnapshot` immutable memuat final candles, bid/ask, available_at dan server_time. `validate_snapshot` menolak crossed/nonpositive quote, data belum tersedia, timestamp availability stale/future, clock drift dan candle terlalu lama. Candle tidak punya availability per-row; available_at di snapshot adalah boundary informasi yang tersedia. Ini belum cukup untuk backtest berita/latency.
- `save_history` menulis Parquet dengan kolom angka/timestamp berupa string agar Decimal lossless, serta sidecar `.parquet.manifest.json` berisi metadata, validated_as_of dan SHA-256. Menolak overwrite dan input invalid. `load_history` mensyaratkan sidecar yang sesuai, memeriksa checksum/schema/metadata dan memvalidasi sequence ulang. SHA-256 mendeteksi mismatch, bukan autentikasi terhadap pihak yang mampu menulis ulang kedua file. Artefak tanpa manifest valid tidak boleh dipakai.
- `load_history` menghitung checksum dan mendekode Parquet dari snapshot bytes yang sama; penggantian file sesudah checksum tidak boleh menyisipkan candle yang belum diverifikasi. Direktori induk bergaya `key=value` tidak menjadi kolom data tambahan. Integer manifest (`format_version`, `rows`, `interval_seconds`) harus benar-benar `int`, bukan boolean atau float yang kebetulan bernilai sama.
- Clock untuk validasi/snapshot harus berupa `datetime` aware. Input `None`, string, integer atau boolean ditolak melalui kontrak error publik: `ValueError` untuk validasi candle, `False` untuk `validate_snapshot`, dan `LedgerError` untuk snapshot akun.
- Belum ada provider adapter, pagination download, kalender venue, corporate actions atau dataset pasar nyata. Tidak ada jaminan freshness pasar hanya karena file lolos checksum.

## Ledger dan reservasi

`Ledger(path, settings, fee_currencies=())` menerima satu quote currency dan market spot whitelist. `transfer`, `reserve_cash`, `apply_fill`, `release_reservation`, `snapshot` dan `audit` memakai koneksi DB terpisah; write memakai BEGIN IMMEDIATE. Saldo dihitung oleh replay event yang sama pada setiap operasi, bukan cache saldo terpisah. Replay O(jumlah events), sehingga hanya untuk penelitian offline terbatas.

Input uang/quantity/fee memakai Decimal, maksimal 38 digits dan 18 decimal places pada event, dengan context akuntansi precision 80. Cost basis weighted-average, bukan tax lots. Fee quote mengurangi cash, fee base memengaruhi quantity, fee third-currency memerlukan saldo funded, currency whitelist dan quote valuation eksplisit. Snapshot membutuhkan mark positif untuk setiap aset nonquote yang masih dimiliki. External deposit/withdrawal dicatat sebagai cash flow, bukan profit baru.

Event ID yang sama dan isi numerik setara bersifat idempotent; isi berbeda ditolak. Event timestamp mundur ditolak, bukan direkonsiliasi diam-diam. Snapshot tidak boleh mendahului event terakhir. SQLite triggers mencegah UPDATE/DELETE events melalui pemakaian normal, tetapi bukan proteksi kriptografis terhadap pemilik file/database.

Reservasi mengunci quote cash bersama per reservation_id/order_id. Partial BUY mengonsumsi debit aktual, menyisakan dana tetap terkunci. Fill tidak boleh menghabiskan reservasi order lain. Pelepasan memerlukan salah satu PAPER_FILLED/PAPER_CANCELLED/PAPER_EXPIRED/PAPER_REJECTED. Nilai ini adalah pernyataan caller offline, bukan bukti lifecycle order dari exchange. Sell reservation, order state machine, UNKNOWN recovery dan reconciliation venue belum diimplementasikan.

## Verifikasi dan batas review

Suite data/ledger memeriksa sequence invalid, timezone, stale/drift, Parquet lossless/corrupt, fee base/quote/third, external flow, idempotency, oversell, rollback, reservasi parsial, dua koneksi berebut cash, audit append-only, identitas akun dan reopen/replay. Integration test menjalankan demo sebagai subprocess dan memeriksa output serta file yang dihasilkan.

Review fondasi sebelumnya tetap tidak lengkap karena pembatasan akses terdahulu. Review milestone ini tidak boleh disebut approval untuk fondasi lama, strategi, risk engine atau live readiness. Hasil perintah dan review lanjutan dicatat pada `superpowers/plans/offline-data-ledger-progress.md`.

## Berikutnya

Arah produk terbaru ada di `CLAUDE_TRADING_ARCHITECTURE.md`: aplikasi data pasar nyata dan Claude API sebagai otak analis teknikal/fundamental, disusul skill/tool web/PDF dan memori riset. Simulator tidak menjadi prioritas produk. Dokumen ini hanya menjelaskan bukti teknis offline yang telah dibuat. Feed nyata, gateway Claude dan executor belum tersedia; tidak ada live trading yang diaktifkan.
