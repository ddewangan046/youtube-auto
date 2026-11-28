"""Shorts — 16:9 video ka 9:16 reframe (blurred background + centered video).

Faceless channel ke liye daily short: pehle ~50s (hook + pehla scene) ka
vertical version upload kar sakte ho.
"""
import os

from .utils import ffprobe_duration, log, run


def make(video, out, seconds=50, title=None):
    total = ffprobe_duration(video)
    seconds = max(15, min(seconds, total))
    w, h = 1080, 1920
    fg_h = int(w * 9 / 16)
    y = (h - fg_h) // 2

    vf = (
        f"split[a][b];"
        f"[a]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
        f"gblur=sigma=22,eq=brightness=-0.22[bg];"
        f"[b]scale={w}:{fg_h}[fg];"
        f"[bg][fg]overlay=0:{y}:format=auto"
    )

    cmd = [
        "ffmpeg", "-y", "-t", f"{seconds:.2f}", "-i", video,
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart", out,
    ]
    log(f"short ban raha hai: {seconds:.0f}s -> 1080x1920")
    run(cmd)
    return out
