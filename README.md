---
title: Apzal Downloader
emoji: "📥"
colorFrom: blue
colorTo: green
sdk: docker
pinned: false
app_port: 7860
tags:
  - flask
  - yt-dlp
  - video-downloader
  - youtube
  - tiktok
---

# Apzal Downloader

Web downloader tanpa login, tanpa akun, tanpa iklan. Tempel link, pilih format, unduh.

## Fungsi
- Unduh video publik sebagai MP4 dan audio publik sebagai MP3, langsung dari browser.
- Kualitas video 360p / 480p / 720p / 1080p, hanya jika kualitas itu tersedia dari sumber (fps mengikuti sumber, hingga 60 fps). Tidak ada upscaling.
- Bitrate MP3 bisa dipilih 32-200 kbps. MP3 CBR menyesuaikan ke nilai standar terdekat (200 kbps menjadi 192 kbps). Konversi bitrate tidak menaikkan kualitas sumber.
- Batas server: durasi maksimal 30 menit, ukuran file maksimal 300 MB per unduhan.
- Link Spotify hanya menampilkan metadata (judul, artwork) dan tombol buka pemutaran resmi. Unduhan lagu Spotify tidak didukung karena lagu dilindungi DRM.
- Validasi host dan proteksi SSRF aktif; hanya link publik yang diproses. Konten privat, login, paywall, dan DRM ditolak dengan pesan yang jelas.

## Cara pakai
1. Buka halaman utama, tempel link publik, tekan **Cek link**.
2. Pilih **MP4 (video)** atau **MP3 (audio)**.
3. Untuk MP4: pilih kualitas yang tampil. Kualitas yang tidak tersedia dari sumber otomatis nonaktif dengan catatan "Tidak tersedia dari sumber".
4. Untuk MP3: pilih bitrate 32-200 kbps (default 128 kbps).
5. Tekan **Unduh**, tunggu proses selesai, lalu tekan **Simpan file**. Tekan **← Ganti link** untuk mengunduh lagi.

## Platform yang didukung
| Platform | Keterangan |
|---|---|
| YouTube | video & audio |
| TikTok | video |
| Facebook | video |
| Instagram | video publik (konten privat/login ditolak) |
| Videy | video |
| Spotify | metadata + tautan pemutaran resmi saja (tanpa unduhan) |

Juga mendukung: X/Twitter, Vimeo, SoundCloud, Reddit, Pinterest, Dailymotion, Twitch, Streamable, Bilibili, Tumblr, Telegram.

API: `/api/info` (cek link), `/api/jobs` (mulai unduh), `/health` (status server).
