# Apzal Downloader

Unduh video (MP4) dan audio (MP3) dari YouTube, TikTok, Instagram, Facebook, X/Twitter,
Vimeo, SoundCloud, Reddit, Pinterest,
Dailymotion, Twitch, Streamable, Bilibili, Tumblr, dan Telegram (postingan publik).
Default video maksimal 1080p (mengikuti sumbernya), audio MP3 128 kbps. Dibuat dengan Flask + yt-dlp.

## Penting
- **GitHub Pages tidak bisa menjalankan web ini** karena butuh server Python. GitHub hanya
  tempat menyimpan kode; web dijalankan di hosting seperti Render.
- Spotify tidak didukung (DRM).
- TikTok: diambil versi tanpa watermark jika tersedia. Watermark yang sudah menempel di
  dalam video tidak bisa dihapus.
- Unduh hanya konten milik sendiri atau yang diizinkan. Mengunduh bisa melanggar aturan platform.

## Online-kan (GitHub + Render)
1. Buat repository baru di https://github.com/new.
2. **Add file > Upload files**, lalu upload *isi* folder ini (`app.py` harus ada di halaman
   utama repo, folder `static` dan `tests` ikut). Commit.
3. Di https://render.com login dengan GitHub, pilih **New > Web Service**, pilih repo tadi.
4. Language: **Docker**. Pilih instance **Free**, lalu **Deploy**.
5. Setelah selesai, bagikan alamat `https://nama-kamu.onrender.com`.

Paket gratis biasanya "tidur" jika lama tidak dipakai, jadi akses pertama bisa lambat.

## Jalankan di komputer sendiri
Butuh Python 3.11+, ffmpeg, dan Deno (untuk YouTube).

    pip install -r requirements.txt
    python app.py

Buka http://127.0.0.1:8000

## Pengaturan (Environment variables)
| Nama | Default | Arti |
|---|---|---|
| MAX_DURATION | 1800 | durasi maksimal (detik) |
| MAX_FILESIZE_MB | 300 | ukuran maksimal per stream |
| MAX_ACTIVE | 2 | unduhan bersamaan |
| FILE_TTL | 900 | file dihapus setelah (detik) |
| RATE_LIMIT | 15 | permintaan per menit per IP |
| TRUSTED_PROXIES | 1 | jumlah proxy di depan server; isi 0 jika tanpa proxy |

## Ganti nama dan foto
Nama ada di `static/index.html`. Foto latar: timpa `static/bg.jpg`.

## Cek fitur sebelum menambah fitur baru
    python -m unittest discover -s tests

Tes ini memakai yt-dlp tiruan: menguji logika server, bukan unduhan asli. Setelah deploy,
coba satu link publik dari tiap platform.

## Jika gagal
- Semua platform mendadak gagal: deploy ulang tanpa cache (**Manual Deploy > Clear build cache &
  deploy**) agar yt-dlp terbaru terpasang.
- YouTube/Instagram meminta login: platform sering memblokir IP server hosting. Ini tidak
  selalu bisa diatasi dari kode.
