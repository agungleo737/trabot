# Dashboard lokal

Jalankan dari folder `trading-bot` dengan environment proyek aktif:

```bash
python -m tradebot.web --config configs/paper.yaml
```

Buka `http://127.0.0.1:8765`. `--port 8767` memilih port lain. Hentikan server dengan Ctrl+C. Entry point `tradebot-web` tersedia setelah paket dipasang ulang secara editable.

## Yang tersedia
- Ringkasan status backend, sumber data, Claude dan eksekusi order.
- Grafik candle/EMA20/EMA50, ATR14 dan tabel enam candle terakhir dari snapshot lokal yang lolos validasi.
- Refresh manual, polling setiap 15 detik, dialog panduan, navigasi dan tampilan responsif.
- Default kosong: tidak ada harga dummy, sinyal contoh, saldo, atau analisis Claude buatan.
- API GET `/api/health` dan `/api/state`. Semua write methods ditolak; tidak ada endpoint order, upload atau credential.

## Feed publik BTC/IDR Indodax

```bash
python -m tradebot.web --public-feed indodax
```

Ini opt-in GET publik untuk BTC/IDR dan candle 1h saja, tanpa akun, API key atau order. Tidak dapat digabung dengan --config/--snapshot. Settings/ledger paper tidak diperluas untuk menerima venue nyata. HTTPS host/path dibatasi di kode, redirect ditolak dan respons dibatasi 2 MB; timeout/schema/identitas/gap/clock salah menghasilkan data tidak tersedia, tanpa pindah provider atau quote diam-diam.

Satu worker milik proses mengambil data tiap 30 detik; banyak tab hanya membaca cache bersama melalui API lokal. Worker berhenti saat server dihentikan. Tidak ada task startup, penyimpanan data pasar di Git/OneDrive atau biaya model. Cache dibuang setelah request sumber gagal dan tidak disajikan ketika lebih dari 60 detik atau candle terakhir basi. Clock drift maksimal 5 detik diperiksa saat data diterima; cache tetap memakai timestamp asli, bukan memperbarui server_time agar terlihat segar.

Fetch produksi dijalankan di child Python sekali-pakai dengan deadline total 20 detik; operasi yang macet (termasuk DNS/body) dihentikan dan child direap sebelum batas shutdown worker 35 detik. Environment child memakai allowlist variabel OS/TLS/proxy, bukan menyalin key broker/model. Pembacaan body memakai read1, bukan menunggu satu chunk penuh. Ctrl+C dapat menunggu fetch/deadline ini; tidak meninggalkan proses pengambilan data permanen. Dependency injection transport/clock adalah jalur pengujian tepercaya, bukan opsi URL/provider bebas pada CLI.

Adapter membaca token angka sebagai Decimal tanpa float, membedakan timestamp server milidetik dari ticker/candle detik, dan membuang candle yang masih terbentuk. Maksimal 200 candle tertutup dihitung; 120 dikirim ke browser. Label UI menyatakan sumber publik Indodax dan waktu candle tutup. Angka harga utama adalah close candle terakhir, bukan tick/kuotasi eksekusi. READY bukan sinyal BUY/SELL. History TradingView merupakan endpoint yang dipakai CCXT dan diuji langsung; perubahan schema/ketersediaannya tetap risiko operasional.

## Snapshot lokal opsional

```bash
python -m tradebot.web --config configs/paper.yaml --snapshot C:/data/snapshot.json
```

File harus berupa JSON `MarketSnapshot` sesuai `tradebot.data.validation.MarketSnapshot`: `snapshot_id`, `market`, `candles`, `bid`, `ask`, `available_at`, dan `server_time`. Candle memakai kontrak yang sudah ada. Uang/harga/volume berupa string desimal dan timestamp harus aware. Tidak ada file contoh harga yang otomatis dimuat aplikasi.

Operator yang menyediakan file bertanggung jawab atas asal dan keaslian data; label UI selalu `Snapshot lokal`, bukan koneksi pasar live. Whitelist/venue/timeframe pada Settings tetap berlaku; konfigurasi bundel hanya fixture paper SIM/USDT, bukan pilihan pasar riil.

File dibaca ulang setiap request: maksimal 2 MB/2.000 candle, key JSON duplikat ditolak. Snapshot diuji terhadap clock server saat ini: max age 60 detik, clock drift 5 detik, candle final, kontinuitas, dan interval config. Jangan mengubah waktu data lama agar terlihat segar. Writer sumber harus memperbarui file dengan snapshot yang benar. File hilang/invalid/basi mengosongkan data; tidak mempertahankan state terakhir.

Feature dihitung dari seluruh input yang dibatasi, maksimal 120 candle/point dikirim ke browser. History kurang dari 51 candle dan ATR nol menghasilkan WAIT, bukan izin trading. Angka API tetap string Decimal; tampilan panjang dipendekkan dengan elipsis dan nilai lengkap ada pada tooltip. Koordinat grafik memakai pembulatan visual, bukan kalkulasi uang.

## Batas versi ini
Claude, Telegram, risk engine akun, executor dan mode runtime v2 belum terhubung. Feed publik terbatas di atas tersedia, tetapi tidak ada akses akun/order. UI bukan implementasi state machine ANALYZE_ONLY/PAPER/LIVE_CONFIRM; trading_enabled selalu false. Hanya mode --public-feed yang melakukan request publik eksternal; mode config/snapshot tetap offline. Tidak ada biaya model atau pembacaan credential broker/model.

Server hanya bind ke `127.0.0.1`, memeriksa Host/Origin, menyajikan asset allowlist dan mengirim CSP/no-store. Ini alat lokal dengan stdlib HTTP server, bukan layanan production, LAN atau VPS. Jangan mem-port-forward atau menaruhnya di reverse proxy publik. Respons dan log publik tidak mencetak path snapshot atau detail input yang ditolak.

## Pengujian

```bash
python -m pytest -q
node --test tests/web/test_chart.cjs
```

`tests/web/browser_checks.js` dapat dijalankan di console browser setelah membuka dashboard. Fixtures unit test bukan harga bawaan atau bukti pasar. Bukti milestone lama ada di `superpowers/plans/local-dashboard-progress.md`; milestone feed baru dicatat di `superpowers/plans/public-crypto-feed-progress.md`.

Graphify memuat dashboard lama tetapi belum di-refresh untuk modul feed publik baru. Review foundation/data-ledger historis tetap OPEN.
