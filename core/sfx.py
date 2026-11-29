"""Free procedural sound design — ambient bed + scene whooshes.

Koi paid/downloaded SFX nahi: FFmpeg ke noise generators se banaya jata hai.
"""
import os

from .utils import log, run


def build(cfg, work, scenes, durs, total, intro_start=0.0):
    """SFX track banata hai; return path ya None."""
    if not cfg.get("sfx", True) or total <= 2:
        return None
    out = os.path.join(work, "sfx.m4a")
    boundaries = []
    cursor = intro_start
    for d in durs[:-1]:
        cursor += d
        if 0 < cursor < total - 1:
            boundaries.append(cursor)

    parts = ["[0:a]"]
    n = len(boundaries) + 1
    parts[0] += f"asplit={n}" + "".join(f"[b{k}]" for k in range(n))
    fade = max(0.0, total - 3.0)
    parts.append(
        f"[b0]lowpass=f=320,volume=0.05,"
        f"afade=t=in:d=2,afade=t=out:st={fade:.3f}:d=3[bed]"
    )

    labels = ["[bed]"]
    for k, st in enumerate(boundaries, 1):
        a = max(0.0, st - 0.35)
        ms = int(a * 1000)
        parts.append(
            f"[b{k}]atrim=start={a:.3f}:end={a + 0.9:.3f},"
            f"asetpts=PTS-STARTPTS,highpass=f=250,lowpass=f=3500,"
            f"volume=0.22,afade=t=in:d=0.12,"
            f"afade=t=out:st=0.42:d=0.48,"
            f"adelay={ms}|{ms}[who{k}]"
        )
        labels.append(f"[who{k}]")

    parts.append(
        "".join(labels)
        + f"amix=inputs={len(labels)}:normalize=0,"
        "volume=0.65,aformat=channel_layouts=stereo[a]"
    )

    cmd = [
        "ffmpeg", "-y", "-f", "lavfi",
        "-t", f"{total:.3f}", "-i",
        "anoisesrc=color=pink:amplitude=0.7:sample_rate=48000",
        "-filter_complex", ";".join(parts),
        "-map", "[a]", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", out,
    ]
    try:
        run(cmd)
        log(f"sfx: ambient + {len(boundaries)} whooshes")
        return out
    except Exception as e:
        log(f"sfx skip: {type(e).__name__}")
        return None
