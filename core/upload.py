"""YouTube upload — resumable, retry, thumbnail, scheduling.

Quota: ek upload ~1600 units. Free quota 10,000/day => max 6 uploads/day.
Unverified OAuth app ke videos private rehte hain jab tak Google audit na kare.
"""
import json
import os
import time

from . import auth
from .utils import log

MAX_RETRIES = 8


def _imports():
    try:
        from googleapiclient.errors import HttpError
        from googleapiclient.http import MediaFileUpload
    except ImportError as e:
        raise SystemExit(
            "Google libraries nahi mile. Chalao:\n"
            "  pip install google-api-python-client google-auth-oauthlib google-auth-httplib2\n"
            f"({e})"
        )
    return HttpError, MediaFileUpload


def _retryable(err):
    try:
        code = int(getattr(err.resp, "status", 0))
    except Exception:
        code = 0
    return code in (500, 502, 503, 504) or code == 429


def upload(cfg, video, meta, thumbnail=None, publish_at=None):
    """meta = {title, description, tags}. Returns uploaded video id."""
    HttpError, MediaFileUpload = _imports()
    yt = auth.get_service(cfg)

    privacy = cfg.get("privacy", "private")
    if publish_at:
        privacy = "private"  # scheduled videos private + publishAt

    body = {
        "snippet": {
            "title": meta["title"][:100],
            "description": meta.get("description", "")[:4900],
            "tags": meta.get("tags", [])[:30],
            "categoryId": str(cfg.get("category_id", "27")),
            "defaultLanguage": cfg.get("language", "en-US"),
            "defaultAudioLanguage": cfg.get("language", "en-US"),
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": bool(cfg.get("made_for_kids", False)),
            "license": "youtube",
            "embeddable": True,
        },
    }
    if publish_at:
        body["status"]["publishAt"] = publish_at

    media = MediaFileUpload(video, chunksize=4 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)

    log(f"upload shuru: {os.path.basename(video)} ({os.path.getsize(video) / 1e6:.1f} MB)")
    response, tries = None, 0
    while response is None:
        try:
            status, response = req.next_chunk()
            if status:
                log(f"upload {int(status.progress() * 100)}%")
        except HttpError as e:
            tries += 1
            if not _retryable(e) or tries > MAX_RETRIES:
                raise
            wait = min(60, 2 ** tries)
            log(f"upload retry {tries}/{MAX_RETRIES} ({wait}s)")
            time.sleep(wait)
        except Exception as e:
            tries += 1
            if tries > MAX_RETRIES:
                raise
            log(f"upload retry {tries}/{MAX_RETRIES}: {type(e).__name__}")
            time.sleep(min(60, 2 ** tries))

    vid = response["id"]
    log(f"upload done: https://youtu.be/{vid}")

    if thumbnail and os.path.exists(thumbnail):
        try:
            yt.thumbnails().set(
                videoId=vid, media_body=MediaFileUpload(thumbnail, mimetype="image/jpeg")
            ).execute()
            log("thumbnail set ho gaya")
        except HttpError as e:
            log(f"thumbnail fail: {e}")

    return vid


def update_meta(cfg, video_id, meta):
    yt = auth.get_service(cfg)
    body = {
        "id": video_id,
        "snippet": {
            "title": meta["title"][:100],
            "description": meta.get("description", "")[:4900],
            "tags": meta.get("tags", [])[:30],
            "categoryId": str(cfg.get("category_id", "27")),
        },
    }
    return yt.videos().update(part="snippet", body=body).execute()


def stats(cfg, video_ids):
    """videos().list(statistics) — views/likes/comments."""
    yt = auth.get_service(cfg, interactive=False)
    out = {}
    ids = list(video_ids)
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        resp = yt.videos().list(part="statistics,snippet,status", id=",".join(chunk)).execute()
        for item in resp.get("items", []):
            out[item["id"]] = {
                "title": item["snippet"].get("title"),
                "published_at": item["snippet"].get("publishedAt"),
                "privacy": item["status"].get("privacyStatus"),
                "views": int(item["statistics"].get("viewCount", 0)),
                "likes": int(item["statistics"].get("likeCount", 0)),
                "comments": int(item["statistics"].get("commentCount", 0)),
            }
    return out


def save_result(job, video_id, publish_at=None):
    job.setdefault("files", {})["youtube_id"] = video_id
    job.setdefault("stage_data", {}).setdefault("upload", {}).update(
        {"video_id": video_id, "url": f"https://youtu.be/{video_id}", "publish_at": publish_at}
    )
    return job


def dump(obj, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
