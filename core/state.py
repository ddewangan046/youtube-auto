"""Job state machine — har video ka job.json, resume + cleanup ke saath."""
import json
import os
import shutil
import time
from pathlib import Path

from .utils import ensure_dir, log

STAGES = [
    "trend", "script", "factcheck", "voice", "visuals", "music",
    "sfx", "outro", "edit", "thumb", "seo", "qc", "approve", "upload",
]

OUTPUT = Path(__file__).resolve().parent.parent / "output"


def jobs_dir():
    return ensure_dir(str(OUTPUT))


def job_path(job_id):
    return os.path.join(str(OUTPUT), job_id, "job.json")


def new_job(channel, topic_slug):
    date = time.strftime("%Y%m%d")
    jid = f"{channel}-{date}-{topic_slug[:40]}"
    ensure_dir(os.path.join(str(OUTPUT), jid))
    job = {
        "id": jid,
        "channel": channel,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "topic": None,
        "stages": {s: "pending" for s in STAGES},
        "stage_data": {},
        "files": {},
        "meta": {},
        "errors": [],
    }
    save(job)
    return job


def save(job):
    p = job_path(job["id"])
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def load(job_id):
    p = job_path(job_id)
    if not os.path.exists(p):
        raise SystemExit(f"Job nahi mila: {job_id}")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def list_jobs():
    out = []
    if OUTPUT.exists():
        for d in sorted(OUTPUT.iterdir()):
            p = d / "job.json"
            if p.exists():
                try:
                    out.append(json.loads(p.read_text(encoding="utf-8")))
                except Exception:
                    log(f"corrupt job: {p}")
    return out


def set_stage(job, stage, status, **extra):
    if stage not in STAGES:
        raise ValueError(f"unknown stage: {stage}")
    job["stages"][stage] = status
    if extra:
        job.setdefault("stage_data", {}).setdefault(stage, {}).update(extra)
    save(job)
    return job


def next_pending(job):
    for s in STAGES:
        if job["stages"].get(s) in ("pending", "failed"):
            return s
    return None


def cleanup_assets(job, keep=("final.mp4", "thumb.jpg", "job.json", "script.json", "subs.ass")):
    """Publish ke baad bhaari temporary files delete karta hai."""
    d = os.path.join(str(OUTPUT), job["id"])
    if not os.path.isdir(d):
        return 0
    freed = 0
    for name in os.listdir(d):
        if name in keep:
            continue
        p = os.path.join(d, name)
        try:
            if os.path.isdir(p):
                for root, _dirs, files in os.walk(p):
                    for f in files:
                        freed += os.path.getsize(os.path.join(root, f))
                shutil.rmtree(p)
            else:
                freed += os.path.getsize(p)
                os.remove(p)
        except Exception as e:
            log(f"cleanup skip {name}: {e}")
    return freed


def acquire_lock(name="run", max_age_hours=6):
    ensure_dir(str(OUTPUT))
    lock = os.path.join(str(OUTPUT), f".{name}.lock")
    if os.path.exists(lock):
        age = time.time() - os.path.getmtime(lock)
        if age < max_age_hours * 3600:
            raise SystemExit(
                f"Ek run pehle se chal raha hai (lock: {lock}). "
                f"{int(age/60)} min purana. Delete karke dobara try karo."
            )
    with open(lock, "w") as f:
        f.write(str(os.getpid()))
    return lock


def release_lock(lock):
    try:
        os.remove(lock)
    except Exception:
        pass
