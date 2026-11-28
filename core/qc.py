"""QC — technical quality gates for a rendered video.

Checks: duration, resolution, fps, loudness (LUFS/true peak), black frames,
silence, subtitle file, thumbnail presence.
"""
import json
import os
import re
import subprocess

from .utils import run


def _ff_capture(cmd):
    """ffmpeg/ffprobe logs stderr me dete hain — dono capture karo."""
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed:\n{p.stdout[-2000:]}")
    return p.stdout


def _probe(path):
    out = _ff_capture(
        [
            "ffprobe", "-v", "error", "-print_format", "json",
            "-show_format", "-show_streams", path,
        ]
    )
    return json.loads(out)


def _loudness(path):
    out = _ff_capture(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", path,
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
            "-f", "null", "-",
        ]
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", out, re.S)
    if not m:
        return {}
    try:
        d = json.loads(m.group(0))
    except Exception:
        return {}
    return {
        "lufs": float(d.get("input_i", 0)),
        "true_peak": float(d.get("input_tp", 0)),
        "lra": float(d.get("input_lra", 0)),
    }


def _black(path, min_dur=1.0):
    out = _ff_capture(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", path,
            "-vf", f"blackdetect=d={min_dur}:pix_th=0.10", "-an", "-f", "null", "-",
        ]
    )
    segs = []
    for m in re.finditer(r"black_start:([\d.]+) black_end:([\d.]+)", out):
        segs.append((float(m.group(1)), float(m.group(2))))
    return segs


def _silence(path, min_dur=2.0):
    out = _ff_capture(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", path,
            "-af", f"silencedetect=noise=-45dB:d={min_dur}", "-vn", "-f", "null", "-",
        ]
    )
    return len(re.findall(r"silence_start:", out))


def check(video, thumb=None, subs=None, target=(5.0, 8.0)):
    issues, warns = [], []

    if not os.path.exists(video):
        return {"pass": False, "issues": ["video file nahi mila"], "warns": []}

    info = _probe(video)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), {})
    dur = float(info["format"].get("duration") or 0)
    w, h = v.get("width") or 0, v.get("height") or 0
    fps = v.get("r_frame_rate", "0/1")
    size_mb = os.path.getsize(video) / 1e6

    lo, hi = target
    if dur < lo * 60:
        issues.append(f"video chhota hai: {dur / 60:.1f} min (min {lo:.0f} min)")
    elif dur > hi * 60:
        warns.append(f"video lamba hai: {dur / 60:.1f} min (max {hi:.0f} min)")

    if w < 1280 or h < 720:
        issues.append(f"resolution kam hai: {w}x{h}")
    if not a:
        issues.append("audio stream nahi hai")

    loud = _loudness(video)
    lufs = loud.get("lufs")
    tp = loud.get("true_peak")
    if lufs is not None:
        if lufs < -19 or lufs > -12:
            warns.append(f"loudness off: {lufs:.1f} LUFS (target -16)")
        if tp is not None and tp > -0.8:
            warns.append(f"true peak zyada: {tp:.1f} dBTP")

    blacks = [s for s in _black(video) if s[1] - s[0] > 1.2]
    if blacks:
        warns.append(f"{len(blacks)} black segment (sabse lamba {max(b[1] - b[0] for b in blacks):.1f}s)")

    sil = _silence(video)
    if sil:
        warns.append(f"{sil} silence gap (>2s)")

    if subs:
        if not os.path.exists(subs):
            warns.append("subtitle file nahi mili")
        else:
            with open(subs, encoding="utf-8") as f:
                n = f.read().count("Dialogue:")
            if n < 20:
                warns.append(f"subtitles kam hain: {n} lines")

    if thumb:
        if not os.path.exists(thumb):
            issues.append("thumbnail nahi mili")
        else:
            from PIL import Image
            tw, th = Image.open(thumb).size
            if tw < 1200 or th < 675:
                warns.append(f"thumbnail chhoti hai: {tw}x{th}")

    return {
        "pass": not issues,
        "issues": issues,
        "warns": warns,
        "stats": {
            "duration_sec": round(dur, 1),
            "minutes": round(dur / 60, 2),
            "size_mb": round(size_mb, 1),
            "resolution": f"{w}x{h}",
            "fps": fps,
            "lufs": lufs,
            "true_peak": tp,
            "black_segments": len(blacks),
            "silence_gaps": sil,
        },
    }


def report(res):
    lines = []
    ok = res.get("pass")
    lines.append(("PASS" if ok else "FAIL") + " — technical QC")
    s = res.get("stats") or {}
    if s:
        lines.append(
            f"  {s['minutes']} min | {s['resolution']} @ {s['fps']} | "
            f"{s['size_mb']} MB | {s['lufs']} LUFS | {s['true_peak']} dBTP"
        )
    for i in res.get("issues") or []:
        lines.append("  ✗ " + i)
    for w in res.get("warns") or []:
        lines.append("  ! " + w)
    return "\n".join(lines)
