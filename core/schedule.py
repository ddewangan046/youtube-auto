"""Daily auto runner — ek command me trend → script → video → QC → approval request.

Upload kabhi apne aap nahi hota: approval (CLI ya Telegram) ke baad hi.
"""
import json
import os
import time

from . import config, factcheck, seo, state, trends
from .utils import log, slugify


def run_once(channel="usa", topic=None, fast=False, notify=True, max_scenes=None):
    from run import build_video
    from . import script as scriptmod

    cfg = config.load(channel)
    log(f"auto run: {cfg['name']}")

    if topic:
        chosen = topic.strip()
        ranked = []
    else:
        ranked = trends.pick(cfg, n=5)
        if not ranked:
            raise SystemExit("Koi trending topic nahi mila. --topic do.")
        chosen = ranked[0]["item"]["title"]
        log(f"topic: {chosen}  (score {ranked[0]['score']:.0f})")

    job = state.new_job(channel, slugify(chosen))
    job["topic"] = chosen
    state.set_stage(
        job, "trend", "done",
        ranked=[{"title": r["item"]["title"], "score": round(r["score"], 1)} for r in ranked],
    )

    sc = scriptmod.generate(cfg, chosen)
    state.set_stage(job, "script", "done", source=sc.get("source"))

    work = os.path.join(str(state.OUTPUT), job["id"])
    with open(os.path.join(work, "script.json"), "w", encoding="utf-8") as f:
        json.dump(sc, f, ensure_ascii=False, indent=2)

    fc = factcheck.check(cfg, sc)
    state.set_stage(job, "factcheck", "review" if fc["flags"] else "done", **fc)
    for f in fc["flags"]:
        log(f"factcheck: {f}")

    job["meta"] = {
        "title": sc["title"],
        "thumbnail_text": sc["thumbnail_text"],
        "scene_count": len(sc["scenes"]),
        "source": sc.get("source"),
    }
    state.save(job)

    build_video(cfg, sc, job, fast=fast, max_scenes=max_scenes)

    if notify:
        try:
            from . import telegram

            if telegram.configured():
                telegram.request_approval(cfg, job)
        except Exception as e:
            log(f"telegram notify fail: {type(e).__name__}: {e}")

    log(f"ready: {job['id']}  ->  python run.py --approve {job['id']}")
    return job


def loop(channels=("usa",), hours=24, fast=False):
    """Phone par chalao: har X ghante baad ek video."""
    log(f"daemon shuru: {','.join(channels)} | har {hours}h")
    while True:
        for ch in channels:
            try:
                run_once(ch, fast=fast)
            except Exception as e:
                log(f"daemon error ({ch}): {type(e).__name__}: {e}")
        log(f"next run {hours}h baad...")
        time.sleep(hours * 3600)
