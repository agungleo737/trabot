# Ringkasan teknikal Python di dashboard

Pengguna meminta "skrng kurang apa lanjut aja" setelah milestone feed crypto. Pendekatan teknis didelegasikan; pilihan slice ini dibuat pelaksana, bukan klaim pengguna memilih model/anggaran AI.

## Tujuan

Ubah indikator yang sudah tersedia menjadi penjelasan teknikal pendek yang dapat dibaca pengguna sekarang. Sumbernya kode Python dan data terverifikasi, bukan keluaran Claude. Provider AI target tetap Anthropic/Claude, tetapi model ID, budget dan dua ambiguitas workflow belum ditentukan; tidak memanggil API berbayar, membaca key model/broker, atau mengaktifkan order.

Pendekatan yang dipilih: ringkasan deterministik dulu, dengan kontrak bukti yang dapat dipakai integrasi analis nanti. Alternatif mengaktifkan Claude sekarang tidak dipilih karena membutuhkan persetujuan biaya/model dan kredensial. Tidak membuat respons Claude palsu atau gateway stub yang diiklankan sebagai sudah terhubung.

## Perilaku

- Input hanya MarketSnapshot dan FeatureSet EMA20/EMA50/ATR14 yang ada, interval 15m/1h, clock aware dan batas freshness maksimum60s. Tidak mengambil data atau menghitung indikator dari teks AI.
- Revalidasi metadata/binding: snapshot_id, market, available_at, feature version, panjang/urutan titik dan waktu candle terakhir harus cocok. Seluruh candle final dan interval benar. Ringkasan hanya DESCRIPTIVE bila feature READY, minimal51 titik dan ATR positif. Selainnya WAIT tanpa harga/bukti/ringkasan lama.
- Drift5s diuji terhadap waktu penerimaan asli; umur snapshot dan candle terakhir terhadap clock konsumen. Pada cache +30s data valid tetap bisa dijelaskan; >60s atau waktu mundur ditolak. Jangan memperbarui timestamp sumber.
- Klasifikasi deskriptif: up bila close>EMA20>EMA50, down bila close<EMA20<EMA50, flat bila semuanya sama, mixed untuk susunan lainnya. Bukan prediksi atau strategi/sinyal BUY/SELL.
- Penjelasan menyatakan posisi close terhadap kedua EMA, susunan EMA20/50 dan ATR14 relatif terhadap close. Persen dihitung Decimal pada context eksplisit80 digit, dibulatkan hanya pada kalimat (2 desimal); angka kecil nonzero ditulis <0,01%, bukan nol. Nilai sumber/raw turunan tetap ada sebagai bukti.
- Output immutable/versioned, source=python, trading_enabled=false, status DESCRIPTIVE/WAIT, reason_codes, trend, title/summary pendek, metadata waktu/market/feature, dan lima bukti: price:close, feat:ema20, feat:ema50, feat:atr14, derived:atr_pct. Tidak ada confidence, action, qty atau akses order.

## API/UI

Tambahkan technical_summary terpisah ke /api/state; field analysis lama tetap unavailable karena Claude belum terhubung. Snapshot lokal dan feed publik sama-sama memakai presenter; source/feed/config/ledger tetap terpisah seperti sebelumnya.

Gunakan panel analisis yang ada untuk "Ringkasan teknikal", badge "Python · read-only", judul/penjelasan/waktu candle yang aktual. Status Claude dan tombol Claude tetap jelas belum aktif. Tidak mengubah tema/layout utama atau menambah framework/dependency. JS menolak summary yang tidak cocok source/version/snapshot/feature/market/waktu, tidak memakai innerHTML. Saat warmup, source gagal/basi, backend gagal atau respons invalid, ringkasan lama dibersihkan bersama harga/grafik.

## Verifikasi dan batas

TDD modul penjelas serta integrasi dua service. Tes tren/equality, contoh indikator yang sudah diketahui, precision/DefaultContext, warmup/ATR0, metadata mismatch, stale/future/clock drift/overflow, dan fallback tanpa payload. Node menguji view model melalui modul kecil yang juga dipakai browser. Jalankan suite penuh, real Indodax -> HTTP -> browser desktop/mobile, serta transisi gagal/stale/recovery terkontrol tanpa harga sintetis diklaim nyata. Satu review source independen di akhir; fix penting RED->GREEN.

Core indicator/config/domain/data/ledger/feed transport tidak diubah. Tidak ada akun, AI/Telegram network, order, scheduler, commit/push atau graph rebuild. Worktree sudah dirty dari milestone sebelumnya: simpan baseline/compare task-only, jangan reset. README/panduan/handoff dan ledger membedakan kemampuan Python sekarang dari Claude yang masih tertunda. Source/provider tidak dijadikan rekomendasi investasi; pengamatan pendek bukan bukti profit atau keandalan24/7.
