"""Reject ke baad data-driven sudhaar — code nahi, sirf rendering parameters.

Har cycle me: zyada visuals, logo/outro ON, aur (note me 'slow' ho to) thoda slow voice.
Baad me naya video dobara Telegram approval ke liye bheja jata hai.
"""
import json
import os
import re

from . import config, state
from .utils import log


def _slower(rate, step=2):
    m = re.match(r"([+-]?\d+)%", str(rate or "+0%"))
    if not m:
        return "-4%"
    v = int(m.group(1)) - step
    return f"{max(-20, v)}%"


def _wants_slow(note):
    n = (note or "").lower()
    return any(x in n for x in ("slow", "aahista", "dhire", "voice", "tej", "fast"))


def rebuild(jid, fast=True, note="", notify=True):
    """Rejected job ko improve karke dobara render + approval bhejo."""
    job = state.load(jid)
    cfg = config.load(job["channel"])
    work = os.path.join(str(state.OUTPUT), jid)
    with open(os.path.join(work, "script.json"), encoding="utf-8") as f:
        sc = json.load(f)

    old = ((job.get("stage_data") or {}).get("improve") or {})
    cycle = int(old.get("cycle", 0)) + 1
    before = int(old.get("visuals_per_scene") or cfg.get("visuals_per_scene", 2))
    cfg["visuals_per_scene"] = min(4, before + 1)
    cfg["logo"] = True
    cfg["outro"] = True
    if old.get("voice_rate"):
        cfg["voice_rate"] = old["voice_rate"]
    if _wants_slow(note):
        cfg["voice_rate"] = _slower(cfg.get("voice_rate", "+0%"))

    info = {
        "cycle": cycle,
        "reason": note or (old.get("reason") or "rejected"),
        "visuals_per_scene": cfg["visuals_per_scene"],
        "voice_rate": cfg.get("voice_rate"),
        "logo": True,
        "outro": True,
    }
    job.setdefault("stage_data", {}).setdefault("improve", {}).update(info)
    state.set_stage(job, "approve", "rebuilding", note=note, cycle=cycle)
    if job["stages"].get("upload") == "done":
        state.set_stage(job, "upload", "pending")

    log(
        f"improve cycle {cycle}: visuals {before}->{cfg['visuals_per_scene']}, "
        f"rate {cfg.get('voice_rate')}, logo+outro ON"
    )

    from run import build_video

    build_video(cfg, sc, job, fast=fast)

    state.set_stage(job, "approve", "pending", improved=True, cycle=cycle)
    log(f"improve done: {jid} -> dobara approval ke liye ready")

    if notify:
        try:
            from . import telegram

            if telegram.configured():
                telegram.request_approval(cfg, job)
        except Exception as e:
            log(f"improve notify fail: {type(e).__name__}: {e}")
    return job
