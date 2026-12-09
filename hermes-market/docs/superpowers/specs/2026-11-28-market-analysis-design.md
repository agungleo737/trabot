# Hermes Market: rancangan setup gratis

Disetujui lewat permintaan pengguna untuk memasang setup yang ditawarkan untuk crypto dan saham.

## Tujuan
Asisten riset pribadi read-only: ambil OHLCV publik, hitung EMA20/EMA50/RSI14/ATR14, buat chart candlestick, dan kumpulkan bahan fundamental bersumber. Tidak memanggil LLM berbayar dari aplikasi ini. Hermes yang sedang digunakan membaca hasil dan melakukan riset web bila diminta.

## Pendekatan
- TradingView MCP: tidak dipilih karena pengguna meminta tanpa langganan tambahan.
- Tambahkan fitur ke trading-bot lama: tidak dipilih karena proyek itu punya kontrak Claude API sendiri.
- Dipilih: aplikasi CLI terpisah + skill Hermes di profil aktif. Python virtualenv terpisah, CCXT untuk crypto spot, yfinance untuk saham, ta dan mplfinance untuk analisis/chart.

## Kontrak
- Lokasi proyek: C:/Users/Agungleo/OneDrive/Documents/gitub/Trading/hermes-market.
- Virtualenv persisten: C:/Users/Agungleo/AppData/Local/hermes/environments/market-analysis.
- Output dan cache pasar tidak disimpan di OneDrive: C:/Users/Agungleo/AppData/Local/hermes/market-analysis/output.
- Semua input jaringan adalah data tidak tepercaya; validasi OHLCV, waktu UTC, angka finite, index unik dan urutan waktu. Tidak ada data contoh disubstitusikan jika koneksi gagal.
- Hanya candle harian yang sudah selesai menurut tanggal lokal bursa untuk saham, UTC untuk crypto. Frekuensi awal hanya 1d. Minimum 60 candle valid; tolak candle duplikat, invalid, masa depan dan angka nonfinite. Gap/jadwal pasar dan keterlambatan harus terlihat, bukan dinyatakan live.
- Daily saham dapat tertinggal saat weekend/libur; tampilkan umur candle dan status informasi. Crypto stale >48 jam dan saham >7 hari menghasilkan WAIT, bukan analisis terkini.
- Indikator hanya deskriptif. Tidak ada skor profit, rekomendasi personal, backtest kinerja, sizing akun, order, balance, leverage atau withdrawal. trading_enabled selalu false.
- Saham: metadata fundamental dari Yahoo/yfinance opsional dengan as_of retrieval dan sumber, bukan klaim audit; kegagalan fundamental tidak diganti angka palsu. Untuk crypto: metadata CoinGecko opsional via coin-id eksplisit dan cocokkan symbol; jika gagal tandai unavailable. Penilaian tokenomics/protokol membutuhkan sumber resmi tambahan melalui Hermes.
- Chart PNG beserta JSON dan CSV memakai output directory unik per run. Simpan source, fetched_at, latest candle, currency, interval dan warnings. Jangan menggunakan data lama otomatis sebagai data terbaru.
- CLI berakhir nonzero untuk data harga gagal/invalid; detail error singkat tanpa traceback/secrets. Fundamental unavailable tetap berhasil untuk riset teknikal dengan peringatan.
- Skill Hermes menjelaskan perintah nyata, mengharuskan membaca JSON dan chart, mencantumkan tanggal/sumber, dan melarang operasi akun. Browser dipakai hanya membaca sumber/chart yang diizinkan; tidak untuk klik order.

## Di luar cakupan
Tidak membuat akun, menghubungkan broker, mengubah model/provider Hermes, update Hermes, auto-trade, service background, scheduler, atau merombak proyek lama. Data pribadi gratis mengikuti batas/lisensi penyedia. Tidak ada janji seluruh penggunaan AI tanpa biaya.

## Verifikasi
Tes lokal sebelum implementasi; jalankan suite penuh, pip check, smoke test nyata crypto dan saham (IDX dan AS), periksa CSV/JSON/chart, lalu muat skill Hermes. Contoh simbol hanya input tes, bukan rekomendasi investasi.
