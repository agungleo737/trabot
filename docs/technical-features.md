# Feature teknikal Python: EMA20, EMA50 dan ATR14

## Yang sudah bekerja

`tradebot.features.build_features` menghitung indikator dari `MarketSnapshot` tervalidasi. Modul ini tidak mengambil data pasar, memilih venue/model, memanggil Claude, membentuk BUY/SELL, memberi ukuran posisi atau mengirim order. Ia bisa dipakai pada snapshot nyata yang nanti disediakan adapter; tes saat ini memakai fixture sintetis dengan label jelas.

Kontrak:

```python
from datetime import UTC, datetime, timedelta
from tradebot.features import build_features

# snapshot disediakan caller: MarketSnapshot berisi candle final dan quote.
features = build_features(
    snapshot,
    interval=timedelta(hours=1),  # harus sama dengan timeframe yang diharapkan caller
    now=datetime.now(UTC),
    max_age_seconds=60,
    max_clock_drift_seconds=5,
)
```

Interval dan batas freshness di atas contoh pemanggilan, bukan pilihan timeframe/latency pasar yang telah disetujui. Tidak ada CLI trading baru; `python -m tradebot --config configs/paper.yaml` tetap validasi konfigurasi saja.

## Definisi dan output

Versi perhitungan: `ema20-ema50-atr14-v1`. Semua perhitungan memakai context Decimal baru yang seluruh parameternya eksplisit: precision 80, ROUND_HALF_EVEN, Emin=-999999, Emax=999999, capitals=1, clamp=0, flags awal kosong dan hanya trap InvalidOperation/DivisionByZero/Overflow aktif. Tidak bergantung pada context pemanggil maupun mutable `decimal.DefaultContext`; keduanya tidak diubah. Pembagian berulang tetap dibulatkan pada precision tersebut, bukan aritmetika rasional tak terbatas. Snapshot yang pernah dihitung memakai versi sebelum perbaikan dengan DefaultContext nonstandar perlu dihitung ulang; tidak ada migrasi artefak otomatis.

- EMA20/EMA50: seed rata-rata aritmetika N close pertama; berikutnya `previous + 2 * (close - previous) / (N + 1)`.
- ATR14: candle pertama tidak punya true range karena tidak ada previous close. True range berikutnya adalah maksimum `high-low`, `abs(high-previous_close)`, `abs(low-previous_close)`. Seed dari 14 true range pertama; selanjutnya Wilder `(previous * 13 + TR) / 14`.
- `FeaturePoint` menyimpan timestamp pembukaan, close_time dan ketiga indikator. Nilai sebelum seed adalah `None`, tidak diisi nol atau angka masa depan.
- `FeatureSet` immutable memuat `version`, `status`, `reason_codes`, `snapshot_id`, `market`, `available_at` dan tuple `points` kronologis.
- `READY` membutuhkan minimal 51 candle valid dan ATR terakhir positif, sehingga EMA50 sekarang dan sebelumnya tersedia. Ini kesiapan feature saja, bukan persetujuan strategi, risk atau order.

## Fail closed

| Reason code | Hasil |
|---|---|
| `insufficient_history` | WAIT; nilai parsial yang sah tetap tersedia, belum cukup 51 candle |
| `zero_atr` | WAIT; ATR nol dipertahankan sebagai fakta, tidak dikarang volatilitas |
| `invalid_parameters` | WAIT, tanpa points; clock/timeframe/batas tipe tidak valid |
| `invalid_snapshot` | WAIT, tanpa points; snapshot rusak, quote crossed, history gap/duplikat/tidak final/future/mixed-market, stale atau clock drift |
| `invalid_history` | WAIT, tanpa points; interval history berbeda dari interval yang diminta caller |
| `numeric_error` | WAIT, tanpa points; hasil aritmetika tidak dapat direpresentasikan secara valid |

Boundary memvalidasi ulang model, termasuk objek yang sebelumnya dibuat memakai trusted bypass. Overflow/underflow normalisasi UTC pada available_at, server_time atau timestamp/close_time candle menghasilkan WAIT/invalid_snapshot tanpa points; clock now yang invalid tetap WAIT/invalid_parameters. Tidak mengurutkan ulang data, mengisi gap, mengganti feed stale dengan harga sintetis atau memantulkan input mentah ke reason/error output.

## Checklist perbaikan review

- [x] Reproduksi dua temuan Important: 11 kasus baru gagal pada kode sebelum perbaikan.
- [x] Tangkap overflow normalisasi UTC pada boundary snapshot; delapan kasus min/max pada metadata dan candle lulus.
- [x] Isolasi context dari DefaultContext.traps/Emin/Emax; tiga kasus perubahan global lulus, termasuk harga sangat kecil.
- [x] Suite keseluruhan perbaikan: 230 tes lulus; pip check dan compileall berhasil; CLI trading_enabled=false.

Review independen awal benar-benar selesai dan menemukan dua masalah tersebut. Perbaikan diverifikasi oleh author dengan regresi RED -> GREEN; tidak ada review independen kedua dan ini tidak menutup review historis foundation/data-ledger.

## Verifikasi dan batas bukti

Dari virtualenv README, di folder trading-bot:

```bash
python -m pytest -q tests/test_features.py tests/integration/test_features_history.py
python -m pytest -q
```

Tes memeriksa seed dan nilai literal, true range gap dan Wilder, warmup, nol ATR, input invalid, lineage/immutability, Decimal context dan prefix invariance. Tes integrasi menulis 51 candle sintetis ke Parquet+manifest nyata, memuat ulang dan menghitung indikator. Artefak tes berada di direktori pytest/scratch, bukan data pasar atau return strategi.

Prefix invariance hanya membuktikan perhitungan tidak memakai candle setelah titik tersebut. Snapshot memiliki satu available_at, bukan waktu publikasi setiap candle; implementasi ini tidak membuktikan dataset historis bebas information leakage. Kualitas feed/provider, rezim pasar, return/backtest, risk engine dan protective execution belum diverifikasi atau diimplementasikan di sini.

Ekspor Graphify lama sudah dibaca sebelum coding dan tidak dibangun ulang pada milestone ini. Modul/tes/dokumen feature baru belum tercakup di ekspor; refresh masih tertunda. Review lama foundation/data-ledger tetap OPEN terpisah dari review feature ini.
