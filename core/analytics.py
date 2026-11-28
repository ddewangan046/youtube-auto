"""Analytics + self-learning — data se strategy (code khud nahi badalta).

YouTube statistics ko data/analytics.json me save karta hai, phir high-view
topics ke words se data/strategy.json banata hai. trends.py isko padh ke
keywords boost karta hai.
"""
import json
import os
import re
import time

from . import config, state
from .utils import log

ROOT = state.OUTPUT.parent
DATA = ROOT / "data"
STOP = set(
    "the a an and or of to in on for with is are was were why how what who "
    "that this it its his her their into after before from at by as be been "
    "you your they them he she we our i story true video documentary".
    split()
)


def _jobs():
    out = []
    for p in state.jobs_dir().iterdir():
        if not p.is_dir():
            continue
        fp = p / "job.json"
        if not fp.exists():
            continue
        try:
            with open(fp, encoding="utf-8") as f:
                j = json.load(f)
        except Exception:
            continue
        vid = ((j.get("stage_data") or {}).get("upload") or {}).get("video_id")
        if vid:
            out.append((j["channel"], vid, (j.get("meta") or {}).get("title", "")))
    return out


def collect():
    from . import upload

    jobs = _jobs()
    by_ch = {}
    for ch, vid, title in jobs:
        by_ch.setdefault(ch, []).append((vid, title))

    out = {}
    for ch, items in by_ch.items():
        try:
            cfg = config.load(ch)
            stats = upload.stats(cfg, [v for v, _ in items])
            for vid, title in items:
                s = stats.get(vid, {})
                out[vid] = {
                    "channel": ch,
                    "title": title or s.get("title"),
                    "views": s.get("views", 0),
                    "likes": s.get("likes", 0),
                    "comments": s.get("comments", 0),
                    "privacy": s.get("privacy"),
                }
        except Exception as e:
            log(f"analytics fail ({ch}): {type(e).__name__}: {e}")

    DATA.mkdir(exist_ok=True)
    path = DATA / "analytics.json"
    hist = {}
    if path.exists():
        try:
            with open(path, encoding="utf-8") as f:
                hist = json.load(f)
        except Exception:
            hist = {}
    hist.update(out)

    payload = {
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "videos": hist,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    log(f"analytics save: {len(hist)} videos -> {path}")
    return payload


def learn():
    """High-performer titles se keywords nikalo (sirf data change)."""
    path = DATA / "analytics.json"
    if not path.exists():
        raise SystemExit("Pehle analytics collect karo: python run.py --analytics")
    with open(path, encoding="utf-8") as f:
        vids = json.load(f).get("videos", {})

    rows = list(vids.values())
    if len(rows) < 3:
        raise SystemExit("Self-learning ke liye kam se kam 3 uploaded videos chahiye.")

    views = sorted(r.get("views", 0) for r in rows)
    median = views[len(views) // 2] or 1
    top = [r for r in rows if r.get("views", 0) > median]
    if not top:
        top = rows[: max(2, len(rows) // 3)]

    scores = {}
    for r in top:
        weight = 1 + min(5.0, r.get("views", 0) / max(1, median))
        words = re.findall(r"[A-Za-z\u0900-\u097F]{4,}", (r.get("title") or "").lower())
        for w in words:
            if w in STOP:
                continue
            scores[w] = scores.get(w, 0) + weight

    best = [w for w, _ in sorted(scores.items(), key=lambda x: -x[1])[:25]]
    strategy = {
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "based_on_videos": len(top),
        "boost_keywords": best,
        "note": "Auto-learned from views. Code change nahi — sirf data.",
    }
    DATA.mkdir(exist_ok=True)
    sp = DATA / "strategy.json"
    with open(sp, "w", encoding="utf-8") as f:
        json.dump(strategy, f, ensure_ascii=False, indent=2)
    print(f"Strategy update: {sp}")
    print("Boost keywords:", ", ".join(best))
    return strategy
