"""Channel config loader (JSON, no extra dependency)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(channel):
    path = ROOT / "config" / f"{channel}.json"
    if not path.exists():
        raise SystemExit(f"Config nahi mila: {path}")
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["channel"] = channel
    cfg.setdefault("target_minutes", 6)
    cfg.setdefault("privacy", "private")
    cfg.setdefault("category_id", "27")
    cfg.setdefault("language", "en-US")
    cfg.setdefault("voice_rate", "+0%")
    cfg.setdefault("voice_pitch", "+0Hz")
    cfg.setdefault("font_dir", str(ROOT / "assets" / "fonts"))
    cfg.setdefault("music", str(ROOT / "assets" / "music"))
    cfg.setdefault("colors", ["#0a1428", "#123055", "#f0a500"])
    cfg.setdefault("thumbnail_accent", "#f0a500")
    cfg.setdefault("channel_tag", "")
    cfg.setdefault("visuals_per_scene", 4)
    cfg.setdefault("logo", True)
    cfg.setdefault("outro", True)
    cfg.setdefault("sfx", True)
    cfg["root"] = str(ROOT)
    return cfg


def all_channels():
    return sorted(p.stem for p in (ROOT / "config").glob("*.json"))
