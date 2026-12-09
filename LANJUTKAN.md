# Catatan untuk melanjutkan proyek Trading

Diperbarui 5 Desember 2026. Pengguna memilih crypto dan menyetujui feed publik BTC/IDR Indodax 1 jam untuk dashboard read-only. Ini bukan persetujuan akun, biaya AI, atau trading uang nyata.

## Dua bagian yang berbeda

### hermes-market

Alat riset pribadi untuk crypto spot dan saham. Mengambil history harian dari data publik CCXT atau yfinance, menghitung EMA20/EMA50/RSI14/ATR14, lalu menghasilkan JSON, CSV, dan chart PNG. Metadata fundamental opsional berasal dari provider dan perlu dicocokkan dengan sumber primer.

Sudah ada jalur pengambilan data publik, tetapi pemeriksaan sesi ini hanya menjalankan tes offline: koneksi provider dan harga terbaru tidak diuji ulang. Tidak ada akun broker, order, auto-refresh, Telegram, atau pemanggilan Claude API dari script ini.

Batas penting: candle harian saja; bukan harga eksekusi atau intraday. Kalender libur/sesi saham belum diverifikasi; gap saham lebih dari empat hari hanya menambah warning dan tidak otomatis menghasilkan WAIT. Jika fokus berikutnya saham, validasi kalender/sesi dan freshness perlu diperkuat sebelum menganggap hasilnya pemantauan terkini. Status DESCRIPTIVE berarti data dapat dideskripsikan, bukan rekomendasi beli/jual. WAIT berarti jangan dianggap sinyal terkini.

Sumber: [README](hermes-market/README.md), [implementasi](hermes-market/market.py), [tes](hermes-market/tests/test_market.py).

### trading-bot

Fondasi aplikasi dengan target analis Claude API dan Telegram. Saat ini tersedia:

- Domain dan konfigurasi paper yang ketat; CLI validasi saja.
- Validasi snapshot/history, penyimpanan Parquet beserta checksum.
- Ledger SQLite: pencatatan saldo, reservasi cash, fill idempotent, dan replay offline.
- EMA20/EMA50/ATR14 memakai Decimal.
- Dashboard HTTP lokal read-only; default kosong, dapat membaca file snapshot yang lolos validasi.
- Feed publik BTC/IDR Indodax 1h melalui --public-feed indodax, terpisah dari Settings/ledger paper. Satu worker mengambil data setiap 30 detik; UI membaca cache tiap 15 detik. Harga/volume memakai Decimal, hanya candle tertutup, maksimal 200 untuk indikator dan 120 untuk tampilan. Harga utama adalah close candle, bukan kuotasi eksekusi. Gagal/basi mengosongkan data; timestamp sumber tidak diperbarui agar terlihat segar.

Belum tersedia: gateway Claude, strategi runtime, Telegram/approval, risk engine akun, order intent/executor, dan rekonsiliasi broker. RiskPolicy adalah kontrak konfigurasi, bukan penerapan batas risiko pada akun. READY pada indikator juga bukan izin order.

Sumber: [README](trading-bot/README.md), [konfigurasi](trading-bot/src/tradebot/config.py), [feature](trading-bot/src/tradebot/features.py), [ledger](trading-bot/src/tradebot/portfolio/ledger.py), [dashboard](trading-bot/docs/local-dashboard.md).

## Belum bisa langsung disambungkan

hermes-market dan trading-bot belum saling memanggil. Output report.json/CSV hermes-market bukan JSON MarketSnapshot untuk dashboard.

- hermes-market memakai candle 1d dan angka float untuk statistik riset.
- trading-bot mengizinkan timeframe 15m/1h dan konfigurasi venue paper; contoh SIM/USDT hanyalah fixture sintetis.
- Dashboard meminta identitas market, candle final, bid/ask, available_at dan server_time. Data riil tidak boleh diberi label paper/SIM atau timestamp baru sekadar agar lolos.
- Perhitungan indikator kedua bagian memakai pustaka/aturan warmup yang berbeda. Jangan menganggap hasilnya identik tanpa kontrak dan pengujian.

Integrasi membutuhkan adapter dan keputusan timeframe/pasar yang jelas, bukan menyalin file atau mengganti label sumber.

## Menjalankan feed publik

Dari trading-bot dengan environment proyek aktif: python -m tradebot.web --public-feed indodax. Buka http://127.0.0.1:8765; Ctrl+C menghentikan server dan worker. Tidak ada startup task atau akun yang dihubungkan. Opsi feed tidak dapat digabung dengan --config/--snapshot. Mode config lama tetap offline.

## Hasil verifikasi sesi ini

- Sebelum coding: 284 tes Python lulus. Sesudah adapter/worker/CLI: 369 tes Python lulus. Setelah perbaikan review/shutdown dan isolasi environment: 379 tes Python lulus; 0 gagal/error/skip.
- Grafik dashboard: 6 tes Node lulus; 0 gagal/skip.
- hermes-market: 42 tes Python lulus; 0 gagal/error/skip. Dijalankan ulang tanpa PYTHONPATH proyek lain.
- pip check bersih untuk kedua environment pada pemeriksaan yang terisolasi.
- CLI trading-bot menghasilkan configuration_valid=true dan trading_enabled=false.
- Adapter produksi dan server HTTP sungguhan berhasil mengambil 200 candle tertutup BTC/IDR Indodax, indikator READY dan trading_enabled=false. Browser desktop/mobile menampilkan 120 candle tanpa overflow/error terpantau/request browser eksternal. Kegagalan sumber dan recovery diuji lewat harness lokal; harga sukses hanya berasal dari API publik nyata, bukan fixture.
- Analisis pixel screenshot oleh Vision gagal HTTP 403; pemeriksaan browser menggunakan DOM/layout/contrast dan interaksi, bukan klaim penilaian visual pixel. Review independen menemukan satu masalah deadline/shutdown. Author memperbaiki lewat RED->GREEN dan full suite379; tidak ada klaim review independen kedua. Default fetch kini memakai child sekali-pakai dengan deadline20s, kill/reap, dan environment allowlist tanpa key broker/model; ini tetap GET publik tanpa transaksi.
- Perubahan source terbatas pada feed/dashboard. Hash core config/domain/data/ledger/features serta hermes-market tetap sama. Tidak ada konfigurasi akun, order, scheduler sistem atau API model berbayar.

Bukti JUnit di luar OneDrive:

- C:/Users/Agungleo/AppData/Local/hermes/cache/scratch/trading-review-pytest.xml
- C:/Users/Agungleo/AppData/Local/hermes/cache/scratch/market-review-pytest-clean.xml
- Suite feed final: C:/Users/Agungleo/AppData/Local/hermes/cache/scratch/crypto-feed-delivery-suite.xml
- API/HTTP/browser: C:/Users/Agungleo/AppData/Local/hermes/cache/scratch/crypto-feed-live/

Interpreter verifikasi trading-bot dibuat terpisah dari environment Hermes, memakai requirements-dev.lock:

C:/Users/Agungleo/AppData/Local/hermes/cache/scratch/trading-review-venv/Scripts/python.exe

Interpreter hermes-market:

C:/Users/Agungleo/AppData/Local/hermes/environments/market-analysis/Scripts/python.exe

Scratch dapat dibersihkan otomatis. Jangan menganggap environment dan bukti tersebut permanen. Jalankan pemeriksaan tiap proyek dengan environment subprocess tersendiri; PYTHONPATH dari trading-bot dapat membuat pip check pada environment market melihat metadata paket yang bukan terpasang di sana. Jangan memasang dependensi tambahan hanya untuk menutupi kontaminasi path ini.

## Catatan yang berbeda dari dokumen lama

- Pembaruan sinkronisasi Git: root repo dipindahkan ke Trading agar trading-bot, hermes-market dan workflow tersimpan bersama di trabot. Riwayat commit lama dipertahankan. HEAD ffffc3f025c99e08882d7ca819d1e79418153a64 adalah baseline historis sebelum sinkronisasi, bukan penanda HEAD terkini.
- Angka 230 tes adalah bukti historis milestone feature; 284 adalah baseline sebelum feed, 369 setelah feed/CLI awal. Hasil akhir setelah perbaikan review adalah379 tes Python.
- Graphify yang dibaca berisi 466 node/1.070 edge dan sudah memuat feature serta dashboard. Seluruh 43 entri checksum MD5 pada manifest lama cocok dengan file sumber saat diperiksa; ini bukan sertifikasi kelengkapan ekstraksi semantik. Tidak ada source hermes-market di graph tersebut. README dan beberapa catatan lama yang menyebut dashboard belum masuk graph tidak cocok dengan artefak graph sekarang. Graph adalah peta navigasi, bukan bukti koneksi API atau cakupan seluruh workspace; graph tidak dibangun ulang pada sesi ini.
- Gate review historis foundation/data-ledger tetap OPEN. Tes ulang ini tidak menutup review tersebut.
- Checksum graph di atas adalah pemeriksaan sebelum coding. Setelah perubahan feed/dokumen, graph belum dibangun ulang dan tidak boleh diklaim fresh; source/dokumen baru menjadi acuan.

## Urutan lanjutan dari workflow yang sudah ada

Acuan: [workflow v2](WORKFLOW_AI_TRADING_BOT_v2.md) dan [pemetaan/ambiguitas](trading-bot/docs/WORKFLOW_V2_ALIGNMENT.md).

1. Selesai: crypto, BTC/IDR Indodax 1h dipilih untuk sumber data, bukan akun/venue transaksi.
2. Feed -> validasi -> indikator -> dashboard sudah berjalan; lanjutkan pengamatan stabilitas, pergantian candle dan gangguan. Sumber/simbol lain belum diasumsikan tersedia.
3. Tambahkan Claude analyst setelah model ID dan batas biaya disetujui; JSON ketat, snapshot/TTL, timeout dan fallback WAIT. Provider Anthropic/Claude sudah dipilih, tidak perlu memilih ulang atau training model.
4. Tambahkan Telegram untuk identitas pemilik yang di-whitelist dan notifikasi/approval mode analisis; approval belum boleh mengirim order.
5. Lanjutkan risk engine deterministik dan executor PAPER: sizing, reservasi, persistent intent, partial fill, idempotensi, UNKNOWN/recovery, kill switch.
6. Forward paper dan uji gangguan sebelum mempertimbangkan LIVE_CONFIRM dengan persetujuan terpisah. LIVE_AUTO bukan MVP.

Sebelum tahap sinyal/Claude, putuskan dua ambiguitas v2: apakah Claude hanya memveto kandidat strategi atau boleh mengusulkan arah; dan default runtime ANALYZE_ONLY atau PAPER. Jangan menebaknya dari fixture config.

## Yang perlu diputuskan pemilik

Keputusan terbaru pengguna: crypto, BTC/IDR Indodax, candle 1 jam, read-only, sudah disetujui melalui pesan "iya". [Rancangan feed publik](trading-bot/docs/superpowers/specs/2026-12-05-public-crypto-feed-design.md) dan [ledger implementasi](trading-bot/docs/superpowers/plans/public-crypto-feed-progress.md) mencatat cakupan serta bukti. Tahap berikutnya bukan otomatis trading atau menaikkan modal.

Sebelum Claude: model ID dan batas biaya API. Sebelum Telegram: identitas user/chat pemilik. Sebelum paper/live: akun/venue yang sesuai, modal uji dan policy risiko. Kredensial tidak dikirim melalui chat, tidak dimasukkan ke Git/MD/frontend/log, dan tidak diperlukan untuk melanjutkan pemeriksaan offline.
