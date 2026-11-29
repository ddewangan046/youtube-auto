"""Editing — cinematic FFmpeg render: grade, bars, grain, xfade, subs, music, logo, outro."""
import os
import random
import shutil

from . import voice
from .utils import ensure_dir, has_filter, log, run


def _q(fast):
    return (1280, 720, "23") if fast else (1920, 1080, "20")


def _prepare_fonts(work, cfg):
    fd = ensure_dir(os.path.join(work, "fonts"))
    if os.listdir(fd):
        return fd
    cands = ["/system/fonts/DroidSans-Bold.ttf"]
    if cfg["language"].startswith("hi"):
        cands = [
            "/system/fonts/NotoSansDevanagari-VF.ttf",
            "/system/fonts/NotoSerifDevanagari-VF.ttf",
        ] + cands
    for c in cands:
        if os.path.exists(c):
            try:
                shutil.copy(c, os.path.join(fd, os.path.basename(c)))
                break
            except Exception:
                pass
    return fd


def _scene_clip(src, kind, dur, out, w, h, crf, preset="veryfast", idx=0):
    b = max(40, h // 12)
    chain = [
        f"scale={w}:{h}:force_original_aspect_ratio=increase",
        f"crop={w}:{h}",
        "fps=30",
        "eq=contrast=1.08:saturation=1.12:brightness=-0.02",
        "vignette=PI/5",
        "noise=alls=5:allf=t+u",
        f"drawbox=x=0:y=0:w=iw:h={b}:color=black:t=fill",
        f"drawbox=x=0:y=ih-{b}:w=iw:h={b}:color=black:t=fill",
    ]
    vf = ",".join(chain)

    if kind == "image":
        frames = max(2, int(dur * 30))
        mode = idx % 3
        if mode == 0:
            z = "min(zoom+0.0010,1.16)"
            x, y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
        elif mode == 1:
            z = f"max(1.16-on*{0.0010:.4f},1.0)"
            x, y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
        else:
            z = "min(zoom+0.0009,1.14)"
            x = f"(iw-iw/zoom)*on/{frames}"
            y = "ih/2-(ih/zoom/2)"
        vf = (
            f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps=30," + vf
        )
        cmd = [
            "ffmpeg", "-y", "-i", src, "-t", f"{dur:.3f}", "-vf", vf,
            "-an", "-c:v", "libx264", "-preset", preset, "-crf", crf,
            "-pix_fmt", "yuv420p", out,
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-stream_loop", "-1", "-i", src,
            "-t", f"{dur:.3f}", "-vf", vf, "-an",
            "-c:v", "libx264", "-preset", preset, "-crf", crf,
            "-pix_fmt", "yuv420p", out,
        ]
    run(cmd)


def _concat(clips, durs, out, trans=0.6, trans_list=None, preset="veryfast", crf="20"):
    """Clips ko xfade se jodo. Har transition ki apni duration ho sakti hai."""
    if len(clips) == 1:
        run([
            "ffmpeg", "-y", "-i", clips[0], "-c:v", "libx264",
            "-preset", preset, "-crf", crf, "-pix_fmt", "yuv420p", out,
        ])
        return

    times = list(trans_list or [trans] * (len(clips) - 1))
    if len(times) != len(clips) - 1:
        times = ([trans] * len(times))[: len(clips) - 1]

    inputs = []
    for c in clips:
        inputs += ["-i", c]

    fc, prev, off = [], "0:v", 0.0
    for i in range(1, len(clips)):
        t = times[i - 1]
        off += durs[i - 1]
        fc.append(
            f"[{prev}][{i}:v]xfade=transition=fade:duration={t:.3f}:offset={off:.3f}[v{i}]"
        )
        prev = f"v{i}"

    run(
        ["ffmpeg", "-y"] + inputs
        + ["-filter_complex", ";".join(fc), "-map", f"[{prev}]",
           "-c:v", "libx264", "-preset", preset, "-crf", crf,
           "-pix_fmt", "yuv420p", out]
    )


def _voice_track(audios, work, extra=None):
    lst = os.path.join(work, "alist.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for a in audios:
            f.write("file '" + os.path.basename(a["path"]) + "'\n")
        if extra and extra.get("path") and os.path.exists(extra["path"]):
            f.write("file '" + os.path.basename(extra["path"]) + "'\n")
    run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "alist.txt",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", "voice.m4a"],
        cwd=work,
    )
    return os.path.join(work, "voice.m4a")


def _ass(captions, out, w, h, hindi=False, labels=None, hook=None):
    fs = int(h * 0.052)
    bar = max(40, h // 12)
    margin = bar + int(h * 0.045)
    family = "Noto Sans Devanagari" if hindi else "Droid Sans"
    lab_fs = int(h * 0.034)
    hook_fs = int(h * 0.058)

    def ts(t):
        hh = int(t // 3600)
        mm = int((t % 3600) // 60)
        ss = t % 60
        return f"{hh}:{mm:02d}:{ss:05.2f}"

    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {w}",
        f"PlayResY: {h}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,{family},{fs},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,{margin},1",
        f"Style: Lab,{family},{lab_fs},&H00E8C36A,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,1,0,1,3,1,7,{bar + int(h * 0.05)},60,{bar + int(h * 0.05)},1",
        f"Style: Hook,{family},{hook_fs},&H00FFD166,&H000000FF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,5,3,8,60,60,{int(h * 0.10)},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for start, end, text in captions:
        t = (
            text.replace("\\", "\\\\")
            .replace("{", "(")
            .replace("}", ")")
            .replace("\n", "\\N")
        )
        lines.append(f"Dialogue: 0,{ts(start)},{ts(end)},Cap,,0,0,0,,{t}")

    for start, end, text in labels or []:
        t = text.replace("{", "(").replace("}", ")").replace("\n", "\\N").upper()
        lines.append(f"Dialogue: 0,{ts(start)},{ts(end)},Lab,,0,0,0,,{t}")

    if hook:
        words = (hook or "").split()
        rows, cur = [], ""
        for word in words:
            test = (cur + " " + word).strip()
            if len(test) > 30 and cur:
                rows.append(cur)
                cur = word
            else:
                cur = test
        if cur:
            rows.append(cur)
        ht = "\\N".join(
            r.replace("{", "(").replace("}", ")") for r in rows[:2]
        )
        lines.append(f"Dialogue: 0,{ts(0.2)},{ts(5.0)},Hook,,0,0,0,,{ht}")

    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def _pick_music(cfg):
    d = cfg.get("music")
    if d and os.path.isdir(d):
        files = [
            os.path.join(d, f) for f in sorted(os.listdir(d))
            if f.lower().endswith((".mp3", ".m4a", ".wav", ".ogg"))
        ]
        if files:
            return random.choice(files)
    return None


def _final(work, video, voice_path, music, total, out, w, h, crf, preset,
           logo=None, sfx=None):
    use_subs = os.path.exists(os.path.join(work, "subs.ass")) and has_filter("subtitles")
    fc = []

    if use_subs:
        fc.append("[0:v]subtitles=subs.ass:fontsdir=fonts[vs]")
        vmap = "[vs]"
    else:
        vmap = "0:v"

    inputs = ["-i", video, "-i", voice_path]
    use_logo = bool(logo and os.path.exists(logo))
    if use_logo:
        inputs += ["-loop", "1", "-t", f"{total:.3f}", "-i", logo]
        fc.append(f"{vmap}[2:v]overlay=0:0:format=auto[v]")
        vmap = "[v]"

    sfx_idx = None
    if sfx and os.path.exists(sfx):
        sfx_idx = 3 if use_logo else 2
        inputs += ["-i", sfx]
        fc.append(f"[{sfx_idx}:a]volume=0.55[s]")

    if music:
        fade_out = max(0.0, total - 3.5)
        midx = 4 if (use_logo and sfx_idx is not None) else (3 if (use_logo or sfx_idx is not None) else 2)
        fc.append(
            f"[{midx}:a]volume=0.16,atrim=0:{total:.3f},asetpts=N/SR/TB,"
            f"afade=t=in:st=0:d=2.5,afade=t=out:st={fade_out:.3f}:d=3.5[m]"
        )
        fc.append("[1:a]asplit=2[a1][a2]")
        fc.append("[m][a2]sidechaincompress=threshold=0.04:ratio=8:attack=5:release=350[d]")
        if sfx_idx is not None:
            fc.append(
                "[a1][d][s]amix=inputs=3:duration=first:normalize=0,"
                "loudnorm=I=-16:TP=-1.5:LRA=11[a]"
            )
        else:
            fc.append(
                "[a1][d]amix=inputs=2:duration=first:normalize=0,"
                "loudnorm=I=-16:TP=-1.5:LRA=11[a]"
            )
        inputs += ["-stream_loop", "-1", "-i", music]
    else:
        if sfx_idx is not None:
            fc.append(
                "[1:a][s]amix=inputs=2:duration=first:normalize=0,"
                "loudnorm=I=-16:TP=-1.5:LRA=11[a]"
            )
        else:
            fc.append("[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[a]")

    cmd = ["ffmpeg", "-y"] + inputs + [
        "-filter_complex", ";".join(fc),
        "-map", vmap, "-map", "[a]",
        "-c:v", "libx264", "-preset", preset, "-crf", crf,
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-t", f"{total:.3f}", "-shortest", "-movflags", "+faststart", out,
    ]
    run(cmd, cwd=work)


def _as_list(m):
    """Purane flat media format ko bhi support karo."""
    if isinstance(m, (list, tuple)):
        return [x for x in m if isinstance(x, dict)] or [m]
    return [m]


def render(work, audios, media, words, cfg, fast=False, trans=0.6,
           scenes=None, music_path=None, logo=None, outro=None, sfx=None,
           title=None):
    w, h, crf = _q(fast)
    durs = [a["duration"] for a in audios]
    has_outro = bool(outro and outro.get("path") and outro.get("duration"))

    clips, cdurs, trans_list = [], [], []
    for i, a in enumerate(audios):
        visuals = _as_list(media[i] if i < len(media) else {})
        if not visuals:
            visuals = [{"src": "", "kind": "image", "source": "missing"}]
        n = len(visuals)
        sublen = durs[i] / n
        subtrans = min(0.30, sublen / 4.0) if n > 1 else 0.0
        boundary = trans if (i < len(audios) - 1 or has_outro) else 0.0

        for j, v in enumerate(visuals):
            name = f"clip_{i:02d}_{j:02d}.mp4" if n > 1 else f"clip_{i:02d}.mp4"
            out = os.path.join(work, name)
            src = v.get("src")
            if not src or not os.path.exists(src):
                from . import visuals as visuals_mod

                src = visuals_mod.make_bg(
                    (scenes[i].get("visual") if scenes and i < len(scenes) else "cinematic") or "cinematic",
                    cfg, os.path.join(work, f"bg_{i:02d}_{j:02d}.jpg"),
                    seed=i * 10 + j, w=w, h=h,
                )
            # xfade ke liye previous clip ko transition jitna lamba rakho,
            # warna cut ke time freeze ho jata hai.
            actual = sublen
            if j < n - 1:
                actual += subtrans
            elif boundary:
                actual += boundary
            _scene_clip(src, v.get("kind", "image"), actual, out, w, h, crf, idx=i + j)
            clips.append(out)
            cdurs.append(sublen)
            if j < n - 1:
                trans_list.append(subtrans)
        if boundary:
            trans_list.append(boundary)

    if has_outro:
        oclip = os.path.join(work, "clip_outro.mp4")
        _scene_clip(outro["image"], "image", outro["duration"], oclip, w, h, crf,
                    idx=len(audios) + 1)
        clips.append(oclip)
        cdurs.append(outro["duration"])

    vis = os.path.join(work, "visuals.mp4")
    _concat(clips, cdurs, vis, trans=trans, trans_list=trans_list, crf=crf)

    vpath = _voice_track(audios, work, extra=outro if has_outro else None)
    _prepare_fonts(work, cfg)

    all_words = list(words or [])
    if has_outro and outro.get("words"):
        base = sum(durs)
        all_words += [(base + st, du, tx) for st, du, tx in outro["words"]]
    caps = voice.captions(all_words)

    labels, cursor = [], 0.0
    for i, a in enumerate(audios):
        txt = ""
        if scenes and i < len(scenes):
            txt = (scenes[i].get("text") or "").strip()
        chapter = f"{i + 1:02d} · {txt}" if txt else f"CHAPTER {i + 1:02d}"
        labels.append((
            cursor + 0.3,
            cursor + 0.3 + min(3.2, a["duration"] * 0.45),
            chapter,
        ))
        # beech me chhota hook — 12s se lambe scenes me curiosity banaye rakhe
        if a["duration"] > 12 and txt:
            mid = cursor + a["duration"] * 0.52
            labels.append((mid, mid + 2.2, txt))
        cursor += a["duration"]

    _ass(
        caps,
        os.path.join(work, "subs.ass"),
        w,
        h,
        hindi=cfg["language"].startswith("hi"),
        labels=labels,
        hook=title,
    )

    music = music_path or _pick_music(cfg)
    if music:
        log(f"music: {os.path.basename(music)}")
    total = sum(durs) + (outro["duration"] if has_outro else 0.0)
    out = os.path.join(work, "final.mp4")
    _final(work, vis, vpath, music, total, out, w, h, crf, "veryfast",
           logo=logo, sfx=sfx)
    return out
