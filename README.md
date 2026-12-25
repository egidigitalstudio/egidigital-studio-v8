# EGIDIGITAL AI Video Studio
Butuh Python 3.10+ dan FFmpeg (ffmpeg, ffprobe di PATH, dengan libass untuk subtitle).

    pip install -r requirements.txt
    uvicorn app:app

Buka http://127.0.0.1:8000

## Konfigurasi
Salin .env.example menjadi .env lalu isi key (jangan bagikan file .env). Alternatif: environment variable.
- ANTHROPIC_API_KEY: ide dan naskah AI (berbayar). Opsional ANTHROPIC_MODEL.
- GEMINI_API_KEY: gambar AI (umumnya berbayar). Opsional GEMINI_IMAGE_MODEL.
- Suara: edge-tts, tanpa key, layanan tidak resmi, butuh internet.

## Deploy (VPS Linux, disarankan min. 2 vCPU, 4 GB RAM)
1. Pasang Docker. Arahkan DNS domain (A record) ke IP server. Buka port 80 dan 443.
2. cp .env.example .env, isi API key, INVITE_CODE, DOMAIN.
3. docker compose up -d --build   (HTTPS otomatis oleh Caddy)
4. Update: ganti kode, ulangi perintah 3. Log: docker compose logs -f app
5. Backup: docker compose stop app && docker compose cp app:/app/data ./backup && docker compose start app

## Admin
docker compose exec app python auth.py EMAIL credit 50
docker compose exec app python auth.py EMAIL password PASSWORDBARU
docker compose exec app python auth.py EMAIL claim   (ambil alih proyek lama V4)
