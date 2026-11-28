"""End card — like / share / subscribe ka cinematic outro.

TTS fail ho to silent card banta hai (offline fallback).
"""
import hashlib
import json
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import voice
from .utils import log, run

TITLES = {
    "en": ("Like. Share. Subscribe.", "Thanks for watching — {tag}"),
    "hi": ("लाइक करें, शेयर करें, और सब्सक्राइब करें।", "देखने के लिए धन्यवाद — {tag}"),
}

CAPS = {
    "en": "LIKE     SHARE     SUBSCRIBE",
    "hi": "लाइक     शेयर     सब्सक्राइब",
}
TOP = {"en": "THANKS FOR WATCHING", "hi": "देखने के लिए धन्यवाद"}
LABELS = {
    "en": ("LIKE", "SHARE", "SUBSCRIBE"),
    "hi": ("लाइक", "शेयर", "सब्सक्राइब"),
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


def _rgb(hexv, fallback):
    try:
        s = str(hexv).lstrip("#")
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return fallback


def script(cfg):
    lang = "hi" if cfg["language"].startswith("hi") else "en"
    main, sub = TITLES[lang]
    tag = (cfg.get("channel_tag") or cfg.get("name") or "CHANNEL").strip()
    return main + " " + sub.format(tag=tag), lang


def _heart(d, cx, cy, r, color, width):
    pts = [
        (cx, cy + r * 0.75),
        (cx - r, cy - r * 0.15),
        (cx - r * 0.55, cy - r),
        (cx, cy - r * 0.45),
        (cx + r * 0.55, cy - r),
        (cx + r, cy - r * 0.15),
    ]
    d.polygon(pts, fill=color)


def _share(d, cx, cy, r, color, width):
    p1 = (cx - r * 0.85, cy + r * 0.10)
    p2 = (cx + r * 0.65, cy - r * 0.65)
    p3 = (cx + r * 0.65, cy + r * 0.75)
    d.line([p1, p2, p3], fill=color, width=width)
    for x, y in (p1, p2, p3):
        d.ellipse([x - r * 0.30, y - r * 0.30, x + r * 0.30, y + r * 0.30], fill=color)


def _bell(d, cx, cy, r, color, width):
    d.ellipse(
        [cx - r * 0.60, cy - r * 0.75, cx + r * 0.60, cy + r * 0.35],
        outline=color, width=width,
    )
    d.rectangle(
        [cx - r * 0.68, cy + r * 0.28, cx + r * 0.68, cy + r * 0.42], fill=color
    )
    d.ellipse(
        [cx - r * 0.16, cy + r * 0.48, cx + r * 0.16, cy + r * 0.70], fill=color
    )


def make(cfg, out, w, h, bg=None):
    """Cinematic end-card PNG. bg = pichhle scene ki image (blur + dark)."""
    lang = "hi" if cfg["language"].startswith("hi") else "en"
    colors = cfg.get("colors") or ["#0a1428", "#123055", "#f0a500"]
    accent = _rgb(cfg.get("thumbnail_accent", colors[-1]), (240, 165, 0))
    top_c = _rgb(colors[0], (10, 20, 40))
    bot_c = _rgb(colors[1], (18, 48, 85))

    im = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    if bg and os.path.exists(bg):
        try:
            base = Image.open(bg).convert("RGB").resize((w, h))
            base = base.filter(ImageFilter.GaussianBlur(radius=max(2, int(h * 0.012))))
            im = base.convert("RGBA")
        except Exception:
            pass

    d = ImageDraw.Draw(im, "RGBA")
    if not (bg and os.path.exists(bg)):
        for y in range(h):
            k = y / max(1, h - 1)
            d.line([(0, y), (w, y)], fill=tuple(
                int(top_c[i] * (1 - k) + bot_c[i] * k) for i in range(3)
            ) + (255,))

    d.rectangle([0, 0, w, h], fill=(3, 6, 14, 168))
    for k in range(6):
        r = int(h * (0.46 - k * 0.055))
        d.ellipse(
            [w / 2 - r, h * 0.47 - r * 0.62, w / 2 + r, h * 0.47 + r * 0.62],
            fill=(*accent, 7 + k * 4),
        )

    ftop = _font(int(h * 0.027), lang == "hi")
    t = TOP[lang]
    d.text(((w - d.textlength(t, font=ftop)) / 2, h * 0.165), t,
           font=ftop, fill=(255, 255, 255, 175))

    cap = CAPS[lang]
    f1 = _font(int(h * 0.069), lang == "hi")
    y1 = int(h * 0.225)
    d.text(((w - d.textlength(cap, font=f1)) / 2, y1), cap,
           font=f1, fill=(255, 255, 255, 250))
    tw = d.textlength(cap, font=f1)
    d.rounded_rectangle(
        [w / 2 - tw / 2, y1 + int(h * 0.085), w / 2 + tw / 2,
         y1 + int(h * 0.092)],
        radius=int(h * 0.004), fill=(*accent, 230),
    )

    cw, ch, gap = int(w * 0.225), int(h * 0.195), int(w * 0.032)
    total = 3 * cw + 2 * gap
    x0, y0 = (w - total) / 2, int(h * 0.44)
    flab = _font(int(h * 0.033), lang == "hi")
    icons = (_heart, _share, _bell)
    icon_colors = ((255, 92, 110, 255), (92, 220, 160, 255), (*accent, 255))

    for i, (lab, draw_icon, icol) in enumerate(zip(LABELS[lang], icons, icon_colors)):
        x = x0 + i * (cw + gap)
        dy = int(h * 0.012) if i == 1 else 0
        box = [x, y0 + dy, x + cw, y0 + dy + ch]
        highlight = i == 2
        d.rounded_rectangle(
            box, radius=int(h * 0.026),
            fill=(*accent, 240) if highlight else (10, 16, 30, 205),
            outline=(*accent, 255) if highlight else (*accent, 135),
            width=max(2, int(h * 0.004)),
        )
        cx = x + cw / 2
        cy = box[1] + int(ch * 0.36)
        draw_icon(
            d, cx, cy, int(h * 0.033),
            (18, 20, 26, 255) if highlight else icol,
            max(2, int(h * 0.005)),
        )
        lw = d.textlength(lab, font=flab)
        d.text(
            (cx - lw / 2, box[1] + int(ch * 0.66)), lab, font=flab,
            fill=(18, 20, 26, 255) if highlight else (255, 255, 255, 245),
        )

    tag = (cfg.get("channel_tag") or cfg.get("name") or "CHANNEL").strip()
    f2 = _font(int(h * 0.036), lang == "hi")
    pw = min(w * 0.72, d.textlength(tag, font=f2) + w * 0.09)
    py = int(h * 0.755)
    d.rounded_rectangle(
        [w / 2 - pw / 2, py, w / 2 + pw / 2, py + int(h * 0.062)],
        radius=int(h * 0.018), fill=(*accent, 235),
    )
    d.text(
        (w / 2 - d.textlength(tag, font=f2) / 2, py + int(h * 0.008)),
        tag, font=f2, fill=(16, 18, 24, 255),
    )
    small = "AUR KAHANIYAN JALD" if lang == "hi" else "MORE STORIES AHEAD"
    f3 = _font(int(h * 0.022), lang == "hi")
    d.text(
        ((w - d.textlength(small, font=f3)) / 2, h * 0.845), small,
        font=f3, fill=(255, 255, 255, 150),
    )

    im.convert("RGB").save(out)
    return out


def prepare(cfg, work, fast=False, bg=None):
    """Returns dict: audio path, duration, caption words, card PNG."""
    text, lang = script(cfg)
    w, h = (1280, 720) if fast else (1920, 1080)
    image = make(cfg, os.path.join(work, "outro.png"), w, h, bg=bg)

    key = hashlib.md5(
        f"{cfg['voice']}|{cfg.get('voice_rate')}|{text}".encode("utf-8")
    ).hexdigest()[:10]
    mp3 = os.path.join(work, f"outro_{key}.mp3")
    meta = os.path.join(work, f"outro_{key}.json")

    if os.path.exists(mp3) and os.path.exists(meta) and os.path.getsize(mp3) > 1000:
        try:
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
        fallback = ["Like", "Share", "Subscribe"] if lang == "en" else [
            "लाइक", "शेयर", "सब्सक्राइब"
        ]
        words = [[0.4 + i * 0.9, 0.8, wd] for i, wd in enumerate(fallback)]
        log(f"outro fallback (silent): {type(e).__name__}")

    dur = max(4.0, dur + 0.6)
    with open(meta, "w", encoding="utf-8") as f:
        json.dump({"text": text, "duration": dur, "words": words}, f, ensure_ascii=False)
    return {"path": mp3, "duration": dur, "words": words, "image": image, "text": text}
