"""Tes logika server. yt-dlp dipalsukan, jadi tidak butuh internet."""
import os
import sys
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.modules.setdefault("yt_dlp", types.SimpleNamespace(YoutubeDL=None))
import app as server  # noqa: E402


class FakeYDL:
    info = {"title": "Video Tes / <1>", "duration": 65}
    error = None

    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def extract_info(self, url, download):
        if self.error:
            raise Exception(self.error)
        if download:
            if self.opts["match_filter"](self.info):
                return self.info
            ext = "mp3" if self.opts["format"].startswith("ba/") else "mp4"
            with open(self.opts["outtmpl"] % {"id": "abc", "ext": ext}, "wb") as f:
                f.write(b"data")
        return self.info


class Tests(unittest.TestCase):
    def setUp(self):
        server.jobs.clear()
        server.hits.clear()
        FakeYDL.info = {"title": "Video Tes / <1>", "duration": 65}
        FakeYDL.error = None
        patcher = mock.patch.object(server.yt_dlp, "YoutubeDL", FakeYDL)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = server.app.test_client()

    def post(self, path, **body):
        return self.client.post(path, json=body)

    def run_job(self, kind):
        res = self.post("/api/jobs", url="https://youtu.be/x", kind=kind, quality="720")
        self.assertEqual(res.status_code, 202)
        job_id = res.json["id"]
        for _ in range(100):
            job = self.client.get(f"/api/jobs/{job_id}").json
            if job["status"] != "working":
                return job_id, job
            time.sleep(0.02)
        self.fail("job macet")

    def test_allowed_links(self):
        for url in ("https://www.youtube.com/watch?v=a", "https://vt.tiktok.com/a/",
                    "https://instagram.com/reel/a", "https://fb.watch/a", "https://x.com/u/status/1"):
            self.assertIsNotNone(server.platform_of(url), url)

    def test_new_platforms(self):
        for url in ("https://dai.ly/a", "https://www.twitch.tv/videos/1", "https://streamable.com/a",
                    "https://b23.tv/a", "https://a.tumblr.com/post/1", "https://t.me/a/1"):
            self.assertIsNotNone(server.platform_of(url), url)

    def test_defaults(self):
        self.assertEqual(server.build_opts("audio", "1080", "d")["postprocessors"][0]["preferredquality"], "128")
        self.assertEqual(server.build_opts("audio", "1080", "d", bitrate=200)["postprocessors"][0]["preferredquality"], "192")
        self.assertEqual(server.build_opts("audio", "1080", "d", bitrate=96)["postprocessors"][0]["preferredquality"], "96")
        self.assertEqual(server.effective_bitrate("bukan angka"), 128)
        fmt = server.build_opts("video", "720", "d")["format"]
        self.assertIn("height<=?720", fmt)
        self.assertNotIn("res:", server.build_opts("video", "720", "d")["format_sort"])
        with mock.patch.object(server.threading, "Thread") as thread:
            self.post("/api/jobs", url="https://youtu.be/x", kind="video")
        self.assertEqual(thread.call_args.kwargs["args"][3], "1080")

    def test_blocked_links(self):
        for url in ("http://127.0.0.1/", "http://169.254.169.254/", "file:///etc/passwd",
                    "https://youtube.com.evil.com/", "https://evil.com/?u=youtube.com",
                    "https://youtube.com@evil.com/", "https://evil.com\\@youtube.com/",
                    "https://youtube.com:8080/", "https://notx.com/a", "bukan link"):
            self.assertIsNone(server.platform_of(url), url)

    def test_spotify_metadata_only(self):
        with mock.patch.object(server, "spotify_oembed",
                               return_value={"title": "Lagu", "thumbnail_url": "https://i.scdn.co/x.jpg"}):
            res = self.post("/api/info", url="https://open.spotify.com/track/a")
            self.assertEqual(res.status_code, 200)
            self.assertTrue(res.json["metadata_only"])
            self.assertEqual(res.json["platform"], "Spotify")
            self.assertEqual(res.json["official_url"], "https://open.spotify.com/track/a")
        res = self.post("/api/jobs", url="https://open.spotify.com/track/a", kind="audio", quality="360")
        self.assertEqual(res.status_code, 400)
        self.assertIn("DRM", res.json["error"])
        self.assertEqual(self.client.post("/api/info", data="x").status_code, 400)

    def test_videy(self):
        self.assertEqual(server.platform_of("https://videy.co/v?id=YhxXVVw3"), "Videy")
        self.assertEqual(server.platform_of("https://cdn.videy.co/YhxXVVw3.mp4"), "Videy")
        primary, alt = server.videy_cdn_urls("https://videy.co/v?id=YhxXVVw3")
        self.assertEqual((primary, alt),
                         ("https://cdn.videy.co/YhxXVVw3.mp4", "https://cdn.videy.co/YhxXVVw3.mov"))
        primary, alt = server.videy_cdn_urls("https://videy.co/v?id=Abcdefg12")
        self.assertTrue(primary.endswith(".mov"))
        with self.assertRaises(server.UserError):
            server.videy_cdn_urls("https://videy.co/v?id=bad id!!")
        job_id, job = self.run_job("video")  # jalur videy lewat fake downloader
        self.assertEqual(job["status"], "done", job)
        res = self.client.get(f"/api/jobs/{job_id}/file")
        self.assertEqual(res.data, b"data")
        res.close()

    def test_videy_invalid_via_api(self):
        res = self.post("/api/info", url="https://videy.co/v?id=abcdefghijklmnopqrst")
        self.assertEqual(res.status_code, 400)

    def test_health_and_homepage(self):
        res = self.client.get("/health")
        self.assertEqual((res.status_code, res.json), (200, {"ok": True}))
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn(b"Apzal Downloader", home.data)

    def test_info(self):
        res = self.post("/api/info", url="https://youtu.be/x")
        self.assertEqual((res.status_code, res.json["platform"]), (200, "YouTube"))

    def test_info_quality_availability(self):
        FakeYDL.info = {"title": "a", "duration": 10, "formats": [
            {"height": 360, "vcodec": "avc1", "fps": 30},
            {"height": 720, "vcodec": "avc1", "fps": 60},
            {"height": None, "vcodec": "none", "fps": None},
        ]}
        res = self.post("/api/info", url="https://youtu.be/x")
        self.assertEqual(res.json["heights"], [360, 720])
        self.assertEqual(res.json["fps"], 60)

    def test_video_and_audio(self):
        for kind, ext in (("video", ".mp4"), ("audio", ".mp3")):
            job_id, job = self.run_job(kind)
            self.assertEqual(job["status"], "done", job)
            res = self.client.get(f"/api/jobs/{job_id}/file")
            self.assertEqual(res.data, b"data")
            self.assertIn(ext, res.headers["Content-Disposition"])
            res.close()

    def test_too_long(self):
        FakeYDL.info = {"title": "a", "duration": 99999}
        self.assertIn("Durasi", self.run_job("video")[1]["error"])

    def test_platform_error_is_friendly(self):
        FakeYDL.error = "Sign in to confirm you're not a bot"
        self.assertIn("login", self.run_job("video")[1]["error"])

    def test_bad_format(self):
        res = self.post("/api/jobs", url="https://youtu.be/x", kind="exe", quality="720")
        self.assertEqual(res.status_code, 400)

    def test_bitrate_validation(self):
        res = self.post("/api/jobs", url="https://youtu.be/x", kind="audio", quality="720", bitrate=300)
        self.assertEqual(res.status_code, 400)
        res = self.post("/api/jobs", url="https://youtu.be/x", kind="audio", quality="720", bitrate="abc")
        self.assertEqual(res.status_code, 400)
        res = self.post("/api/jobs", url="https://youtu.be/x", kind="audio", quality="720", bitrate=64)
        self.assertEqual(res.status_code, 202)
        with mock.patch.object(server.threading, "Thread") as thread:
            self.post("/api/jobs", url="https://youtu.be/x", kind="audio", quality="720", bitrate=200)
        self.assertEqual(thread.call_args.kwargs["args"][4], 200)

    def test_job_status_has_audio_bitrate(self):
        job_id, job = self.run_job("audio")
        self.assertEqual(job["status"], "done", job)
        self.assertEqual(self.client.get(f"/api/jobs/{job_id}").json["audio_bitrate"], 128)

    def test_busy_and_rate_limit(self):
        for i in range(server.MAX_ACTIVE):
            server.jobs[str(i)] = {"status": "working"}
        res = self.post("/api/jobs", url="https://youtu.be/x", kind="video")
        self.assertEqual(res.status_code, 429)
        server.jobs.clear()
        for _ in range(server.RATE_LIMIT):
            res = self.post("/api/info", url="https://youtu.be/x")
        self.assertIn("Terlalu banyak", res.json["error"])

    def test_short_link_cannot_escape(self):
        with mock.patch.object(server, "next_location", return_value="http://127.0.0.1/"):
            with self.assertRaises(server.UserError):
                server.resolve("https://fb.watch/a")

    def test_cleanup(self):
        job_id, _ = self.run_job("video")
        folder = server.jobs[job_id]["folder"]
        server.jobs[job_id]["finished"] = 1
        server.cleanup()
        self.assertFalse(os.path.exists(folder))
        self.assertEqual(self.client.get(f"/api/jobs/{job_id}").status_code, 404)


if __name__ == "__main__":
    unittest.main()
