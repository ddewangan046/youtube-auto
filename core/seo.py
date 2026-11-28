"""SEO — final title/description/tags assembly (chapters, credits, hashtags)."""
import re

MAX_TITLE = 100
MAX_DESC = 4900
MAX_TAGS_CHARS = 480

AI_NOTE = (
    "Narration, script and visuals in this video were produced with the help "
    "of AI tools and reviewed by a human before publishing."
)
SOURCE_NOTE = (
    "Visuals: Wikimedia Commons and Openverse (public domain / Creative Commons). "
    "Individual credits are available on request."
)


def _ts(sec):
    sec = int(sec)
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _chapter_title(scene, idx):
    t = (scene.get("text") or "").strip()
    if t:
        return t[:48]
    words = (scene.get("narration") or "").split()
    title = " ".join(words[:6]).strip(" ,.;:!?")
    return (title[:48] or f"Part {idx + 1}")


def chapters(scenes, timings):
    """YouTube chapters — pehla 0:00, har chapter >= 10s."""
    if not timings or len(timings) < 3:
        return []

    out = []
    for i, t in enumerate(timings):
        start = float(t.get("start") or 0)
        if i == 0:
            out.append((0.0, "Intro"))
            continue
        if start < 10:
            continue
        prev = out[-1][0] if out else 0.0
        if start - prev < 10:
            continue
        out.append((start, _chapter_title(scenes[i] if i < len(scenes) else {}, i)))
    return out


def hashtags(tags, n=3):
    hs = []
    for t in tags or []:
        h = re.sub(r"[^0-9A-Za-z\u0900-\u097F]+", "", str(t))
        if len(h) < 3:
            continue
        h = "#" + h
        if h.lower() not in [x.lower() for x in hs]:
            hs.append(h)
        if len(hs) >= n:
            break
    return hs


def clean_tags(tags, extra=None):
    out, total = [], 0
    for t in list(tags or []) + list(extra or []):
        t = re.sub(r"\s+", " ", str(t)).strip().strip(",")
        if not t or len(t) > 40:
            continue
        if t.lower() in [x.lower() for x in out]:
            continue
        if total + len(t) + 1 > MAX_TAGS_CHARS:
            break
        out.append(t)
        total += len(t) + 1
    return out


def build(cfg, sc, timings=None, music_credits=None):
    title = (sc.get("title") or sc.get("topic") or "Untitled").strip()
    if len(title) > MAX_TITLE:
        title = title[:MAX_TITLE].rsplit(" ", 1)[0]

    desc = (sc.get("description") or "").strip()
    hook = (sc.get("hook") or "").strip()

    parts = []
    if hook:
        parts.append(hook)
    if desc:
        parts.append(desc)

    ch = chapters(sc.get("scenes") or [], timings or [])
    if len(ch) >= 3:
        parts.append("CHAPTERS\n" + "\n".join(f"{_ts(s)} {t}" for s, t in ch))

    credits = ["\u2501" * 14, "CREDITS"]
    if music_credits:
        credits += [c for c in music_credits if c]
    credits.append(SOURCE_NOTE)
    credits.append(AI_NOTE)
    parts.append("\n".join(credits))

    hs = hashtags(sc.get("tags"))
    if hs:
        parts.append(" ".join(hs))

    text = "\n\n".join(parts)
    if len(text) > MAX_DESC:
        text = text[:MAX_DESC].rsplit("\n", 1)[0]

    tags = clean_tags(
        sc.get("tags"),
        [w for w in re.split(r"[^0-9A-Za-z\u0900-\u097F]+", sc.get("topic") or "") if len(w) > 3],
    )

    return {"title": title, "description": text, "tags": tags}
