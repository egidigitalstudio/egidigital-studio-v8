# EGIDIGITAL AI Video Studio, versi cloud
Semua langkah bisa dari browser laptop atau HP. Tidak ada yang dipasang di perangkat.

## 1. API key
- Gemini: aistudio.google.com > Get API key
- Cloudflare: dash.cloudflare.com > Workers AI > Use REST API (Account ID + token)

## 2. Penyimpanan (Supabase)
Buat project di supabase.com. Storage > New bucket bernama `egi`, JANGAN public.
Salin Project URL dan secret key (Settings > API Keys).

## 3. Kode ke GitHub
Di github.com buat repository Private, lalu Add file > Upload files: unggah semua isi ZIP (bukan ZIP-nya).

## 4. Deploy (Render)
render.com > New > Web Service > pilih repository > Language: Docker > Instance: Free.
Environment variables:
- APP_PASSWORD (minimal 10 karakter, acak)
- SUPABASE_URL
- SUPABASE_KEY (secret key)
Lalu Deploy.

## 5. Pakai
Buka alamat https://...onrender.com. Username bebas, password = APP_PASSWORD.
Isi "Pengaturan API Key" sekali. Isi ide, pilih, tekan AUTO. Coba 15-30 detik dulu.
Biarkan halaman terbuka sampai selesai. Jika gagal, tekan Lanjutkan.

## Batasan
- Render Free: 512 MB RAM, 0,1 CPU, tidur setelah 15 menit tanpa trafik. Render video sangat lambat.
- Supabase Free: total 1 GB, maks 50 MB per file, project dijeda setelah 1 minggu tidak aktif.
- Cloudflare: 10.000 neuron per hari. Gemini free tier punya batas kuota.
- Video panjang (menit ke atas) sebaiknya memakai instance berbayar.
- Jangan jalankan lebih dari satu instance. Belum ada akun multi-pengguna.
- Musik latar: tambahkan music.mp3 (yang boleh Anda pakai) ke repository.

## BangunWeb AI Router
1. Ambil key (awalan bwr_live_) di bangunweb.com > Kunci API. Disarankan atur batas token per kunci di dasbor.
2. Isi di "Pengaturan API Key", tekan Simpan, lalu Test Connection dan pilih model.
3. AUTO membuat judul, naskah, storyboard, prompt gambar (1 permintaan). Periksa, lalu tekan Setujui.
4. Subtitle dibuat dari narasi di server, tanpa token.
Tanpa key BangunWeb, naskah memakai Gemini. Gambar (Cloudflare) dan suara (Gemini) belum lewat BangunWeb.
Saldo dibaca langsung dari API, jadi isi ulang ke 60M tidak perlu mengubah kode.
