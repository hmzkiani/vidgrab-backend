#!/usr/bin/env python3
"""Private video downloader prototype for Hamza / NextGen Digital.

Local use only. Paste a public video link, preview it, download it.
Uses yt-dlp + ffmpeg. No file is kept after download.
"""
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOWNLOADS = ROOT / "downloads"
DOWNLOADS.mkdir(exist_ok=True)
PORT = int(os.environ.get("PORT", "8765"))
MAX_FILESIZE = "300M"
TIMEOUT = 240


def ytdlp_cmd():
    """Find yt-dlp: same venv first, then PATH, then python -m yt_dlp."""
    exe = Path(sys.executable).parent / ("yt-dlp.exe" if os.name == "nt" else "yt-dlp")
    if exe.exists():
        return [str(exe)]
    found = shutil.which("yt-dlp")
    if found:
        return [found]
    return [sys.executable, "-m", "yt_dlp"]


def validate_url(url):
    if not isinstance(url, str) or len(url) > 2048:
        return "Link theek nahi hai."
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return "Sirf http/https wala pura link paste karo."
    host = parsed.hostname.lower()
    if host in ("localhost",) or host.endswith(".local"):
        return "Ye link allowed nahi hai."
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local:
            return "Ye link allowed nahi hai."
    except ValueError:
        pass
    return None


def platform_name(url, extractor=""):
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    table = [
        ("tiktok", "TikTok"), ("youtube", "YouTube"), ("youtu.be", "YouTube"),
        ("instagram", "Instagram"), ("facebook", "Facebook"), ("fb.watch", "Facebook"),
        ("twitter", "X (Twitter)"), ("x.com", "X (Twitter)"), ("pinterest", "Pinterest"),
        ("vimeo", "Vimeo"), ("dailymotion", "Dailymotion"), ("reddit", "Reddit"),
        ("twitch", "Twitch"), ("soundcloud", "SoundCloud"),
    ]
    for key, name in table:
        if key in host:
            return name
    return extractor or "Video"


def run_ytdlp(args, timeout=TIMEOUT):
    cmd = ytdlp_cmd() + ["--no-playlist", "--no-warnings", "--socket-timeout", "30", "--concurrent-fragments", "8"]
    if shutil.which("node"):
        # YouTube extraction needs a JS runtime for full format lists.
        cmd += ["--js-runtimes", "node"]
    try:
        import curl_cffi  # noqa: F401
        # Browser TLS fingerprint; TikTok/Facebook often reject plain clients.
        cmd += ["--impersonate", "chrome"]
    except Exception:
        pass
    cmd += args
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0 and "not a bot" in (proc.stderr or "").lower():
        # YouTube bot wall on server IPs: retry via alternate player clients.
        import time
        for client in ("android", "ios", "tv", "mweb"):
            time.sleep(2)
            retry = cmd[:-len(args)] + ["--extractor-args", f"youtube:player_client={client}"] + args if args else cmd
            proc = subprocess.run(retry, capture_output=True, text=True, timeout=timeout)
            if proc.returncode == 0:
                break
    return proc


def friendly_error(stderr):
    text = (stderr or "").strip()
    low = text.lower()
    if "sign in to confirm" in low or "not a bot" in low:
        return "YouTube blocked this server as a bot. Please try again in a few minutes, or try another link."
    if "age-restricted" in low or "age restricted" in low:
        return "This video is age-restricted and needs a login, so it cannot be downloaded here."
    if "timed out" in low or "timeout" in low:
        return "The platform took too long to respond. Please try again."
    if "private" in low:
        return "This video is private and cannot be downloaded."
    if "login" in low or "log in" in low or "cookies" in low:
        return "This video needs a login, so it cannot be downloaded here."
    if "unavailable" in low or "removed" in low:
        return "This video is unavailable or has been removed."
    if "unsupported url" in low:
        return "This link is not supported."
    last = [line for line in text.splitlines() if line.strip()]
    return (last[-1][:300] if last else "Something went wrong. Please try again.")


def get_info(url):
    proc = run_ytdlp(["--dump-single-json", "--skip-download", url], timeout=90)
    if proc.returncode != 0:
        raise RuntimeError(friendly_error(proc.stderr))
    data = json.loads(proc.stdout)
    heights = sorted({f.get("height") for f in data.get("formats", []) if f.get("height")}, reverse=True)
    return {
        "title": data.get("title") or "Video",
        "thumbnail": data.get("thumbnail") or "",
        "duration": data.get("duration"),
        "uploader": data.get("uploader") or data.get("channel") or "",
        "platform": platform_name(url, data.get("extractor_key") or ""),
        "heights": heights[:8],
        "webpage_url": data.get("webpage_url") or url,
    }


def get_direct(url):
    """Fast path: single-file format URL so the browser downloads straight
    from the platform CDN and saves to the device in seconds."""
    proc = run_ytdlp(["-f", "best[ext=mp4][vcodec^=avc1]/best[ext=mp4]/best", "-g", url])
    lines = [l.strip() for l in proc.stdout.splitlines() if l.strip().startswith("http")]
    if proc.returncode != 0 or not lines:
        raise RuntimeError(friendly_error(proc.stderr))
    return {"direct_url": lines[0]}


def download(url, quality):
    tmp = Path(tempfile.mkdtemp(prefix="dl-", dir=DOWNLOADS))
    out_template = str(tmp / "%(title).80s.%(ext)s")
    if quality == "audio":
        fmt_args = ["-f", "bestaudio/best", "-x", "--audio-format", "mp3"]
    elif quality == "best":
        # Highest resolution the source offers (Hamza's standing choice:
        # quality high honi chahiye), H.264/AAC preferred for phones.
        fmt_args = ["-S", "res,vcodec:h264,acodec:aac",
                    "-f", "bestvideo[vcodec^=avc1]+bestaudio[acodec^=mp4a]/bestvideo[vcodec^=avc1]+bestaudio/bestvideo+bestaudio/best",
                    "--merge-output-format", "mp4"]
    elif quality in ("480", "720", "1080"):
        # res:<n> uses the smaller side, so a vertical Short at "720"
        # correctly becomes 720x1280 instead of 360x640. Prefer H.264/AAC
        # so the MP4 plays on phones; fall back to whatever exists.
        fmt_args = ["-S", f"res:{quality},vcodec:h264,acodec:aac",
                    "-f", "bestvideo[vcodec^=avc1]+bestaudio[acodec^=mp4a]/bestvideo[vcodec^=avc1]+bestaudio/bestvideo+bestaudio/best",
                    "--merge-output-format", "mp4"]
    else:  # 720 default
        fmt_args = ["-S", "res:720,vcodec:h264,acodec:aac",
                    "-f", "bestvideo[vcodec^=avc1]+bestaudio[acodec^=mp4a]/bestvideo[vcodec^=avc1]+bestaudio/bestvideo+bestaudio/best",
                    "--merge-output-format", "mp4"]
    proc = run_ytdlp(fmt_args + ["--max-filesize", MAX_FILESIZE, "-o", out_template, url])
    files = [p for p in tmp.iterdir() if p.is_file() and not p.name.endswith(".part")]
    if proc.returncode != 0 or not files:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError(friendly_error(proc.stderr))
    files.sort(key=lambda p: p.stat().st_size, reverse=True)
    return tmp, ensure_phone_friendly(files[0])


def ensure_phone_friendly(path):
    """Transcode VP9/HEVC etc. to H.264 so the MP4 plays on any phone."""
    if path.suffix.lower() not in (".mp4", ".mkv", ".webm", ".mov"):
        return path
    if not shutil.which("ffprobe") or not shutil.which("ffmpeg"):
        return path
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=30)
    codec = probe.stdout.strip().lower()
    if codec in ("h264", ""):
        return path
    out = path.with_name(path.stem + "-h264.mp4")
    proc = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(path),
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
         "-c:a", "aac", "-movflags", "+faststart", str(out)],
        capture_output=True, text=True, timeout=TIMEOUT)
    if proc.returncode == 0 and out.exists() and out.stat().st_size > 0:
        path.unlink(missing_ok=True)
        return out
    return path


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def send_cors(self):
        # Blogger preview / alag origin se API call ke liye sirf CORS headers.
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Expose-Headers", "Content-Disposition")

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def send_json(self, obj, status=200):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > 10000:
            return {}
        try:
            return json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            return {}

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            page = (ROOT / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)
        elif self.path == "/api/health":
            proc = run_ytdlp(["--version"], timeout=30)
            self.send_json({"ok": proc.returncode == 0,
                            "yt_dlp": proc.stdout.strip(),
                            "ffmpeg": bool(shutil.which("ffmpeg"))})
        else:
            self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        data = self.read_json()
        url = (data.get("url") or "").strip()
        problem = validate_url(url)
        if problem:
            self.send_json({"error": problem}, 400)
            return
        try:
            if self.path == "/api/info":
                self.send_json(get_info(url))
            elif self.path == "/api/direct":
                self.send_json(get_direct(url))
            elif self.path == "/api/download":
                quality = str(data.get("quality") or "best")
                tmp, file_path = download(url, quality)
                try:
                    size = file_path.stat().st_size
                    safe_name = re.sub(r'[\\/:*?"<>|]+', "_", file_path.name) or "video.mp4"
                    self.send_response(200)
                    self.send_cors()
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(size))
                    self.send_header("Content-Disposition",
                                     "attachment; filename*=UTF-8''" + urllib.parse.quote(safe_name))
                    self.end_headers()
                    with open(file_path, "rb") as fh:
                        while True:
                            chunk = fh.read(1024 * 64)
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                        self.wfile.flush()
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
            else:
                self.send_json({"error": "Not found"}, 404)
        except subprocess.TimeoutExpired:
            self.send_json({"error": "It took too long. The video may be large or the platform is slow. Please try again."}, 504)
        except RuntimeError as exc:
            self.send_json({"error": str(exc)}, 502)
        except Exception as exc:  # keep the prototype honest, never crash silently
            self.send_json({"error": f"Error: {exc}"}, 500)


if __name__ == "__main__":
    print(f"Video Downloader backend: port {PORT}")
    print("Band karne ke liye Ctrl+C dabao.")
    ThreadingHTTPServer((os.environ.get("HOST", "0.0.0.0"), PORT), Handler).serve_forever()
