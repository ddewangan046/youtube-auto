#!/usr/bin/env python3
"""youtube-auto — trend + script + (Phase 1) voice/visuals/edit/thumbnail.

Usage:
  python run.py --channel usa
  python run.py --channel usa --topic "The ship that vanished"
  python run.py --channel usa --full                 # script + video
  python run.py --job <job-id> --full --fast         # existing job se video
  python run.py --list
  python run.py --show <job-id>
  python run.py --clean <job-id>
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from core import config, state, trends, script as scriptmod, factcheck  # noqa: E402
from core.utils import load_dotenv, slugify  # noqa: E402


def print_ranked(ranked):
    print("\nTop trending (viral score):")
    for i, r in enumerate(ranked, 1):
        it = r["item"]
        traffic = it.get("traffic") or ""
        print(f"  {i}. {it['title']}  [{r['score']:.0f}/100]  {traffic}")
        if r["reasons"]:
            print(f"     + {', '.join(r['reasons'][:5])}")


def print_script(sc):
    line = "=" * 64
    print("\n" + line)
    print("TITLE :", sc["title"])
    print("THUMB :", sc["thumbnail_text"])
    print("TAGS  :", ", ".join(sc["tags"][:12]))
    print("-" * 64)
    print("HOOK  :", sc["hook"])
    print("-" * 64)
    for i, s in enumerate(sc["scenes"], 1):
        print(f"\nSCENE {i}  (visual: {s['visual']})")
        print(s["narration"])
    print("\n" + line)


def build_video(cfg, sc, job, fast=False, max_scenes=None):
    from core import editor, thumbnail, visuals, voice, qc, seo
    from core import logo as logomod, outro as outro_mod
    from core import music as musicmod, sfx as sfxmod

    scenes = sc["scenes"][:max_scenes] if max_scenes else sc["scenes"]
    work = os.path.join(str(state.OUTPUT), job["id"])
    print(f"\nVideo ban raha hai ({len(scenes)} scenes, {'720p' if fast else '1080p'})...")

    state.set_stage(job, "voice", "running")
    audios, words, total = voice.synth(scenes, cfg, work)
    state.set_stage(job, "voice", "done", total_sec=round(total, 1))

    timings, cursor = [], 0.0
    for a, s in zip(audios, scenes):
        timings.append(
            {
                "start": round(cursor, 2),
                "duration": round(a["duration"], 2),
                "text": s.get("text", ""),
            }
        )
        cursor += a["duration"]

    state.set_stage(job, "visuals", "running")
    media = visuals.prepare(scenes, cfg, work, fast=fast)
    state.set_stage(job, "visuals", "done")

    state.set_stage(job, "music", "running")
    tracks = musicmod.ensure(cfg, scenes)
    if tracks:
        mpath = tracks[0]["path"]
        print(f"Music   : {tracks[0]['title']}")
        for line in musicmod.credits(tracks):
            print(f"Credit  : {line}")
    else:
        mpath = musicmod.procedural(total, os.path.join(work, "bed.m4a"))
        print("Music   : procedural ambient bed (koi track nahi mila)")
    state.set_stage(job, "music", "done", track=tracks[0]["title"] if tracks else "procedural")

    state.set_stage(job, "outro", "running")
    outro_info = None
    if cfg.get("outro", True):
        last_media = media[-1] if media else None
        bg = None
        if isinstance(last_media, (list, tuple)) and last_media:
            bg = last_media[-1].get("src")
        elif isinstance(last_media, dict):
            bg = last_media.get("src")
        outro_info = outro_mod.prepare(cfg, work, fast=fast, bg=bg)
        print(f"Outro  : {outro_info['text']}")
        state.set_stage(
            job, "outro", "done",
            duration=round(outro_info["duration"], 2),
            text=outro_info["text"],
        )
    else:
        state.set_stage(job, "outro", "skipped")

    logo_path = None
    if cfg.get("logo", True):
        lw, lh = (1280, 720) if fast else (1920, 1080)
        logo_path = logomod.make(cfg, os.path.join(work, "logo.png"), lw, lh)

    total_all = total + (outro_info["duration"] if outro_info else 0.0)
    sfx_path = sfxmod.build(
        cfg, work, scenes, [a["duration"] for a in audios], total_all
    )
    state.set_stage(job, "sfx", "done" if sfx_path else "skipped")

    state.set_stage(job, "edit", "running")
    video = editor.render(
        work, audios, media, words, cfg, fast=fast, scenes=scenes,
        music_path=mpath, logo=logo_path, outro=outro_info, sfx=sfx_path,
        title=sc["title"],
    )
    state.set_stage(job, "edit", "done", video=video)

    state.set_stage(job, "thumb", "running")
    thumb = thumbnail.make(
        video, sc["thumbnail_text"], cfg, os.path.join(work, "thumb.jpg")
    )
    state.set_stage(job, "thumb", "done", thumb=thumb)

    state.set_stage(job, "seo", "running")
    meta = seo.build(cfg, sc, timings, musicmod.credits(tracks))
    with open(os.path.join(work, "seo.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print("\nTITLE :", meta["title"])
    print("TAGS  :", ", ".join(meta["tags"][:10]))
    state.set_stage(job, "seo", "done")

    state.set_stage(job, "qc", "running")
    res = qc.check(
        video,
        thumb=thumb,
        subs=os.path.join(work, "subs.ass"),
        target=(cfg.get("min_minutes", 5), cfg.get("max_minutes", 8)),
    )
    print("\n" + qc.report(res))
    state.set_stage(job, "qc", "done" if res["pass"] else "failed", **res["stats"])

    job["files"] = {
        "video": video,
        "thumb": thumb,
        "script": os.path.join(work, "script.json"),
    }
    state.save(job)

    print(f"\nVIDEO : {video}")
    print(f"THUMB : {thumb}")
    print(f"LENGTH: {total / 60:.1f} min")
    return video


def cmd_run(args):
    load_dotenv()
    cfg = config.load(args.channel)
    print(
        f"\nChannel : {cfg['name']}"
        f"\nLanguage: {cfg['language']}"
        f"\nTarget  : {cfg['target_minutes']} min"
    )

    ranked = []
    if args.topic:
        topic = args.topic.strip()
        print(f"\nTopic (manual): {topic}")
    else:
        print("\nTrending topics fetch ho rahe hain...")
        ranked = trends.pick(cfg, n=5)
        if not ranked:
            raise SystemExit("Koi topic nahi mila. --topic se manually do.")
        print_ranked(ranked)
        topic = ranked[0]["item"]["title"]

    job = state.new_job(cfg["channel"], slugify(topic))
    job["topic"] = topic
    state.set_stage(
        job,
        "trend",
        "done",
        ranked=[
            {
                "title": r["item"]["title"],
                "score": round(r["score"], 1),
                "traffic": r["item"].get("traffic"),
            }
            for r in ranked
        ],
    )

    print(f"\nJob     : {job['id']}")
    print("Script generate ho rahi hai...")
    sc = scriptmod.generate(cfg, topic)
    state.set_stage(job, "script", "done", source=sc.get("source"))

    jobdir = os.path.join(str(state.OUTPUT), job["id"])
    with open(os.path.join(jobdir, "script.json"), "w", encoding="utf-8") as f:
        json.dump(sc, f, ensure_ascii=False, indent=2)

    fc = factcheck.check(cfg, sc)
    state.set_stage(job, "factcheck", "review" if fc["flags"] else "done", **fc)
    for f in fc["flags"]:
        print(f"  ! factcheck: {f}")

    job["meta"] = {
        "title": sc["title"],
        "thumbnail_text": sc["thumbnail_text"],
        "tags": sc["tags"],
        "scene_count": len(sc["scenes"]),
        "words": sum(len(s["narration"].split()) for s in sc["scenes"]),
        "source": sc.get("source"),
    }
    state.save(job)

    print_script(sc)
    print(f"\nSaved   : {jobdir}")

    if args.full:
        build_video(cfg, sc, job, fast=args.fast, max_scenes=args.scenes)
    else:
        print("\nPhase 0 done. Video ke liye: --full lagao.")


def cmd_build(args):
    load_dotenv()
    job = state.load(args.job)
    cfg = config.load(job["channel"])
    work = os.path.join(str(state.OUTPUT), job["id"])
    with open(os.path.join(work, "script.json"), encoding="utf-8") as f:
        sc = json.load(f)
    build_video(cfg, sc, job, fast=args.fast, max_scenes=args.scenes)


def cmd_list(args):
    jobs = state.list_jobs()
    if not jobs:
        print("Abhi koi job nahi hai. Pehle: python run.py --channel usa")
        return
    print(f"{'JOB ID':52s} {'CH':6s} {'SCRIPT':9s} {'VIDEO':9s} TOPIC")
    for j in jobs:
        print(
            f"{j['id']:52s} {j['channel']:6s} "
            f"{j['stages'].get('script', '?'):9s} "
            f"{j['stages'].get('edit', '?'):9s} {(j.get('topic') or '')[:36]}"
        )


def cmd_show(args):
    job = state.load(args.show)
    print(json.dumps(job, ensure_ascii=False, indent=2))


def cmd_clean(args):
    job = state.load(args.clean)
    freed = state.cleanup_assets(job)
    print(f"Cleanup done: {freed / 1e6:.1f} MB free hua")


def cmd_qc(args):
    from core import qc

    job = state.load(args.qc)
    files = job.get("files") or {}
    video = files.get("video")
    if not video:
        raise SystemExit("Is job ka video nahi bana. Pehle: --job <id> --full")
    work = os.path.dirname(video)
    res = qc.check(
        video,
        thumb=files.get("thumb"),
        subs=os.path.join(work, "subs.ass"),
        target=(cfg_minutes(job)[0], cfg_minutes(job)[1]),
    )
    print(qc.report(res))


def cfg_minutes(job):
    try:
        c = config.load(job["channel"])
    except Exception:
        return 5, 8
    return c.get("min_minutes", 5), c.get("max_minutes", 8)


def cmd_auth(args):
    from core import auth

    cfg = config.load(args.auth)
    print(f"{cfg['name']} ke liye YouTube login...")
    yt = auth.get_service(cfg)
    try:
        resp = yt.channels().list(part="snippet", mine=True).execute()
        for it in resp.get("items", []):
            print(f"  channel: {it['snippet']['title']}  ({it['id']})")
    except Exception as e:
        print(f"  login ok, par channel info nahi mili: {e}")
    print("Login save ho gaya ✅")


def cmd_status(args):
    from core import auth

    print("YouTube login status:\n")
    for name in ("usa", "india"):
        try:
            cfg = config.load(name)
        except Exception:
            continue
        st = auth.status(cfg)
        mark = "✅" if st["token"] else "✗"
        print(f"  {mark} {name:6s} client_secret={'yes' if st['client_secret'] else 'no':3s} token={st['token_path']}")
    print("\nQuota: 10,000 units/day — ek upload ~1600 units (max 6/day).")
    print("Unverified OAuth app: uploads private rehte hain (Google audit ke baad public).")


def _publish_at(value):
    if not value:
        return None
    v = value.strip()
    if len(v) == 16:
        v += ":00"
    if not v.endswith("Z") and "+" not in v[10:]:
        v += "Z"
    return v


def cmd_upload(args):
    from core import upload

    job = state.load(args.upload)
    cfg = config.load(job["channel"])
    files = job.get("files") or {}
    video = files.get("video")
    if not video or not os.path.exists(video):
        raise SystemExit("Video nahi mila. Pehle: --job <id> --full")

    if job["stages"].get("approve") != "done" and not args.force:
        raise SystemExit(
            f"Pehle video approve karo: python run.py --approve {job['id']}\n"
            "(ya --force se override karo)"
        )

    work = os.path.dirname(video)
    meta_path = os.path.join(work, "seo.json")
    if os.path.exists(meta_path):
        with open(meta_path, encoding="utf-8") as f:
            meta = json.load(f)
    else:
        from core import seo

        with open(os.path.join(work, "script.json"), encoding="utf-8") as f:
            sc = json.load(f)
        meta = seo.build(cfg, sc)

    publish_at = _publish_at(args.publish_at)
    vid = upload.upload(cfg, video, meta, files.get("thumb"), publish_at)

    state.set_stage(
        job, "upload", "done",
        video_id=vid,
        url=f"https://youtu.be/{vid}",
        publish_at=publish_at,
    )
    job.setdefault("files", {})["youtube_id"] = vid
    state.save(job)
    print(f"\nUploaded ✅  https://youtu.be/{vid}")
    if publish_at:
        print(f"Scheduled: {publish_at}")


def cmd_short(args):
    from core import shorts

    job = state.load(args.short)
    files = job.get("files") or {}
    if not files.get("video"):
        raise SystemExit("Pehle video banao: --job <id> --full")
    out = os.path.join(os.path.dirname(files["video"]), "short.mp4")
    shorts.make(files["video"], out, seconds=args.seconds or 50)
    job.setdefault("files", {})["short"] = out
    state.save(job)
    print(f"SHORT : {out}")


def cmd_auto(args):
    from core import schedule

    job = schedule.run_once(
        args.auto,
        topic=args.topic,
        fast=args.fast,
        notify=not args.no_notify,
        max_scenes=args.scenes,
    )
    print(f"\nJob ready: {job['id']}  ->  python run.py --approve {job['id']}")


def cmd_daemon(args):
    from core import schedule

    chans = tuple(x.strip() for x in args.daemon.split(",") if x.strip())
    schedule.loop(chans or ("usa",), hours=args.hours or 24, fast=args.fast)


def cmd_telegram_listen(args):
    from core import telegram

    telegram.listen()


def cmd_approve(args):
    job = state.load(args.approve)
    files = job.get("files") or {}
    if not files.get("video"):
        raise SystemExit("Pehle video banao: --job <id> --full")
    if job["stages"].get("qc") == "failed":
        print("Dhyan do: QC fail hua tha. Phir bhi approve kar rahe ho.")
    state.set_stage(
        job, "approve", "done",
        approved_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
        note=(args.note or ""),
    )
    print(f"APPROVED ✅  {job['id']}")
    print(f"  video : {files.get('video')}")
    print(f"  thumb : {files.get('thumb')}")


def cmd_reject(args):
    job = state.load(args.reject)
    state.set_stage(
        job, "approve", "rejected",
        rejected_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
        note=(args.note or ""),
    )
    print(f"REJECTED ❌  {job['id']}")
    if args.note:
        print(f"  reason: {args.note}")
    if args.no_improve:
        print("  Manual rebuild: --improve <id>  ya  --job <id> --full")
        return
    from core import improve

    improve.rebuild(job["id"], fast=args.fast, note=args.note or "")


def cmd_improve(args):
    from core import improve

    job = improve.rebuild(args.improve, fast=args.fast, note=args.note or "")
    print(f"IMPROVED ✅  {job['id']}")
    print(f"  visuals/scene: {((job.get('stage_data') or {}).get('improve') or {}).get('visuals_per_scene')}")
    print(f"  next: python run.py --approve {job['id']}")


def cmd_pending(args):
    jobs = [
        j for j in state.list_jobs()
        if j["stages"].get("qc") in ("done", "failed")
        and j["stages"].get("approve") != "done"
    ]
    if not jobs:
        print("Koi video approval ka intezaar nahi kar raha.")
        return
    print(f"{len(jobs)} video approval ke liye ready:\n")
    for j in jobs:
        f = j.get("files") or {}
        qc_st = j["stages"].get("qc")
        print(f"  {j['id']}")
        print(f"    qc: {qc_st}  |  {(j.get('meta') or {}).get('title', '')[:60]}")
        print(f"    video: {f.get('video', '-')}")
        print(f"    thumb: {f.get('thumb', '-')}")


def main():
    p = argparse.ArgumentParser(
        prog="youtube-auto", description="YouTube automation — Phase 0/1"
    )
    p.add_argument("--channel", default="usa", help="config name: usa | india")
    p.add_argument("--topic", help="trending skip karke apna topic do")
    p.add_argument("--full", action="store_true", help="script ke baad video banao")
    p.add_argument("--fast", action="store_true", help="720p render (tez)")
    p.add_argument("--scenes", type=int, help="sirf N scenes (test ke liye)")
    p.add_argument("--job", metavar="JOB_ID", help="existing job se video banao")
    p.add_argument("--list", action="store_true", help="saare jobs dikhao")
    p.add_argument("--show", metavar="JOB_ID", help="job.json dikhao")
    p.add_argument("--clean", metavar="JOB_ID", help="temporary assets delete karo")
    p.add_argument("--qc", metavar="JOB_ID", help="video ka quality check chalao")
    p.add_argument("--approve", metavar="JOB_ID", help="video approve karo (upload ke liye)")
    p.add_argument("--reject", metavar="JOB_ID", help="video reject karke improve + rebuild karo")
    p.add_argument("--improve", metavar="JOB_ID", help="sirf improve + rebuild + approval request")
    p.add_argument("--no-improve", action="store_true", help="reject ke baad auto rebuild na karo")
    p.add_argument("--pending", action="store_true", help="approval ke intezaar wale videos")
    p.add_argument("--note", help="approve/reject ke saath note")
    p.add_argument("--auth", metavar="CHANNEL", help="YouTube login (usa | india)")
    p.add_argument("--status", action="store_true", help="login status dikhao")
    p.add_argument("--upload", metavar="JOB_ID", help="approved video YouTube par upload karo")
    p.add_argument("--publish-at", metavar="TIME", help="schedule (2026-12-01T15:00Z)")
    p.add_argument("--force", action="store_true", help="approval ke bina upload")
    p.add_argument("--auto", metavar="CHANNEL", help="trend se lekar QC tak ek command me")
    p.add_argument("--daemon", metavar="CHANNELS", help="background daily runner (usa,india)")
    p.add_argument("--hours", type=float, help="daemon interval ghante (default 24)")
    p.add_argument("--no-notify", action="store_true", help="auto me Telegram message na bhejo")
    p.add_argument("--short", metavar="JOB_ID", help="vertical short (9:16) banao")
    p.add_argument("--seconds", type=int, help="short ki length (default 50)")
    p.add_argument("--analytics", action="store_true", help="YouTube stats collect karo")
    p.add_argument("--learn", action="store_true", help="data/strategy.json update karo")
    p.add_argument("--telegram-listen", action="store_true", help="Telegram approval listener")
    args = p.parse_args()

    if args.list:
        cmd_list(args)
    elif args.show:
        cmd_show(args)
    elif args.clean:
        cmd_clean(args)
    elif args.qc:
        cmd_qc(args)
    elif args.approve:
        cmd_approve(args)
    elif args.reject:
        cmd_reject(args)
    elif args.improve:
        cmd_improve(args)
    elif args.pending:
        cmd_pending(args)
    elif args.auth:
        cmd_auth(args)
    elif args.status:
        cmd_status(args)
    elif args.upload:
        cmd_upload(args)
    elif args.short:
        cmd_short(args)
    elif args.analytics:
        from core import analytics

        analytics.collect()
    elif args.learn:
        from core import analytics

        analytics.learn()
    elif args.telegram_listen:
        cmd_telegram_listen(args)
    elif args.auto:
        cmd_auto(args)
    elif args.daemon:
        cmd_daemon(args)
    elif args.job:
        cmd_build(args)
    else:
        cmd_run(args)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nRuk gaya.")
    except SystemExit:
        raise
    except Exception as e:
        print(f"\nError: {e}")
        sys.exit(1)
