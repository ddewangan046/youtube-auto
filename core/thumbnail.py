"""Thumbnail — video frame + dark gradient + bold text."""
import os

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

from .utils import run


def _font(cfg, size):
    cands = []
    fd = cfg.get("font_dir")
    if fd and os.path.isdir(fd):
        for f in sorted(os.listdir(fd)):
            if f.lower().endswith((".ttf", ".otf")):
                cands.append(os.path.join(fd, f))
    if cfg["language"].startswith("hi"):
        cands += ["/system/fonts/NotoSansDevanagari-VF.ttf"]
    cands += [
        "/system/fonts/DroidSans-Bold.ttf",
        "/system/fonts/NotoSans-Bold.ttf",
        "/system/fonts/Roboto-Bold.ttf",
    ]
    for c in cands:
        try:
            return ImageFont.truetype(c, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _wrap(draw, text, font, max_w):
    lines, cur = [], ""
    for word in text.split():
        test = (cur + " " + word).strip()
        if draw.textlength(test, font=font) <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def make(video, text, cfg, out):
    frame = os.path.join(os.path.dirname(out), "_frame.jpg")
    run(["ffmpeg", "-y", "-ss", "1", "-i", video, "-frames:v", "1", "-update", "1", "-q:v", "2", frame])

    img = Image.open(frame).convert("RGB").resize((1280, 720))
    img = ImageEnhance.Brightness(img).enhance(0.55)
    img = ImageEnhance.Contrast(img).enhance(1.15)

    grad = Image.new("L", (1280, 720), 0)
    gd = ImageDraw.Draw(grad)
    for y in range(720):
        gd.line([(0, y), (1280, y)], fill=int(205 * (y / 720) ** 1.6))
    black = Image.new("RGB", (1280, 720), (0, 0, 0))
    img = Image.composite(black, img, grad)

    d = ImageDraw.Draw(img)
    accent = cfg.get("thumbnail_accent", "#f0a500")
    d.rectangle([0, 0, 1280, 14], fill=accent)

    font = _font(cfg, 120)
    lines = _wrap(d, text, font, 1120)[:3]
    y = 680 - len(lines) * 140
    for line in lines:
        d.text(
            (640, y), line, font=font, fill="white", anchor="ma",
            stroke_width=8, stroke_fill="black",
        )
        y += 140

    tag = cfg.get("channel_tag") or ""
    if tag:
        sf = _font(cfg, 34)
        d.text(
            (1250, 692), tag, font=sf, fill=accent, anchor="rs",
            stroke_width=3, stroke_fill="black",
        )

    img.save(out, quality=92)
    return out
