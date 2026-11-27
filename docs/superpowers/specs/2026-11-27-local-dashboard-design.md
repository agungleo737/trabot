# Dashboard lokal

Disetujui lewat percakapan: aplikasi lokal di browser, status koneksi, candle/EMA/ATR, tempat hasil Claude, tanpa order dan tanpa harga dummy.

## Bentuk
Pakai backend Python yang sudah ada dan HTML/CSS/JavaScript tanpa dependency baru. Alternatif frontend framework terpisah menambah setup untuk shell kecil ini; tidak dipilih. Ini pilihan implementasi, bukan perubahan strategi atau izin trading.

Server hanya mendengarkan 127.0.0.1. Halaman menampilkan ringkasan, grafik candle/EMA, ATR, candle terakhir, analisis Claude dan status koneksi. Navigasi, panduan dan muat ulang berfungsi. Tampilan responsif, bahasa Indonesia sederhana, tanpa emoji atau komentar panjang.

## Kontrak
- Default: data dan Claude belum terhubung, angka kosong, trading_enabled=false. Tidak ada harga contoh pada aplikasi.
- GET /api/state mengembalikan status dan data tervalidasi; GET /api/health memeriksa backend. Tidak ada endpoint order, mutasi, upload, credential atau koneksi API berbayar.
- Pilihan opsional --snapshot menerima berkas JSON MarketSnapshot yang disediakan operator, maksimal 2 MB dan 2.000 candle. Ini sumber lokal, bukan bukti feed live atau keaslian data.
- Snapshot direvalidasi setiap request dengan Settings whitelist/timeframe serta build_features yang sudah ada; usia maksimum 60 detik, clock drift 5 detik. Tidak mengubah timestamp, bid/ask atau membuat data pengganti. File invalid/hilang/terlalu besar/duplicate JSON key atau kedaluwarsa tidak menampilkan data lama dan tidak membocorkan input/path.
- API mempertahankan angka Decimal sebagai string. Grafik hanya menghitung koordinat visual; nilai label/tabel dari string backend. Maksimal 120 candle/feature point dikirim, warmup dihitung dari seluruh input yang dibatasi.
- Output harus membedakan snapshot lokal, koneksi live yang belum tersedia, feature READY/WAIT, dan analisis Claude yang belum tersedia. Mode runtime v2 dan keputusan otoritas AI tetap terbuka.
- Akses hanya loopback, validasi Host/Origin, static asset allowlist, CSP, no-store dan penolakan semua write methods. Bukan server produksi/VPS atau layanan LAN.
- Browser mengosongkan data saat request gagal; polling 15 detik, timeout 8 detik, refresh manual. Tidak ada secret di browser/storage/log.

## Di luar tahap ini
Feed/broker nyata, pemilihan pasar/model, Claude request, Telegram, risk/executor, state machine mode dan penyimpanan riset. Review historis foundation/data-ledger tetap OPEN.

## Bukti selesai
Tes backend/HTTP fail-closed, full suite tetap hijau, app benar-benar dijalankan dan diperiksa di browser desktop/mobile, empty/error/snapshot states diperiksa, paket menyertakan static assets, serta review source baru. Tidak commit ke Git induk home.
