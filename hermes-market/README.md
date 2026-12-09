# Hermes Market: crypto dan saham, read-only

Setup lokal untuk riset pribadi, tanpa langganan data tambahan atau API key broker. Ini bukan bot transaksi, akun demo, backtest, atau nasihat investasi. `market.py` tidak memanggil API model AI; biaya model/vision/web yang sudah dipakai Hermes tetap mengikuti provider masing-masing.

## Yang terpasang

- Python 3.13 terisolasi: `C:/Users/Agungleo/AppData/Local/hermes/environments/market-analysis/Scripts/python.exe`.
- Crypto spot: data publik CCXT. Default Indodax; tidak ada akun yang dibuat/dihubungkan. Pilihan ini sumber data, bukan rekomendasi exchange untuk menyimpan dana.
- Saham Indonesia/AS dan ticker Yahoo lainnya: yfinance, untuk penggunaan pribadi sesuai ketentuan Yahoo. Ketersediaan tiap ticker perlu diuji.
- EMA20, EMA50, RSI14, ATR14, low/high 20 bar, chart candlestick+volume+RSI, JSON dan CSV.
- Ringkasan fundamental saham dari provider (bukan audit laporan emiten). Metadata crypto CoinGecko opsional dengan coin-id eksplisit. Berita/laporan primer diteliti lewat tools web Hermes yang sudah ada, bila diminta.
- Skill Hermes pribadi `market-analysis` menjelaskan cara menjalankan dan membaca hasil. Bila skill belum muncul pada sesi lama, mulai sesi Hermes baru.

## Pakai lewat chat Hermes

Contoh:

> Pakai skill market-analysis. Analisis BTC/IDR dari Indodax dan BBCA.JK harian. Jelaskan teknikal, fundamental yang tersedia, tanggal data, dan risikonya. Jangan transaksi.

Untuk saham AS, ganti dengan misalnya AAPL. Contoh simbol adalah input pengujian, bukan rekomendasi beli.

## Pakai langsung di Git Bash

Dari folder proyek ini:

```bash
'C:/Users/Agungleo/AppData/Local/hermes/environments/market-analysis/Scripts/python.exe' market.py crypto BTC/IDR --exchange indodax --coin-id bitcoin
'C:/Users/Agungleo/AppData/Local/hermes/environments/market-analysis/Scripts/python.exe' market.py stock BBCA.JK
'C:/Users/Agungleo/AppData/Local/hermes/environments/market-analysis/Scripts/python.exe' market.py stock AAPL
```

Dari direktori lain, gunakan path penuh `C:/Users/Agungleo/OneDrive/Documents/gitub/Trading/hermes-market/market.py`.

Parameter: `--limit` 60..360, default 180. Hanya interval harian. `--exchange` menerima indodax/kraken/coinbase; simbol/quote harus tersedia di venue yang dipilih. Jangan mengganti BTC/USD menjadi BTC/IDR diam-diam. Coin-id CoinGecko tidak ditebak otomatis agar simbol token yang sama tidak keliru diidentifikasi.

CLI mencetak path tepat `report.json`, `candles.csv`, `chart.png`. Buka report tersebut, bukan sembarang file run terdahulu. Setiap run punya folder unik. Default output/cache di luar OneDrive:

`C:/Users/Agungleo/AppData/Local/hermes/market-analysis/`

## Batas data dan arti status

- Semua hasil memakai candle historis harian, bukan harga tick atau kuotasi eksekusi. Saham mengecualikan hari bursa lokal yang masih sama secara konservatif, sekalipun sesinya sudah selesai. Crypto mengecualikan candle harian UTC yang sedang terbentuk.
- `DESCRIPTIVE`: data lolos pemeriksaan dasar untuk statistik deskriptif, BUKAN izin/sinyal order.
- `WAIT`: data terlalu lama atau ada gap crypto. Jangan menggunakannya sebagai sinyal terkini. Kalender libur bursa saham belum diverifikasi; gap panjang perlu diperiksa.
- `ERROR`/exit 1: harga invalid/tidak tersedia atau penulisan artefak gagal. Tidak ada analisis sukses yang diklaim dan tidak ada data sintetis pengganti.
- Fundamental memiliki status dan sumber sendiri. `retrieved_at_utc` bukan tanggal laporan keuangan. Jangan campur currency harga dengan financialCurrency laporan. Untuk keputusan fundamental, cek laporan primer emiten/protokol dan tanggalnya.
- Tidak ada auto-refresh, service, Telegram, order, balance, leverage, penarikan, atau sambungan akun broker. Proyek Claude/trading-bot lama tidak diubah.

## Hasil uji koneksi

Pada 28 November 2026, CLI nyata berhasil mengambil data harian dan fundamental ringkas untuk BTC/IDR (Indodax + CoinGecko), BBCA.JK, dan AAPL. Sesi harian terakhir yang dilaporkan masing-masing 27 November 2026. Ini bukan jaminan semua ticker/venue selalu tersedia.

Kraken dan Coinbase mengalami timeout pada jaringan saat pengujian; tidak ada pembobolan akses atau fallback tersembunyi. Gunakan sumber lain hanya dengan menyebut sumber/quote secara eksplisit.

Pembuatan file chart PNG berhasil. Namun uji `vision_analyze` pada chart saham mendapat HTTP 403 `client_not_allowed` dari provider AI yang sedang dipakai. Artinya pembacaan gambar otomatis BELUM terverifikasi bekerja. Hermes masih bisa menganalisis angka JSON/CSV; jangan mengklaim sudah melihat gambar bila Vision gagal. Konfigurasi/model/provider tidak diubah dan tidak ada layanan berbayar baru yang diaktifkan.

## Verifikasi dan perawatan

Hasil akhir: 42 tes lulus, pip check bersih, compileall berhasil. Review source independen menemukan tiga masalah; metadata crypto kosong, identitas ticker saham, dan duplikasi bar per sesi saham sudah direproduksi lalu diperbaiki dengan sembilan kasus regresi RED -> GREEN. Reviewer tidak menjalankan tes; verifikasi runtime dilakukan oleh pelaksana, tanpa klaim review independen kedua. Perintah nyata untuk ketiga contoh dijalankan ulang sesudah perbaikan dan semua artefak JSON/CSV/PNG dibuka ulang serta dicocokkan. Bukti lokal: `C:/Users/Agungleo/AppData/Local/hermes/market-analysis/final-verification.txt`.

```bash
'C:/Users/Agungleo/AppData/Local/hermes/environments/market-analysis/Scripts/python.exe' -m pytest -q
'C:/Users/Agungleo/AppData/Local/hermes/environments/market-analysis/Scripts/python.exe' -m pip check
```

Pasang ulang hanya environment terpisah dengan Python 3.13 dan `requirements.lock`. Jangan memasang dependencies ke Python Hermes global. `six` dipin eksplisit karena diimpor mplfinance tetapi tidak dideklarasikan di metadata dependensinya.

Versi langsung terpilih pada instalasi: ccxt 4.5.94, yfinance 1.7.0, ta 0.11.0, mplfinance 0.12.10b0. `requirements.lock` memuat dependensi transitif. yfinance dipilih resolver agar kompatibel dengan dependency CCXT; jangan mengubah ke versi lain tanpa menguji lagi.

Dokumentasi sumber: repositori resmi ccxt/ccxt, ranaroussi/yfinance, bukosabino/ta, matplotlib/mplfinance, btcid/indodax-official-api-docs; API CoinGecko. Tidak ada repo strategi atau sinyal profit pihak ketiga yang diinstal.
