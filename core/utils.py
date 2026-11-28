"""Chhote helper functions: logging, env, ffmpeg/ffprobe wrappers, slug."""
import os
import re
import subprocess
import unicodedata
from pathlib import Path


def log(msg):
    print(f"[yta] {msg}", flush=True)


def load_dotenv(path=None):
    """Bina kisi extra package ke .env load karta hai (setdefault)."""
    path = path or str(Path(__file__).resolve().parent.parent / ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            os.environ.setdefault(key, val)


def run(cmd, cwd=None, capture=False):
    """Run a command. Returns stdout when capture=True."""
    log("$ " + " ".join(str(c) for c in cmd))
    if capture:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
        if p.returncode != 0:
            raise RuntimeError(f"{cmd[0]} failed:\n{p.stderr[-3000:]}")
        return p.stdout
    p = subprocess.run(cmd, cwd=cwd)
    if p.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed with exit code {p.returncode}")
    return ""


def ffprobe_duration(path):
    out = run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=nw=1:nk=1",
            str(path),
        ],
        capture=True,
    )
    try:
        return float(out.strip())
    except ValueError:
        return 0.0


def slugify(text, maxlen=60):
    text = unicodedata.normalize("NFKD", str(text))
    text = text.encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:maxlen] or "video"


def ensure_dir(path):
    os.makedirs(path, exist_ok=True)
    return path


def has_filter(name):
    """Check if local ffmpeg build has a filter (e.g. 'subtitles')."""
    try:
        out = run(["ffmpeg", "-hide_banner", "-filters"], capture=True)
        return re.search(rf"\s{re.escape(name)}\s", out) is not None
    except Exception:
        return False


def require_tools():
    from shutil import which

    missing = [t for t in ("ffmpeg", "ffprobe") if not which(t)]
    if missing:
        raise SystemExit(
            "Ye tools nahi mile: "
            + ", ".join(missing)
            + "\nTermux me chalao: pkg install ffmpeg"
        )
