# Feed crypto publik untuk dashboard lokal

Status: desain disetujui pengguna melalui pesan "iya"; milestone read-only diimplementasikan dan diuji. Satu temuan review shutdown diperbaiki serta diverifikasi author lewat RED->GREEN, bukan review independen kedua.
Tanggal pemeriksaan: 5 Desember 2026.

## Tujuan dan batas

Pengguna memilih crypto untuk tahap berikutnya. Milestone ini membuat data pasar nyata tampil pada dashboard trading-bot yang sudah ada, tanpa transaksi. Tidak membuat dashboard baru dan tidak mengubah hermes-market.

Default teknis yang diusulkan: BTC/IDR dari API publik Indodax, candle 1 jam. Ini pilihan sumber data untuk implementasi awal, bukan rekomendasi beli atau tempat menyimpan dana. Pengguna belum memilih akun broker atau menyetujui trading uang nyata.

Bukan cakupan: Claude/AI, sinyal BUY/SELL, Telegram, akun/saldo pribadi, order, backtest, scheduler sistem, hosting publik, atau live trading. trading_enabled wajib tetap false.

## Pendekatan

1. Sambungan publik langsung ke dashboard, dipilih sebagai usulan. Endpoint dan sumber jelas; data dapat dibaca lossless sebagai Decimal. Dapat memakai HTTP standard library tanpa membawa seluruh dependency riset ke aplikasi.
2. Membaca report.json/CSV hermes-market tidak dipilih untuk milestone ini. Laporannya harian, memakai angka float dan schema berbeda, tanpa kontrak quote/server_time yang diperlukan MarketSnapshot. Memaksa file itu menjadi snapshot 1 jam akan menyalahartikan data.

Menggunakan CCXT sebagai dependency runtime juga tidak diperlukan untuk satu provider/simbol yang dibatasi. Implementasi CCXT yang sudah terpasang diperiksa sebagai referensi endpoint/timeframe, bukan disalin menjadi fitur transaksi.

## Bukti sumber yang benar-benar diperiksa

Empat request GET publik berhasil pada 5 Desember 2026 sekitar 07:30 UTC:

- https://indodax.com/api/pairs: identitas btcidr cocok dengan BTC/IDR, traded_currency btc dan base_currency idr; tidak ditandai maintenance/suspended pada respons saat itu.
- https://indodax.com/api/server_time: server_time dalam milidetik.
- https://indodax.com/api/ticker/btcidr: buy/sell berupa string desimal; server_time ticker dalam detik.
- https://indodax.com/tradingview/history_v2 dengan symbol=btcidr dan tf=60: 201 bar dikembalikan; 200 sudah tertutup, tanpa duplikat/gap, timestamp sejajar jam UTC. Bar yang masih terbentuk tidak boleh masuk indikator.

Candle tertutup terbaru pada probe membuka pukul 06:00 UTC dan menutup pukul 07:00 UTC. Ini hasil koneksi sekali, bukan jaminan endpoint selalu tersedia. History TradingView tidak dijelaskan pada halaman Public REST API yang diperiksa; dukungan endpoint/timeframe juga diperiksa dari implementasi CCXT 4.5.94 yang terpasang. Perubahan schema provider harus menghasilkan status tidak tersedia, bukan fallback diam-diam.

Dokumentasi publik: https://github.com/btcid/indodax-official-api-docs/blob/master/Public-RestAPI.md
Bukti respons asli dan ringkasan lokal: C:/Users/Agungleo/AppData/Local/hermes/cache/scratch/indodax-feed-discovery-20261205T072957Z/

## Perubahan yang diusulkan

### Jalur dashboard terpisah dari paper

Tambahkan opsi eksplisit --public-feed indodax pada entry point web; default simbol/timeframe untuk jalur ini adalah BTC/IDR dan 1h. Jalur --config ... --snapshot ... yang ada tetap bekerja seperti sebelumnya. Tanpa opsi feed, aplikasi tidak otomatis menghubungi provider.

Konfigurasi/validasi feed read-only dipisah dari Settings paper. Jangan memperluas venue pada Settings paper untuk menyelundupkan data Indodax ke ledger. Mode feed tidak memakai ledger, reservasi, API private atau executor. Kombinasi opsi snapshot/config paper dengan feed publik yang ambigu ditolak.

### Adapter provider

Adapter hanya mengizinkan HTTPS GET ke host/path publik yang ditetapkan kode; tidak menerima URL bebas atau kredensial. Satu simbol dan timeframe dibatasi pada versi awal. Identitas pasangan diperiksa, tidak ditebak atau diganti ke USD/USDT.

- Baca JSON dengan angka desimal lossless, tanpa perantara float; harga/volume keluar sebagai string Decimal.
- Validasi timestamp sesuai satuan setiap endpoint, jam UTC, ukuran respons, jumlah bar, OHLC, bid <= ask dan identitas market.
- Candle dibatasi pada history yang sudah tertutup. Duplikat, urutan salah, gap, ketidaksesuaian interval, data basi dan clock drift ditolak; tidak menyisipkan candle buatan.
- available_at adalah waktu penerimaan nyata. Waktu provider dan timestamp candle tetap dipertahankan; tidak diperbarui sekadar agar data lama lolos freshness.
- Gunakan MarketId dengan venue indodax dan symbol BTC/IDR. Jangan melabeli harga nyata sebagai paper atau SIM/USDT.
- HTTP memiliki timeout, batas byte, validasi status/schema dan tanpa redirect bebas. Tidak retry tanpa batas atau beralih sumber bila ditolak/timeout.

### Refresh dan penyajian

Worker milik proses dashboard mengambil data berkala, usulan 30 detik. Request browser tidak langsung memanggil provider; cache in-memory bersama mencegah setiap tab/request menggandakan pengambilan data. Worker berhenti saat server ditutup. Tidak memasang tugas startup atau proses yang bertahan sesudah sesi server dihentikan.

Sebelum dipakai, snapshot harus lolos validasi dan perhitungan EMA20/EMA50/ATR14 yang sudah ada. Batas freshness 60 detik dan clock drift 5 detik dipertahankan; data tidak cukup menghasilkan WAIT. Permintaan provider yang gagal membatalkan status data tersedia. Cache yang lewat batas juga tidak boleh ditampilkan sebagai terkini.

UI menampilkan sumber Indodax, BTC/IDR, interval 1 jam, waktu candle tertutup serta waktu pengecekan. Harga utama tetap diberi arti close candle terakhir, bukan harga bid/ask yang bisa dieksekusi. Bila data gagal/basi, angka dan grafik dikosongkan dengan alasan ringkas; tidak ada harga dummy. Label snapshot lokal tetap khusus untuk mode file lokal.

API loopback dan asset allowlist/CSP/Host-Origin guard yang sudah ada dipertahankan. Tidak menambahkan endpoint tulis/order atau membuka server ke LAN/internet.

## Pengujian dan kriteria selesai

1. Tulis tes gagal untuk parsing provider dan kegagalan/freshness sebelum kode implementasi; fixtures hanya untuk unit test dan diberi label, bukan bukti harga pasar.
2. Tes money precision, perbedaan satuan timestamp, bar terbentuk, duplikat/gap, stale/clock drift, quote invalid, timeout/HTTP error/ukuran/schema, identitas pasangan, serta konfigurasi/opsi yang dilarang.
3. Tes worker/cache bersama dan shutdown, invalidasi setelah gagal, serta status HTTP/renderer untuk sumber publik dan mode snapshot lama. Tidak ada akses jaringan dalam suite unit biasa.
4. Jalankan seluruh suite Python dan Node, bukan hanya tes baru. Baseline sesi sebelumnya: 284 tes Python trading-bot dan 6 tes grafik; hermes-market tidak diubah.
5. Jalankan smoke melalui adapter dan server sungguhan terhadap provider publik. Cocokkan sumber, waktu dan angka pada state dengan respons nyata. Jika koneksi terhalang, laporkan blocker; jangan mengganti dengan data sintetis dan mengklaim berhasil.
6. Periksa dashboard browser aktual, termasuk kegagalan sumber dan pembersihan data, serta pastikan trading_enabled=false dan tidak ada request private/order/model.
7. Perbarui README/panduan dan catatan lanjutan; catat Graphify belum dibangun ulang untuk kode baru. Tidak ada commit/push, transaksi atau perubahan akun pada milestone ini.

## Keputusan pengguna dan keputusan teknis

Sudah dipilih pengguna: crypto dan melanjutkan tahap data nyata di dashboard tanpa transaksi.
Disetujui pengguna: BTC/IDR, Indodax, 1h, refresh 30 detik serta adapter publik terpisah. Persetujuan hanya mencakup data read-only, bukan akun/venue trading atau biaya API AI. Implementasi menambahkan batas total fetch20s melalui child sekali-pakai untuk menjamin shutdown, tanpa mengubah timestamp atau kewenangan data/order.
