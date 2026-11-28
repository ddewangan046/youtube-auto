"""Telegram approval — video ready hone par message + Approve/Reject buttons.

.env me daalo:
  TELEGRAM_BOT_TOKEN=123456:AA...
  TELEGRAM_CHAT_ID=987654321

Bot: @BotFather se naya bot, chat id @userinfobot se.
Listener: python run.py --telegram-listen
"""
import json
import os
import time

import requests

from . import state
from .utils import log

API = "https://api.telegram.org/bot"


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


def request_approval(cfg, job):
    if not configured():
        return None
    files = job.get("files") or {}
    jid = job["id"]
    meta = job.get("meta") or {}
    qc_st = job["stages"].get("qc", "?")
    title = meta.get("title") or job.get("topic") or jid
    caption = (
        f"🎬 *Ready for approval*\n\n{title}\n"
        f"QC: {qc_st} | channel: {cfg['name']}\n\n"
        f"`python run.py --approve {jid}`"
    )
    kb = {
        "inline_keyboard": [
            [
                {"text": "✅ Approve", "callback_data": f"ap:{jid}"},
                {"text": "❌ Reject", "callback_data": f"rj:{jid}"},
            ]
        ]
    }

    thumb = files.get("thumb")
    if thumb and os.path.exists(thumb):
        with open(thumb, "rb") as f:
            api(
                "sendPhoto",
                {
                    "chat_id": _chat(),
                    "caption": caption[:1000],
                    "reply_markup": json.dumps(kb),
                },
                files={"photo": f},
            )
    else:
        api(
            "sendMessage",
            {
                "chat_id": _chat(),
                "text": caption,
                "reply_markup": json.dumps(kb),
            },
        )

    video = files.get("video")
    if video and os.path.exists(video) and os.path.getsize(video) < 45_000_000:
        with open(video, "rb") as f:
            try:
                api(
                    "sendVideo",
                    {"chat_id": _chat(), "supports_streaming": True},
                    files={"video": f},
                    timeout=180,
                )
            except Exception as e:
                log(f"telegram video send fail: {type(e).__name__}")
    else:
        api(
            "sendMessage",
            {
                "chat_id": _chat(),
                "text": f"Video 45MB se bada hai, Telegram me nahi bheja: {video}",
            },
        )
    log("Telegram approval request bhej diya")
    return jid


def _do_approve(jid, note=""):
    from . import config, seo, upload

    job = state.load(jid)
    cfg = config.load(job["channel"])
    files = job.get("files") or {}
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


def listen(poll_seconds=5, auto_upload=True):
    """Approval callbacks suno (long polling)."""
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
                        vid = _do_approve(jid) if auto_upload else None
                        msg = f"Approved ✅ {jid}" + (f" -> https://youtu.be/{vid}" if vid else "")
                    elif action == "rj":
                        job = state.load(jid)
                        state.set_stage(job, "approve", "rejected", via="telegram")
                        msg = f"Rejected ❌ {jid}"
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
