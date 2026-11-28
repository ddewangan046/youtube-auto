"""Voice generation — edge-tts neural voice + word-level timings.

Harness resilient: har scene ka audio + word timings cache hota hai
(voice_XX_<hash>.mp3 + .json), taaki network fail par dobara se shuru na karna pade.
"""
import asyncio
import hashlib
import json
import os

import edge_tts

from .utils import log, ffprobe_duration


def _key(text, voice, rate, pitch):
    h = hashlib.md5(f"{voice}|{rate}|{pitch}|{text}".encode("utf-8")).hexdigest()
    return h[:10]


async def _speak(text, voice, out, rate, pitch, retries=6):
    last = None
    for attempt in range(1, retries + 1):
        try:
            com = edge_tts.Communicate(
                text, voice, rate=rate, pitch=pitch, boundary="WordBoundary"
            )
            words = []
            with open(out, "wb") as f:
                async for ch in com.stream():
                    if ch["type"] == "audio":
                        f.write(ch["data"])
                    elif ch["type"] == "WordBoundary":
                        words.append((ch["offset"], ch["duration"], ch["text"]))
            if os.path.getsize(out) < 1000:
                raise RuntimeError("audio bahut chhota aaya")
            return words
        except Exception as e:
            last = e
            wait = min(45, 2 * (2 ** (attempt - 1)))
            log(f"TTS try {attempt}/{retries} fail: {type(e).__name__} (wait {wait}s)")
            await asyncio.sleep(wait)
    raise RuntimeError(f"TTS fail: {last}")


async def _one(scene, i, cfg, workdir):
    voice = cfg["voice"]
    rate = cfg.get("voice_rate", "+0%")
    pitch = cfg.get("voice_pitch", "+0Hz")
    text = scene["narration"]
    k = _key(text, voice, rate, pitch)
    mp3 = os.path.join(workdir, f"voice_{i:02d}_{k}.mp3")
    meta = os.path.join(workdir, f"voice_{i:02d}_{k}.json")

    if os.path.exists(mp3) and os.path.exists(meta) and os.path.getsize(mp3) > 1000:
        try:
            with open(meta, encoding="utf-8") as f:
                m = json.load(f)
            if m.get("text") == text:
                log(f"voice {i + 1}: cache se ({m['duration']:.1f}s)")
                return {"path": mp3, "duration": m["duration"]}, m["words"]
        except Exception:
            pass

    words = await _speak(text, voice, mp3, rate, pitch)
    dur = ffprobe_duration(mp3)
    wlist = [[off, d, w] for off, d, w in words]
    with open(meta, "w", encoding="utf-8") as f:
        json.dump({"text": text, "duration": dur, "words": wlist}, f, ensure_ascii=False)
    log(f"voice {i + 1}: {dur:.1f}s")
    return {"path": mp3, "duration": dur}, wlist


async def _synth_all(scenes, cfg, workdir):
    audios, all_words, cursor = [], [], 0.0
    for i, sc in enumerate(scenes):
        audio, words = await _one(sc, i, cfg, workdir)
        for off, d, w in words:
            all_words.append((cursor + off / 1e7, d / 1e7, w))
        audios.append(audio)
        cursor += audio["duration"]
    return audios, all_words, cursor


def synth(scenes, cfg, workdir):
    """Returns (audios, words, total_seconds)."""
    return asyncio.run(_synth_all(scenes, cfg, workdir))


def speak(text, cfg, out, retries=6):
    """Ek chhote line ke liye TTS — outro/jingle ke kaam aata hai.

    Returns (words_in_100ns, duration_seconds).
    """
    words = asyncio.run(_speak(
        text, cfg["voice"], out,
        cfg.get("voice_rate", "+0%"), cfg.get("voice_pitch", "+0Hz"),
        retries=retries,
    ))
    return words, ffprobe_duration(out)


def captions(words, max_words=7, max_chars=42):
    """Word timings -> subtitle lines."""
    groups, cur = [], []
    for w in words:
        cur.append(w)
        chars = sum(len(x[2]) + 1 for x in cur)
        if len(cur) >= max_words or chars > max_chars:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)

    out = []
    for g in groups:
        start = g[0][0]
        end = g[-1][0] + g[-1][1]
        out.append((start, end, " ".join(x[2] for x in g)))
    return out
