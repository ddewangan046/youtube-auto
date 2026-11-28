"""Telegram approval — poora video + Approve/Reject buttons.

.env:
  TELEGRAM_BOT_TOKEN=123456:AA...
  TELEGRAM_CHAT_ID=987654321

Approve -> YouTube upload. Reject -> improve + rebuild -> dobara approval.
Listener: python run.py --telegram-listen
"""
import json
import os
import threading
import time

import requests

from . import state
from .utils import load_dotenv, log, run

API = "https://api.telegram.org/bot"
MAX_VIDEO = 45_000_000


def _token():
    return os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()


def _chat():
    return os.environ.get("TELEGRAM_CHAT_ID", "").strip()


def configured():
    return bool(_token() and _chat())


def api(method, params=None, files=None, timeout=60):
    if not _token():
        raise SystemExit("TELEGRAM_BOT_TOKEN .env me nahi hai")
    url = API + _token() + "/" + method
    if files is not None:
        r = requests.post(url, data=params or {}, files=files, timeout=timeout)
    else:
        r = requests.post(url, json=params or {}, timeout=timeout)
    r.raise_for_status()
    return r.json()


def _preview(video, work):
    """Full video ko Telegram ke 45MB limit ke neeche compress karo (poora video)."""
    out = os.path.join(work, "telegram_preview.mp4")
    if os.path.exists(out) and os.path.getsize(out) < MAX_VIDEO:
        return out

    for vf, crf, bit in (("scale=-2:480", "30", "96k"), ("scale=-2:360", "32", "80k")):
        try:
            run([
                "ffmpeg", "-y", "-i", video,
                "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", crf,
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", bit,
                "-movflags", "+faststart", out,
            ])
        except Exception as e:
            log(f"telegram preview fail ({vf}): {type(e).__name__}")
            break
        if os.path.exists(out) and os.path.getsize(out) < MAX_VIDEO:
            log(f"telegram preview: {os.path.getsize(out) / 1e6:.1f} MB ({vf})")
            return out
    return out if os.path.exists(out) else None


def request_approval(cfg, job):
    if not configured():
        return None
    files = job.get("files") or {}
    jid = job["id"]
    meta = job.get("meta") or {}
    qc_st = job["stages"].get("qc", "?")
    title = meta.get("title") or job.get("topic") or jid
    caption = (
        f"Ready for approval - {cfg['name']}\n\n{title}\n"
        f"QC: {qc_st} | {jid}\n\n"
        "Approve = YouTube par upload. Reject = improved video dobara banega."
    )
    kb = {
        "inline_keyboard": [[
            {"text": "Approve", "callback_data": f"ap:{jid}"},
            {"text": "Reject", "callback_data": f"rj:{jid}"},
        ]]
    }

    video = files.get("video")
    work = os.path.dirname(video) if video else str(state.OUTPUT)
    sent = False
    if video and os.path.exists(video):
        preview = _preview(video, work)
        if preview and os.path.getsize(preview) < MAX_VIDEO:
            with open(preview, "rb") as f:
                api(
                    "sendVideo",
                    {
                        "chat_id": _chat(),
                        "caption": caption[:1000],
                        "reply_markup": json.dumps(kb),
                        "supports_streaming": True,
                    },
                    files={"video": f},
                    timeout=300,
                )
            sent = True
            log(f"Telegram: full video bheja ({os.path.getsize(preview) / 1e6:.1f} MB)")
        elif os.path.getsize(video) < 49_000_000:
            with open(video, "rb") as f:
                api(
                    "sendDocument",
                    {
                        "chat_id": _chat(),
                        "caption": caption[:1000],
                        "reply_markup": json.dumps(kb),
                    },
                    files={"document": f},
                    timeout=300,
                )
            sent = True
            log("Telegram: video document ke roop me bheja")

    if not sent:
        api(
            "sendMessage",
            {
                "chat_id": _chat(),
                "text": caption,
                "reply_markup": json.dumps(kb),
            },
        )
        log("Telegram: video nahi bhej paye, sirf buttons bheje")
    return jid


def _do_approve(jid, note=""):
    from . import config, seo, upload

    job = state.load(jid)
    cfg = config.load(job["channel"])
    files = job.get("files") or {}
    if not files.get("video"):
        raise RuntimeError("video file nahi mila")
    work = os.path.dirname(files["video"])
    mp = os.path.join(work, "seo.json")
    if os.path.exists(mp):
        with open(mp, encoding="utf-8") as f:
            meta = json.load(f)
    else:
        with open(os.path.join(work, "script.json"), encoding="utf-8") as f:
            meta = seo.build(cfg, json.load(f))

    state.set_stage(job, "approve", "done", note=note, via="telegram")
    vid = upload.upload(cfg, files["video"], meta, files.get("thumb"))
    state.set_stage(job, "upload", "done", video_id=vid, url=f"https://youtu.be/{vid}")
    return vid


def _improve_worker(jid, note):
    from . import improve

    try:
        improve.rebuild(jid, fast=True, note=note, notify=True)
        api("sendMessage", {
            "chat_id": _chat(),
            "text": f"Improved video ready - {jid}\nDobara approve karo.",
        })
    except Exception as e:
        log(f"improve worker fail: {type(e).__name__}: {e}")
        api("sendMessage", {
            "chat_id": _chat(),
            "text": f"Improve fail: {type(e).__name__}: {e}",
        })


def listen(poll_seconds=5, auto_upload=True):
    """Approval callbacks suno (long polling)."""
    load_dotenv()
    if not configured():
        raise SystemExit("Pehle .env me TELEGRAM_BOT_TOKEN aur TELEGRAM_CHAT_ID bharo")

    offset = 0
    log("Telegram listener shuru (Ctrl+C se roko)")
    while True:
        try:
            resp = api(
                "getUpdates",
                {"offset": offset, "timeout": 30, "allowed_updates": ["callback_query"]},
                timeout=40,
            )
            for upd in resp.get("result", []):
                offset = upd["update_id"] + 1
                cb = upd.get("callback_query") or {}
                data = cb.get("data") or ""
                cid = cb.get("id")
                if ":" not in data:
                    continue
                action, jid = data.split(":", 1)
                try:
                    if action == "ap":
                        job = state.load(jid)
                        if job["stages"].get("upload") == "done":
                            msg = f"Already uploaded: https://youtu.be/{job['files'].get('youtube_id', '')}"
                        else:
                            vid = _do_approve(jid) if auto_upload else None
                            msg = f"Approved - {jid}" + (f" -> https://youtu.be/{vid}" if vid else "")
                    elif action == "rj":
                        job = state.load(jid)
                        if job["stages"].get("approve") in ("rebuilding", "pending"):
                            msg = f"{jid} pehle se improve ho raha hai"
                        else:
                            note = "Telegram reject"
                            state.set_stage(
                                job, "approve", "rejected",
                                via="telegram", note=note,
                                rejected_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
                            )
                            msg = f"Rejected - {jid}. Improve + rebuild shuru..."
                            threading.Thread(
                                target=_improve_worker, args=(jid, note), daemon=True
                            ).start()
                    else:
                        msg = "Unknown action"
                except Exception as e:
                    msg = f"Error: {type(e).__name__}: {e}"
                api("answerCallbackQuery", {"callback_query_id": cid, "text": msg[:200]})
                api("sendMessage", {"chat_id": _chat(), "text": msg})
                log(msg)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            log(f"telegram poll fail: {type(e).__name__}: {e}")
            time.sleep(poll_seconds)
