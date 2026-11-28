"""End card — like / share / subscribe ke saath chhota spoken outro.

TTS fail ho to silent 4s card banta hai (offline fallback).
"""
import hashlib
import os

from PIL import Image, ImageDraw, ImageFont

from . import voice
from .utils import log, run

TITLES = {
    "en": ("Like. Share. Subscribe.", "Thanks for watching — {tag}"),
    "hi": ("लाइक करें, शेयर करें, और सब्सक्राइब करें।", "देखने के लिए धन्यवाद — {tag}"),
}

CAPS = {
    "en": "LIKE   •   SHARE   •   SUBSCRIBE",
    "hi": "लाइक   •   शेयर   •   सब्सक्राइब",
}


def _font(size, hindi=False):
    cands = (
        [
            "/system/fonts/NotoSansDevanagari-VF.ttf",
            "/system/fonts/NotoSerifDevanagari-VF.ttf",
            "/system/fonts/DroidSans-Bold.ttf",
        ]
        if hindi
        else [
            "/system/fonts/DroidSans-Bold.ttf",
            "/system/fonts/Roboto-Bold.ttf",
        ]
    )
    for c in cands:
        try:
            return ImageFont.truetype(c, size)
        except Exception:
            pass
    return ImageFont.load_default()


def script(cfg):
    lang = "hi" if cfg["language"].startswith("hi") else "en"
    main, sub = TITLES[lang]
    tag = (cfg.get("channel_tag") or cfg.get("name") or "CHANNEL").strip()
    return main + " " + sub.format(tag=tag), lang


def make(cfg, out, w, h):
    """End-card PNG (full frame)."""
    lang = "hi" if cfg["language"].startswith("hi") else "en"
    accent = cfg.get("thumbnail_accent", "#f0a500")
    c0 = cfg.get("colors", ["#0a1428", "#123055", accent])[0]
    c1 = cfg.get("colors", ["#0a1428", "#123055", accent])[1]

    def rgb(hexv, fallback):
        try:
            s = hexv.lstrip("#")
            return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
        except Exception:
            return fallback

    top, bot = rgb(c0, (10, 20, 40)), rgb(c1, (18, 48, 85))
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        k = y / max(1, h - 1)
        row = tuple(int(top[i] * (1 - k) + bot[i] * k) for i in range(3))
        for x in range(w):
            px[x, y] = row

    d = ImageDraw.Draw(im, "RGBA")
    ac = rgb(accent, (240, 165, 0))
    d.ellipse(
        [w * 0.30, h * 0.08, w * 0.70, h * 0.60],
        fill=(*ac, 22), outline=(*ac, 40), width=int(h * 0.006),
    )

    cap = CAPS[lang]
    f1 = _font(int(h * 0.075), hindi=lang == "hi")
    f2 = _font(int(h * 0.040), hindi=lang == "hi")
    y1 = int(h * 0.38)
    tw = d.textlength(cap, font=f1)
    d.text(((w - tw) / 2, y1), cap, font=f1, fill=(255, 255, 255, 245))

    tag = (cfg.get("channel_tag") or cfg.get("name") or "CHANNEL").strip()
    sub = (
        f"धन्यवाद — {tag}" if lang == "hi" else f"Thanks for watching — {tag}"
    )
    tw2 = d.textlength(sub, font=f2)
    d.text(((w - tw2) / 2, y1 + int(h * 0.12)), sub, font=f2, fill=(*ac, 255))

    bw = int(w * 0.16)
    d.rounded_rectangle(
        [w / 2 - bw / 2, h * 0.75, w / 2 + bw / 2, h * 0.81],
        radius=int(h * 0.02), fill=(*ac, 235),
    )
    d.text(
        (w / 2 - d.textlength("▶", font=f2) / 2, h * 0.76),
        "▶", font=f2, fill=(20, 20, 20, 255),
    )
    im.convert("RGBA").save(out)
    return out


def prepare(cfg, work, fast=False):
    """Returns dict: audio path, duration, caption words, card PNG."""
    text, lang = script(cfg)
    w, h = (1280, 720) if fast else (1920, 1080)
    image = make(cfg, os.path.join(work, "outro.png"), w, h)

    key = hashlib.md5(
        f"{cfg['voice']}|{cfg.get('voice_rate')}|{text}".encode("utf-8")
    ).hexdigest()[:10]
    mp3 = os.path.join(work, f"outro_{key}.mp3")
    meta = os.path.join(work, f"outro_{key}.json")

    if os.path.exists(mp3) and os.path.exists(meta) and os.path.getsize(mp3) > 1000:
        try:
            import json
            with open(meta, encoding="utf-8") as f:
                m = json.load(f)
            if m.get("text") == text:
                return {
                    "path": mp3, "duration": m["duration"],
                    "words": m["words"], "image": image, "text": text,
                }
        except Exception:
            pass

    try:
        raw, dur = voice.speak(text, cfg, mp3)
        words = [[off / 1e7, dd / 1e7, wd] for off, dd, wd in raw]
        log(f"outro voice: {dur:.1f}s")
    except Exception as e:
        dur = 4.0
        mp3 = os.path.join(work, "outro_silent.m4a")
        run([
            "ffmpeg", "-y", "-f", "lavfi", "-i",
            "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-t", f"{dur:.1f}", "-c:a", "aac", "-b:a", "128k", mp3,
        ])
        words = [[0.4, 0.8, x] for x in (
            ["Like", "Share", "Subscribe"] if lang == "en"
            else ["लाइक", "शेयर", "सब्सक्राइब"]
        )]
        log(f"outro fallback (silent): {type(e).__name__}")

    dur = max(3.0, dur + 0.6)
    import json
    with open(os.path.join(work, f"outro_{key}.json"), "w", encoding="utf-8") as f:
        json.dump({"text": text, "duration": dur, "words": words}, f, ensure_ascii=False)
    return {"path": mp3, "duration": dur, "words": words, "image": image, "text": text}
