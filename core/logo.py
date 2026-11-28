"""Logo watermark (channel branding) — transparent PNG overlay.

Agar `assets/logo.png` hai to use karo, warna channel tag se text logo banao.
"""
import os

from PIL import Image, ImageDraw, ImageFont

from .utils import log


def _font(size, hindi=False):
    cands = (
        ["/system/fonts/NotoSansDevanagari-VF.ttf", "/system/fonts/DroidSans-Bold.ttf"]
        if hindi
        else ["/system/fonts/DroidSans-Bold.ttf", "/system/fonts/Roboto-Bold.ttf"]
    )
    for c in cands:
        try:
            return ImageFont.truetype(c, size)
        except Exception:
            pass
    return ImageFont.load_default()


def make(cfg, out, w, h):
    hindi = cfg["language"].startswith("hi")
    accent = cfg.get("thumbnail_accent", "#f0a500")
    logo_file = cfg.get("logo_file") or os.path.join(cfg["root"], "assets", "logo.png")

    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    if os.path.exists(logo_file):
        try:
            im = Image.open(logo_file).convert("RGBA")
            m = int(w * 0.10)
            ratio = min(m / im.width, m / im.height)
            im = im.resize((max(1, int(im.width * ratio)), max(1, int(im.height * ratio))))
            canvas.alpha_composite(im, (w - im.width - int(w * 0.035), int(h * 0.07)))
            canvas.save(out)
            log("logo: custom image")
            return out
        except Exception as e:
            log(f"logo image fail: {e}")

    tag = (cfg.get("channel_tag") or cfg.get("name") or "CHANNEL").strip()
    fs = int(h * 0.032)
    font = _font(fs, hindi)
    d = ImageDraw.Draw(canvas)
    tw = d.textlength(tag, font=font)
    pad = int(h * 0.016)
    x1 = w - int(w * 0.035)
    x0 = int(x1 - tw - pad * 2)
    y0 = int(h * 0.065)
    y1 = int(y0 + fs + pad * 1.4)

    d.rounded_rectangle([x0, y0, x1, y1], radius=int(pad), fill=(0, 0, 0, 150))
    d.rectangle([x0, y0, x0 + int(pad * 0.5), y1], fill=accent)
    d.text((x0 + pad, y0 + pad * 0.35), tag, font=font, fill=(255, 255, 255, 215))

    canvas.save(out)
    log(f"logo: {tag}")
    return out
