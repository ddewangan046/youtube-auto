"""Music — Kevin MacLeod (incompetech.com) cinematic beds, CC BY 4.0.

Downloads are cached in assets/music/. Attribution must appear in the
video description (CC BY 4.0 requirement) — see credits().
"""
import json
import os
import random

import requests

from .utils import ensure_dir, ffprobe_duration, log, run

BASE = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/"
ATTRIBUTION = (
    "Music: Kevin MacLeod (incompetech.com) — "
    "Licensed under Creative Commons: By Attribution 4.0"
)

# mood -> tracks (file names on incompetech)
CATALOG = {
    "tense": ["Dark Fog", "Interloper", "Anxiety", "Crypto"],
    "mystery": ["Ghost Story", "Dark Fog", "Crypto"],
    "epic": ["Virtutes Instrumenti", "Echoes of Time", "Long Note One"],
    "calm": ["Ossuary 5 - Rest", "Floating Cities", "Decisions"],
}
DEFAULT_MOODS = ["tense", "mystery", "epic", "calm"]


def _music_dir(cfg):
    d = cfg.get("music") or os.path.join(cfg["root"], "assets", "music")
    return ensure_dir(d)


def _local(d):
    if not os.path.isdir(d):
        return []
    return [
        os.path.join(d, f)
        for f in sorted(os.listdir(d))
        if f.lower().endswith((".mp3", ".m4a", ".wav", ".ogg"))
    ]


def _download(name, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 500_000:
        return dest
    url = BASE + requests.utils.quote(name) + ".mp3"
    log(f"music download: {name}")
    with requests.get(url, stream=True, timeout=180) as r:
        r.raise_for_status()
        tmp = dest + ".part"
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    os.replace(tmp, dest)
    return dest


def _registry(d):
    p = os.path.join(d, "CREDITS.json")
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def _save_registry(d, reg):
    with open(os.path.join(d, "CREDITS.json"), "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=2)


def _moods_for(cfg, scenes):
    """Topic ke hisaab se mood chuno (simple keyword mapping)."""
    text = " ".join(
        [cfg.get("niche_hint", ""), cfg.get("style", "")]
        + [s.get("narration", "")[:200] for s in scenes[:3]]
    ).lower()
    moods = []
    if any(k in text for k in ("dark", "crime", "war", "murder", "scam", "fraud", "disaster", "mystery", "vanished")):
        moods += ["tense", "mystery"]
    if any(k in text for k in ("rise", "empire", "journey", "discover", "build", "space", "ocean")):
        moods += ["epic"]
    return moods + DEFAULT_MOODS


def ensure(cfg, scenes=None, want=1):
    """Local tracks dhundo, warna catalog se download karo.

    Returns list of {path, title, credit}.
    """
    d = _music_dir(cfg)
    local = _local(d)
    if local:
        reg = _registry(d)
        out = []
        for p in local[:want]:
            name = os.path.splitext(os.path.basename(p))[0]
            out.append(
                {
                    "path": p,
                    "title": reg.get(os.path.basename(p), {}).get("title", name),
                    "credit": reg.get(os.path.basename(p), {}).get("credit", ""),
                }
            )
        return out

    reg = _registry(d)
    picked = []
    for mood in _moods_for(cfg, scenes or []):
        for name in CATALOG.get(mood, []):
            if any(x["title"] == name for x in picked):
                continue
            dest = os.path.join(d, name.replace("/", "_") + ".mp3")
            try:
                _download(name, dest)
                dur = ffprobe_duration(dest)
                if dur < 45:
                    os.remove(dest)
                    continue
                reg[os.path.basename(dest)] = {"title": name, "credit": ATTRIBUTION}
                picked.append({"path": dest, "title": name, "credit": ATTRIBUTION})
            except Exception as e:
                log(f"music fail '{name}': {type(e).__name__}")
            if len(picked) >= want:
                break
        if len(picked) >= want:
            break

    if picked:
        _save_registry(d, reg)
    return picked


def credits(tracks):
    """Description ke liye attribution lines."""
    seen, lines = set(), []
    for t in tracks or []:
        c = (t.get("credit") or "").strip()
        if c and c not in seen:
            seen.add(c)
            lines.append(c)
    return lines


def procedural(total, out):
    """Agar koi track na mile — halka ambient drone (ffmpeg)."""
    dur = max(30, total + 2)
    expr = (
        "0.10*sin(2*PI*55*t)*(0.7+0.3*sin(2*PI*0.05*t))"
        "+0.07*sin(2*PI*82.41*t)*(0.7+0.3*sin(2*PI*0.037*t+1.7))"
        "+0.04*sin(2*PI*110*t)"
    )
    run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"aevalsrc={expr}:s=48000:d={dur}",
            "-f", "lavfi", "-i", f"anoisesrc=color=pink:amplitude=0.03:d={dur}",
            "-filter_complex",
            "[1:a]lowpass=f=700,volume=0.5[n];"
            "[0:a][n]amix=inputs=2:normalize=0,"
            "aecho=0.8:0.7:1200|1800:0.25|0.18,"
            f"afade=t=in:st=0:d=4,afade=t=out:st={dur - 4}:d=4[a]",
            "-map", "[a]", "-c:a", "aac", "-b:a", "128k", out,
        ]
    )
    return out
