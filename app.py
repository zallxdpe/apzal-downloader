"""Downloader video/audio: Flask + yt-dlp."""
import json
import os
import re
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import defaultdict, deque
from urllib.parse import parse_qs, quote, urljoin, urlsplit

import yt_dlp
from flask import Flask, jsonify, request, send_file
from werkzeug.middleware.proxy_fix import ProxyFix

# ---------- Pengaturan (bisa diubah lewat environment variable) ----------
MAX_DURATION = int(os.getenv("MAX_DURATION", 1800))              # detik
MAX_FILESIZE = int(os.getenv("MAX_FILESIZE_MB", 300)) * 1024**2  # per stream
MAX_ACTIVE = int(os.getenv("MAX_ACTIVE", 2))                     # unduhan bersamaan
FILE_TTL = int(os.getenv("FILE_TTL", 900))                       # umur file, detik
RATE_LIMIT = int(os.getenv("RATE_LIMIT", 15))                    # request/menit/IP

# Hanya domain ini yang diterima (mencegah server dipakai membuka alamat internal)
PLATFORMS = {
    "YouTube": ("youtube.com", "youtu.be"),
    "TikTok": ("tiktok.com",),
    "Instagram": ("instagram.com",),
    "Facebook": ("facebook.com", "fb.watch"),
    "X / Twitter": ("twitter.com", "x.com"),
    "Vimeo": ("vimeo.com",),
    "SoundCloud": ("soundcloud.com",),
    "Reddit": ("reddit.com", "redd.it"),
    "Pinterest": ("pinterest.com", "pin.it"),
    "Dailymotion": ("dailymotion.com", "dai.ly"),
    "Twitch": ("twitch.tv",),
    "Streamable": ("streamable.com",),
    "Bilibili": ("bilibili.com", "bilibili.tv", "b23.tv"),
    "Tumblr": ("tumblr.com",),
    "Telegram": ("t.me",),
    "Videy": ("videy.co",),
    "Spotify": ("spotify.com",),  # metadata & tautan resmi saja, unduhan diblokir (DRM)
}
QUALITIES = {"360", "480", "720", "1080"}
NO_WM = "[format_note!*=?watermark][format_id!^=?download]"

app = Flask(__name__, static_folder="static", static_url_path="")
hops = int(os.getenv("TRUSTED_PROXIES", 1))
if hops:
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops)
app.config["MAX_CONTENT_LENGTH"] = 4096

jobs = {}
jobs_lock = threading.Lock()
hits = defaultdict(deque)
ROOT = tempfile.mkdtemp(prefix="dl-")


class UserError(Exception):
    """Pesan yang aman ditampilkan ke pengguna."""


# ---------- Validasi link ----------
def platform_of(url):
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or parts.username or parts.password:
        return None
    if port not in (None, 80, 443) or "\\" in url or any(c.isspace() for c in url):
        return None
    for name, domains in PLATFORMS.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return name
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def next_location(url):
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        opener.open(req, timeout=10).close()
    except urllib.error.HTTPError as e:
        if 300 <= e.code < 400:
            return e.headers.get("Location")
    except OSError:
        pass
    return None


def is_short_link(url):
    p = urlsplit(url)
    host = (p.hostname or "").lower()
    return host in ("fb.watch", "pin.it", "b23.tv") or (
        host.endswith("facebook.com") and p.path.startswith("/share/"))


VIDEY_ID = re.compile(r"[A-Za-z0-9]{6,16}")


def videy_cdn_urls(url):
    """Videy belum punya extractor yt-dlp; videonya file langsung di cdn.videy.co.

    Ekstensi mengikuti aturan resmi situsnya: id 9 karakter berakhiran "2" adalah .mov,
    selain itu .mp4. Kedua kandidat tetap dihitung sebagai fallback.
    """
    p = urlsplit(url)
    host = (p.hostname or "").lower()
    if host == "cdn.videy.co":
        if not p.path.lower().endswith((".mp4", ".mov")):
            raise UserError("Link CDN Videy harus berakhiran .mp4 atau .mov.")
        return url, None
    vid = (parse_qs(p.query).get("id") or [""])[0].strip()
    if not vid:
        vid = p.path.strip("/").split("/")[-1]
    if not VIDEY_ID.fullmatch(vid):
        raise UserError("Link Videy tidak valid. Contoh: https://videy.co/v?id=xxxxxxxxx")
    ext = "mov" if len(vid) == 9 and vid.endswith("2") else "mp4"
    other = "mp4" if ext == "mov" else "mov"
    return f"https://cdn.videy.co/{vid}.{ext}", f"https://cdn.videy.co/{vid}.{other}"


def spotify_oembed(url):
    """Metadata publik Spotify lewat endpoint oEmbed resminya; tanpa unduhan, tanpa DRM."""
    req = urllib.request.Request(
        "https://open.spotify.com/oembed?url=" + quote(url, safe=""),
        headers={"User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read(200000).decode("utf-8"))


def resolve(url):
    """Ikuti link pendek secara manual; tiap lompatan tetap dicek domainnya."""
    for _ in range(5):
        if not is_short_link(url):
            return url
        target = next_location(url)
        if not target:
            return url
        url = urljoin(url, target)
        if not platform_of(url):
            raise UserError("Link pendek mengarah ke situs yang tidak didukung.")
    raise UserError("Link pendek terlalu banyak pengalihan.")


def read_request():
    ip = request.remote_addr or "?"
    now = time.time()
    with jobs_lock:
        q = hits[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= RATE_LIMIT:
            raise UserError("Terlalu banyak permintaan. Coba lagi 1 menit lagi.")
        q.append(now)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise UserError("Permintaan tidak valid.")
    url = str(data.get("url", "")).strip()
    if url.lower().startswith("spotify:"):
        raise UserError("Gunakan tautan https://open.spotify.com/... , bukan URI spotify:.")
    if len(url) > 2000 or not platform_of(url):
        raise UserError("Link tidak valid atau platform belum didukung.")
    return url, data


# ---------- yt-dlp ----------
def base_opts():
    return {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "playlist_items": "1",
        "socket_timeout": 20,
        "retries": 3,
        # matikan extractor "generic" supaya URL sembarang tidak diambil
        "allowed_extractors": ["default", "-generic"],
    }


def build_opts(kind, quality, folder, bitrate=None):
    opts = base_opts()
    opts.update({
        "outtmpl": os.path.join(folder, "%(id).60s.%(ext)s"),
        "max_filesize": MAX_FILESIZE,
    })
    if kind == "audio":
        opts["format"] = f"ba/b{NO_WM}"
        # Bitrate dipilih pengguna (32-200). MP3 CBR hanya punya nilai standar,
        # jadi 200 kbps menyesuaikan ke 192 kbps. Konversi tidak menaikkan kualitas sumber.
        opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": str(effective_bitrate(bitrate)),
        }]
    else:
        # tinggi dibatasi pilihan pengguna; fps mengikuti sumber (60 fps dipakai jika ada).
        # filter "?" (soft): format tanpa metadata tinggi (mis. file langsung Videy) tidak ditolak
        opts["format"] = f"bv*[height<=?{quality}]{NO_WM}+ba/b[height<=?{quality}]{NO_WM}"
        opts["format_sort"] = ["vcodec:h264", "acodec:aac"]
        opts["merge_output_format"] = "mp4"
        opts["postprocessors"] = [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}]
    return opts


def effective_bitrate(bitrate):
    """Bitrate MP3 efektif: dibatasi 32-200 dan turun ke standar CBR maks (192)."""
    try:
        value = int(bitrate) if bitrate is not None else 128
    except (TypeError, ValueError):
        value = 128
    return max(32, min(value, 192))


def first_entry(info):
    if info and info.get("entries") is not None:
        info = next((e for e in info["entries"] if e), None)
    if not info:
        raise UserError("Media tidak ditemukan.")
    return info


def friendly(error):
    text = str(error).lower()
    if "drm" in text:
        return "Konten ini dilindungi DRM dan tidak bisa diunduh."
    if any(w in text for w in ("sign in", "login", "log in", "private", "cookies", "not a bot")):
        return "Konten privat atau platform meminta login. Coba link publik lain."
    if "unsupported url" in text or "no suitable extractor" in text:
        return "Link ini tidak berisi video/audio yang didukung."
    return "Gagal mengambil media. Link mungkin sudah dihapus atau server diblokir platform."


def run_job(job_id, url, kind, quality, bitrate=None):
    job = jobs[job_id]
    folder = job["folder"]
    reason = []
    alt_url = None

    def check(info, *, incomplete=False):
        if info.get("is_live"):
            reason.append("Siaran langsung tidak didukung.")
        elif (info.get("duration") or 0) > MAX_DURATION:
            reason.append(f"Durasi melebihi {MAX_DURATION // 60} menit.")
        return reason[-1] if reason else None

    def progress(d):
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d.get("status") == "downloading" and total:
            job["progress"] = min(99, int(d.get("downloaded_bytes", 0) * 100 / total))

    try:
        url = resolve(url)
        platform = platform_of(url)
        opts = build_opts(kind, quality, folder, bitrate)
        if platform == "Videy":
            url, alt_url = videy_cdn_urls(url)
            opts["allowed_extractors"] = ["generic"]  # file langsung, host sudah divalidasi
        opts["match_filter"] = check
        opts["progress_hooks"] = [progress]
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
        except Exception as e:
            if not alt_url:
                raise
            app.logger.info("videy mp4 gagal, mencoba .mov: %s", e)
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(alt_url, download=True)
        if reason:
            raise UserError(reason[-1])
        info = first_entry(info)
        ext = ".mp3" if kind == "audio" else ".mp4"
        files = [f for f in os.listdir(folder) if f.endswith(ext)]
        if not files:
            raise UserError("File tidak jadi. Ukurannya mungkin melebihi batas server.")
        path = os.path.join(folder, files[0])
        title = "".join(c for c in info.get("title") or "" if c.isalnum() or c in " -_")
        job.update(path=path, name=(title.strip()[:80] or "download") + ext,
                   progress=100, status="done",
                   audio_bitrate=effective_bitrate(bitrate) if kind == "audio" else None)
    except UserError as e:
        job.update(status="error", error=str(e))
    except Exception as e:  # yt-dlp bisa melempar banyak jenis error
        app.logger.warning("job %s gagal: %s", job_id, e)
        job.update(status="error", error=friendly(e))
    finally:
        job["finished"] = time.time()


# ---------- Pembersihan file ----------
def cleanup():
    now = time.time()
    with jobs_lock:
        for job_id, job in list(jobs.items()):
            if job.get("finished") and now - job["finished"] > FILE_TTL:
                shutil.rmtree(job["folder"], ignore_errors=True)
                del jobs[job_id]
        for ip, q in list(hits.items()):
            if not q or now - q[-1] > 60:
                del hits[ip]


def janitor():
    while True:
        time.sleep(60)
        cleanup()


threading.Thread(target=janitor, daemon=True).start()


# ---------- Route ----------
@app.errorhandler(UserError)
def user_error(e):
    return jsonify(error=str(e)), 400


@app.after_request
def headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.get("/health")
def health():
    return jsonify(ok=True)


@app.post("/api/info")
def info_route():
    url, _ = read_request()
    platform = platform_of(url)
    if platform == "Spotify":
        try:
            meta = spotify_oembed(url)
        except Exception:
            app.logger.warning("spotify oembed gagal")
            raise UserError("Tidak bisa mengambil metadata Spotify. Pastikan tautan publik.")
        return jsonify(
            title=meta.get("title") or "Spotify",
            thumbnail=meta.get("thumbnail_url"),
            duration=0,
            platform="Spotify",
            official_url=url,
            metadata_only=True,
        )
    opts = base_opts()
    if platform == "Videy":
        url, _alt = videy_cdn_urls(url)
        opts["allowed_extractors"] = ["generic"]
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = first_entry(ydl.extract_info(url, download=False))
    except UserError:
        raise
    except Exception as e:
        app.logger.warning("info gagal: %s", e)
        raise UserError(friendly(e))
    formats = info.get("formats") or []
    heights = sorted({int(f["height"]) for f in formats
                      if f.get("height") and f.get("vcodec") != "none"})
    fps = max((int(f.get("fps") or 0) for f in formats), default=0)
    return jsonify(
        title=info.get("title") or "Tanpa judul",
        thumbnail=info.get("thumbnail"),
        duration=int(info.get("duration") or 0),
        platform=platform_of(url),
        heights=heights or None,
        fps=fps or None,
    )


@app.post("/api/jobs")
def create_job():
    url, data = read_request()
    if platform_of(url) == "Spotify":
        raise UserError(
            "Unduhan Spotify tidak tersedia: lagu dilindungi DRM. "
            "Buka tautan untuk memutar di aplikasi resmi."
        )
    kind = data.get("kind")
    quality = str(data.get("quality", "1080"))
    bitrate = data.get("bitrate")
    if bitrate is not None and (not isinstance(bitrate, int) or not 32 <= bitrate <= 200):
        raise UserError("Bitrate audio harus angka 32-200 kbps.")
    if kind not in ("video", "audio") or quality not in QUALITIES:
        raise UserError("Pilihan format tidak valid.")
    cleanup()
    with jobs_lock:
        if sum(1 for j in jobs.values() if j["status"] == "working") >= MAX_ACTIVE:
            return jsonify(error="Server sedang penuh. Coba sebentar lagi."), 429
        job_id = uuid.uuid4().hex
        jobs[job_id] = {"status": "working", "progress": 0,
                        "folder": tempfile.mkdtemp(dir=ROOT)}
    threading.Thread(target=run_job, args=(job_id, url, kind, quality, bitrate), daemon=True).start()
    return jsonify(id=job_id), 202


@app.get("/api/jobs/<job_id>")
def job_status(job_id):
    job = jobs.get(job_id)
    if not job:
        return jsonify(error="Tugas tidak ditemukan atau sudah kedaluwarsa."), 404
    return jsonify(status=job["status"], progress=job["progress"], error=job.get("error"),
                   audio_bitrate=job.get("audio_bitrate"))


@app.get("/api/jobs/<job_id>/file")
def job_file(job_id):
    job = jobs.get(job_id)
    if not job or job["status"] != "done":
        return jsonify(error="File tidak tersedia."), 404
    return send_file(job["path"], as_attachment=True, download_name=job["name"])


if __name__ == "__main__":
    # port 7860 = default Hugging Face Spaces; bisa dioverride lewat env PORT
    app.run(port=int(os.getenv("PORT", 7860)))
