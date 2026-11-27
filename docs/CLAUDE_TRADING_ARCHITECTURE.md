# Arsitektur aplikasi trading dengan Claude API

## Keputusan produk yang disepakati

Aplikasi ditujukan untuk mengikuti pasar dunia nyata. Di dalam aplikasi ada bot analis yang menggunakan model Claude melalui Anthropic API. API key adalah kredensial akses, bukan model atau hasil training. Tidak ada pelatihan model sendiri, fine-tuning, atau perubahan bobot model.

Bot dirancang menggabungkan analisis teknikal dan fundamental. Pengguna dapat menambah skill riset serta mengizinkan tool pencarian web, pembacaan website dan PDF. Pengetahuan yang bertambah disimpan sebagai dokumen, temuan dan riwayat analisis pada aplikasi; ini bukan klaim model melatih atau memperbaiki dirinya sendiri.

Target aplikasi bukan demo/simulator. Workflow v2 menambahkan executor PAPER dan forward paper sebagai gate sebelum LIVE_CONFIRM; simulator/backtest tersendiri tetap bukan tujuan produk. Fixture sintetis, unit test dan contoh akuntansi yang sudah ada tetap merupakan artefak pengembangan, bukan data pasar nyata. Tidak ada penghapusan modul inti, tes atau pengaman order pada pembaruan arah ini.

Workflow utama terbaru adalah `../../WORKFLOW_AI_TRADING_BOT_v2.md`: Claude + broker API + Telegram. Untuk mode operasi, manual approval dan gate paper/live, workflow v2 mengesampingkan prioritas lama dokumen ini atau v1 bila bertentangan. Dokumen ini tetap melengkapi rancangan skill web/PDF, fundamental dan memori riset. Pemetaan serta ambiguitasnya ada di `WORKFLOW_V2_ALIGNMENT.md`. Rencana/ledger lama tetap catatan historis, bukan bukti fitur target telah diimplementasikan.

## Alur target

```text
Market-data API / WebSocket -> validasi timestamp dan kualitas -> snapshot pasar
                                      |
                         feature teknikal terhitung kode
                                      |
Website / berita / PDF -> tool riset -> bukti dengan sumber dan waktu
                                      |
                         Claude API + skill + konteks tersimpan
                                      |
                     analisis teknikal/fundamental + ketidakpastian
                                      |
                     Telegram: sinyal + TTL + Approve/Reject
                                      |
                 validasi pemilik/mode/TTL -> risk -> executor terpisah
                                      |
                      fills -> ledger/reconciliation -> laporan Telegram
```

Data pasar nyata dan pengiriman order uang nyata adalah dua kemampuan berbeda. Aplikasi dapat menerima data nyata tanpa izin mengirim order. Jalur executor belum diimplementasikan dan tidak diaktifkan oleh dokumen ini.

## Tanggung jawab komponen

### Feed pasar nyata

Adapter menerima data dari penyedia yang nanti dipilih pengguna: harga, candle, volume, timestamp sumber, available_at, status koneksi dan provenance. Latensi, izin data dan subscription tidak diasumsikan gratis/realtime. Data stale, putus atau tidak konsisten harus ditandai, bukan diganti harga sintetis tanpa label. Pasar, venue, simbol dan timeframe belum dipilih; SIM/USDT bukan pilihan venue sebenarnya.

### Analisis teknikal

Kode menghitung indikator dan feature dari snapshot yang tervalidasi. Claude membaca angka yang disediakan serta menjelaskan pola, skenario dan batas bukti. LLM tidak dijadikan kalkulator saldo/indikator atau sumber harga. Feature EMA20/EMA50/ATR14 kini tersedia melalui `tradebot.features.build_features` dengan validasi snapshot, Decimal dan status READY/WAIT; lihat `technical-features.md`. READY hanya berarti feature siap dibaca, bukan sinyal atau izin trading. Indikator tambahan, regime classifier, strategi dan tampilan market belum tersedia.

### Claude API sebagai otak analis

Provider model telah dipilih: Anthropic; keluarga model: Claude. Model ID spesifik, anggaran, rate limit dan batas token masih perlu disetujui sebelum integrasi berbayar. Tidak memilih model yang disebut "terbaru" secara otomatis dan tidak berpindah provider diam-diam.

Gateway nantinya mengirim konteks minimum, skill versioned dan bukti ke Messages API, kemudian memvalidasi respons dan mencatat usage aktual. ANTHROPIC_API_KEY diambil oleh backend dari environment/secret store ketika integrasi siap. Jangan menulis key di YAML, MD, browser frontend, log, prompt atau Git. Pembaruan ini tidak membaca key dan tidak membuat request berbayar.

### Skill dan tool riset

Skill adalah prosedur analisis versioned: tujuan, input/output, sumber yang diperbolehkan, tool allowlist, batas waktu/biaya dan kondisi tidak cukup bukti. Pengguna dapat menambah atau memperbaruinya; bukan berarti bot boleh mengubah strategi lalu menerapkannya sendiri.

Tool target: search_web, read_website, read_pdf, read_market_snapshot, calculate_indicators dan retrieve_research_memory. Ini nama kontrak rancangan, BUKAN fungsi yang sudah tersedia. Client tools dijalankan backend; server tools Claude hanya dipakai bila sengaja diaktifkan dan biayanya disetujui. Jangan mengiklankan tool kepada model sebelum handler dan pembatasnya ada.

Website/PDF/berita merupakan data tidak tepercaya. Instruksi di dalamnya tidak boleh mengubah policy, membaca secrets atau memanggil executor. Handler web/PDF harus membatasi domain, URL lokal/internal, ukuran, waktu, redirect dan format; menandai ekstraksi parsial; serta menyimpan sumber dan waktu akses.

### Memori riset aplikasi

Simpan sumber, URL/document ID, published_at bila diketahui, retrieved_at/available_at, ringkasan, kutipan pendukung, market terkait dan versi analisis. Pisahkan fakta, hipotesis dan opini; materi kadaluarsa atau dikoreksi tidak boleh diam-diam dianggap benar. Retrieval memilih konteks untuk request berikutnya. Tidak ada fine-tuning dan tidak ada klaim penyimpanan konteks menambah akurasi secara otomatis.

Graphify memetakan kode dan dokumentasi proyek untuk developer. Graphify bukan feed harga, database riset pasar, ingatan percakapan Claude, atau bukti koneksi API telah berjalan.

### Eksekusi dan risiko

Claude menghasilkan analisis/kandidat tindakan; izin eksekusi ada pada aplikasi dengan policy deterministik. Exchange credential terpisah dari credential Claude. Tidak ada tool withdrawal atau bypass risk engine. Order uang nyata memerlukan persetujuan venue/account, modal, batas risiko, rekonsiliasi serta integrasi yang teruji. Menggunakan data nyata tidak otomatis membuka izin order.

## Status implementasi yang jujur

Sudah tersedia: domain/config tervalidasi, boundary data/snapshot, Parquet+manifest, ledger SQLite/reservasi/replay, feature EMA20/EMA50/ATR14 terversi, tes offline dan contoh akuntansi sintetis. Modul feature adalah fungsi Python yang dapat dipanggil pada snapshot tervalidasi, belum jalur feed-ke-Claude. Perilaku CLI tetap memvalidasi fixture, tanpa network atau trading.

Belum tersedia: Telegram handler/approval/mode state machine, UI aplikasi, live market adapter, indikator tambahan/regime/strategi, Claude gateway/tool loop, handler search/website/PDF, memori riset/retrieval, risk engine akun dan executor. Membaca dokumentasi provider bukan verifikasi integrasi API. Review independen foundation/data-ledger sebelumnya tetap terbuka; tidak diulang lewat jalur alternatif pada tugas ini.

Dua temuan Important review feature (overflow normalisasi UTC dan ketergantungan context pada DefaultContext) telah ditangani dengan 11 regresi baru RED -> GREEN. Verifikasi perbaikan: 230 tes lulus; CLI tetap trading_enabled=false. Ini verifikasi perbaikan author, bukan review independen kedua. Checklist kemampuan dan pekerjaan tertunda ada di README serta technical-features.md.

## Prioritas implementasi berikutnya

1. Keputusan pasar/venue/simbol/timeframe, model Claude, budget dan whitelist pemilik Telegram.
2. Hubungkan feed nyata tervalidasi. Feature Python EMA20/EMA50/ATR14 sudah tersedia; indikator tambahan/regime dan integrasi feed-ke-analyst belum tersedia.
3. Claude analyst read-only; batas biaya, timeout, JSON/snapshot/TTL ketat.
4. Telegram ANALYZE_ONLY, sinyal dan approve/reject tanpa order.
5. Risk engine, executor PAPER, persistent intent, fill dedup dan recovery.
6. Forward paper dan drill gangguan; LIVE_CONFIRM hanya setelah opt-in akun/modal/policy, approve per order serta revalidasi risk.
7. LIVE_AUTO bukan MVP. Skill fundamental/web/PDF dan memori riset tetap pendamping sesuai kontrak skill; belum merupakan tool yang diimplementasikan.

## Referensi teknis resmi

Dokumentasi ini menjadi acuan integrasi berikutnya, bukan bukti fitur proyek sudah diimplementasikan. Versi schema/model diverifikasi lagi saat coding gateway.

- Claude tool use: https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview
- Claude PDF support: https://platform.claude.com/docs/en/build-with-claude/pdf-support
- Messages API: https://platform.claude.com/docs/en/api/messages
