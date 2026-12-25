# Egidigital Studio AI Video Generator — Starter

Starter website berbasis Next.js untuk Vercel. Berisi landing page dan form prompt video.

## Catatan penting
Form ini belum menghasilkan file video. Untuk generasi video nyata, integrasikan API/model video (misalnya provider yang menyediakan text-to-video). API key harus disimpan sebagai environment variable di Vercel, jangan ditaruh di kode browser.

## Jalankan di komputer
1. Install Node.js versi LTS.
2. Ekstrak folder ini.
3. Buka terminal di folder project lalu jalankan:
   `npm install`
   `npm run dev`
4. Buka http://localhost:3000

## Deploy lewat GitHub + Vercel
1. Upload seluruh file/folder ini ke repository GitHub `egidigital-studio-v8` (bukan hanya README).
2. Di Vercel, pilih Add New Project lalu Import repository tersebut.
3. Framework Next.js biasanya terdeteksi otomatis. Klik Deploy.

## Neon
DATABASE_URL dari Neon belum digunakan di starter ini. Langkah berikutnya adalah menambahkan route server, tabel riwayat prompt, lalu menghubungkan provider video AI.
