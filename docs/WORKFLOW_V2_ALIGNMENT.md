# Pemetaan workflow v2 ke proyek dan Graphify

## Sumber dan prioritas

Workflow terbaru yang diberikan pengguna: `../../WORKFLOW_AI_TRADING_BOT_v2.md`, telah dibaca penuh sebelum pembaruan checklist. Dokumen tersebut adalah desain/roadmap, bukan bukti fitur sudah berjalan. V2 menjadi sumber utama mode operasi, Telegram, approval dan urutan MVP. `CLAUDE_TRADING_ARCHITECTURE.md` melengkapi skill web/PDF dan memori riset; v1 dan rencana milestone lama tetap historis/detail tambahan bila tidak bertentangan.

Pada penyelarasan awal, workflow v2 tidak diubah. Sesuai permintaan lanjutan pengguna, status dokumen dan checklist tahap 1/2/5 kini disesuaikan dengan kemampuan offline yang sudah diverifikasi; kebutuhan akun/feed/Claude/Telegram/risk/executor tetap belum dicentang dan tidak ada perubahan izin eksekusi. Contoh broker, regulator, biaya atau ketersediaan API di dalamnya belum diverifikasi terhadap sumber resmi saat ini dan tidak dianggap pilihan akun yang disetujui. Tidak ada kredensial yang dibaca, akun dibuat atau API berbayar dipanggil.

## Alur yang dipelajari dari v2

1. Feed REST/WebSocket pasar nyata -> validasi -> feature/indikator terhitung Python.
2. Claude via Anthropic API, read-only dan JSON ketat -> proposal/sinyal BUY/SELL/WAIT dengan bukti serta TTL.
3. Telegram mengirim sinyal ke pemilik; Approve/Reject memvalidasi pengirim, mode, TTL, snapshot dan idempotensi.
4. Persetujuan tidak langsung membuat order: risk engine menilai ulang saldo/exposure/data/harga, lalu persistent intent dan executor venue jika mode/izin membolehkan.
5. Fill/order event -> ledger -> reconciliation -> monitoring/audit/laporan Telegram. Claude atau Telegram down tidak boleh mematikan protective exit.

Tiga kredensial terpisah: key Anthropic untuk gateway, key broker untuk executor, token Telegram untuk handler. Tidak ada training ulang atau fine-tuning. API key bukan bobot model.

## Mode target, semuanya belum diimplementasikan sebagai runtime mode

| Mode target | Efek yang direncanakan | Batas |
|---|---|---|
| ANALYZE_ONLY | Data/feature, analisis Claude dan sinyal Telegram | Tidak ada order; Approve tidak boleh mengubah ini |
| PAPER | Persetujuan sinyal diteruskan melalui risk ke akun sandbox/paper | Bukan izin uang nyata |
| LIVE_CONFIRM | Live terbatas dengan persetujuan manual setiap order | Opt-in akun/modal/policy; TTL dan risk tetap berlaku |
| LIVE_AUTO | Otomatis dalam policy | Ditunda, bukan MVP |

V2 menyebut default ANALYZE_ONLY atau PAPER pada bagian 4, tetapi default PAPER pada kriteria engineering/tahap fondasi. Ini belum ditetapkan menjadi satu default operasional. Konfigurasi yang ada tetap paper fixture dan tidak otomatis mewakili salah satu state machine mode v2.

## Pengamanan Telegram yang harus dipertahankan

- Whitelist identitas user DAN chat pemilik, bukan menerima teks bebas sebagai order.
- Validasi perintah/tombol, signal_id, snapshot, expiry dan status keputusan; tidak eval, tidak meneruskan pesan sebagai instruksi otoritatif ke Claude.
- Approve ganda dan race callback/perintah harus menghasilkan maksimal satu approval yang dapat dikonsumsi; operasi state harus atomik saat diimplementasikan.
- Ganti mode memerlukan konfigurasi serta konfirmasi dua langkah; bukan dari respons Claude. Pemilik menyalakan mode tidak berarti langsung membuat order.
- Pause/kill switch menghentikan entry sesuai policy, bukan panic liquidation atau pencabutan proteksi exit.
- Rate limit, redaksi secret dan audit append-only. Contoh environment v2 hanya memuat chat ID; autentikasi user ID masih perlu konfigurasi eksplisit ketika handler dibuat.

Ini persyaratan target, bukan klaim handler/guardrail tersebut telah tersedia.

## Ambiguitas yang dicatat, tidak diputuskan diam-diam

1. Sumber keputusan BUY/SELL: tujuan v2 bagian 1 menyebut Claude menghasilkan sinyal, tetapi bagian 5 menyebut kandidat strategi dan bagian 6 membatasi AI pada veto/WAIT tanpa membalik sisi. Sebelum coding signal combiner perlu dipilih apakah Claude mengusulkan action dalam ruang strategi atau hanya memveto kandidat deterministik. Graph menandainya AMBIGUOUS, bukan menganggap kewenangan bebas telah disetujui.
2. Default operasional: ANALYZE_ONLY atau PAPER belum diseragamkan dalam v2. Tidak mengubah Settings/CLI sekarang untuk menebak jawabannya.
3. Nama modul v2 adalah rancangan ringkas (`data.py`, `ledger.py`, dan seterusnya). Kode yang ada memakai package `data/` dan `portfolio/ledger.py`; jangan merename/refactor otomatis atau mengklaim `ai_gateway.py`/`telegram_bot.py` sudah ada.
4. Approval manual tidak menghilangkan perubahan harga/saldo sesudah persetujuan. TTL, snapshot, policy version dan risk harus diperiksa lagi sebelum submit; batas perubahan harga/ukuran serta pengulangan approval belum ditetapkan rinci.

## Pemetaan ke implementasi sekarang

Sudah ada: domain MarketId/Candle/Signal/RiskPolicy, strict YAML loader/validation CLI, validasi history/snapshot, Parquet+checksum manifest, ledger SQLite dengan reservasi cash, fill idempotent dan replay, serta feature Python EMA20/EMA50/ATR14 terversi. Feature READY bukan sinyal BUY/SELL atau otoritas order; detail kontrak ada di `technical-features.md`. Ini fondasi offline dengan market sintetis, bukan integrasi feed atau order venue.

Belum ada: feed nyata, indikator tambahan/regime/strategi, gateway Claude, Telegram/tombol/perintah/approval/mode lifecycle, risk engine akun, persistent order intent/executor/reconciliation venue, UI dan tool riset/memori aplikasi. Status review historis foundation/data-ledger tetap OPEN.

Tahap MVP yang dicatat graph mengikuti v2: keputusan/fondasi -> data/feature -> Claude analyst -> Telegram ANALYZE_ONLY -> risk + executor PAPER -> forward paper -> LIVE_CONFIRM opt-in. LIVE_AUTO ditunda. Tidak mengaktifkan live atau memasang dependency Telegram/broker pada tugas membaca workflow ini.

Perbaikan review feature telah diverifikasi: delapan regresi timestamp ekstrem dan tiga regresi DefaultContext, total suite 230 tes lulus. Rincian centang dan batas bukti ada di README serta technical-features.md; review historis tetap OPEN.

## Cakupan Graphify

Graph perlu memuat kode aktual dan MD aktif, dengan simpul v2/Telegram/mode/approval/risk/credentials/roadmap serta keterkaitan ke domain dan ledger yang memang tersedia. Atribut status membedakan implemented, planned, historical dan ambiguous. Graphify hanya peta pengetahuan proyek untuk developer, bukan ingatan riset pasar Claude atau bukti koneksi API berjalan.

Folder catatan rencana historis tetap dikecualikan dari corpus aktif; pembacaan workflow baru tidak membuka ulang review yang sebelumnya ditolak. Ekspor graph.json, GRAPH_REPORT.md dan graph.html harus diverifikasi dari artefak nyata, termasuk coverage dokumen, endpoint edge, label prioritas v2 dan freshness manifest. Catatan milestone feature: ekspor lama dibaca sebelum coding; modul/tes/dokumen EMA/ATR baru belum diindeks ulang. Jangan menganggap ekspor ini fresh hanya karena commit induk tidak berubah.
