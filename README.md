# Apzal Downloader

Unduh video (MP4) dan audio (MP3) dari YouTube, TikTok, Instagram, Facebook, Videy, X/Twitter,
Vimeo, SoundCloud, Reddit, Pinterest,
Dailymotion, Twitch, Streamable, Bilibili, Tumblr, dan Telegram (postingan publik).
Video dibatasi kualitas yang kamu pilih (360p-1080p, fps mengikuti sumber, termasuk 60 fps;
tanpa upscaling), audio MP3 hingga 200 kbps (konversi tidak menambah kualitas sumber).
Dibuat dengan Flask + yt-dlp.

## Penting
- **GitHub Pages tidak bisa menjalankan web ini** karena butuh server Python. GitHub hanya
  tempat menyimpan kode; web dijalankan di hosting seperti Render.
- Spotify: hanya metadata dan tautan pemutaran resmi (oEmbed publik). Unduhan lagu Spotify
  tidak tersedia karena dilindungi DRM, dan kami tidak melewati DRM.
- Videy: belum ada extractor yt-dlp, jadi Videy ditangani langsung: tautan `videy.co/v?id=...`
  diarahkan ke file aslinya di `cdn.videy.co` (mp4/mov). Ekstensi mengikuti aturan resmi situs.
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

Pastikan Language tetap **Docker** dan root direktori adalah akar repo (bukan subfolder).
Kalau `render.yaml` ikut terbaca, Render memakai konfigurasi Blueprint dari repo ini.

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
coba satu link publik dari tiap platform. Catatan pengujian nyata (Desember 2026, IP data center):
YouTube, TikTok, Facebook, dan Videy terverifikasi mengambil info/unduh; Instagram sering
meminta login dari IP server (pesan penjelasan sudah ditampilkan); Spotify hanya metadata.

## Halaman "Not Found" di Render
Jika `https://nama.onrender.com/health` mengembalikan teks polos `Not Found` dengan header
`x-render-routing: no-server`, permintaan itu bahkan belum sampai ke aplikasi. Artinya:
- service Render belum dibuat / sedang tidak berjalan (suspend / build gagal / salah nama URL), atau
- service dibuat sebagai Static Site atau Python biasa, bukan **Web Service Docker** dari akar repo.
Solusi: buat ulang sebagai Web Service dengan Language **Docker**, root `./`, lalu cek
`https://nama.onrender.com/health` sampai membalas `{"ok":true}`.

## Jika gagal
- Semua platform mendadak gagal: deploy ulang tanpa cache (**Manual Deploy > Clear build cache &
  deploy**) agar yt-dlp terbaru terpasang.
- YouTube/Instagram meminta login: platform sering memblokir IP server hosting. Ini tidak
  selalu bisa diatasi dari kode.
