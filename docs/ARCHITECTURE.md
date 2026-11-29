# Architecture

```
trends.py  ──>  script.py  ──>  voice.py  ──>  visuals.py
   │               │              │               │
   │               │              │               └─ Wikimedia / Openverse / Pexels / Pixabay
   │               │              └─ edge-tts + word timings (cache)
   │               └─ Gemini (OpenAI-compatible) + template fallback
   └─ Google Trends RSS + Google News RSS + viral score + block filters
                          │
                          v
              music.py ─> sfx.py ─> outro.py ─> editor.py(+logo.py) ─> thumbnail.py ─> seo.py ─> qc.py
                          │
                          v
              Telegram (poora video + Approve/Reject) ─> upload.py ─> YouTube
                          │
                          v
                  analytics.py ─> data/strategy.json ─> trends.py
                           │
                           └─ reject ─> improve.py ─> rebuild ─> dobara approval
```

## Data flow

Har job `output/<job-id>/` me ek folder hai:

| File | Kya |
|---|---|
| `job.json` | state machine: trend → script → factcheck → voice → visuals(x4) → music → sfx → outro → edit → thumb → seo → qc → approve → upload |
| `script.json` | LLM ka full script (title, hook, description, tags, scenes) |
| `voice_XX_<hash>.mp3/.json` | per-scene voice + word timings (cache = resume) |
| `clip_XX_YY.mp4` | scene X ka YY-th visual (narration-matched, slow zoom/pan) |
| `sfx.m4a` | procedural ambient + scene-cut whooshes |
| `outro.png`, `outro_<hash>.mp3` | like/share/subscribe card + spoken line |
| `logo.png` | watermark (custom PNG ya text logo) |
| `telegram_preview.mp4` | full video ka <45MB preview approval ke liye |
| `subs.ass` | subtitles + scene labels |
| `final.mp4` | final 16:9 video |
| `short.mp4` | 9:16 reframe |
| `thumb.jpg` | thumbnail |
| `seo.json` | final title/description/tags + credits |

## Safe defaults

- **Upload sirf approval ke baad** (`--force` se override possible).
- **Reject loop**: `improve.py` sirf data/parameters badalta hai (visuals +1,
  logo/outro ON, optional slow voice); khud ka code nahi likhtha.
- **Self-learning sirf data se**: `analytics.py` → `data/strategy.json`; agent code khud nahi badalta.
- **Free-first**: koi paid API nahi; keys optional.
- **Licenses**: visuals CC/public-domain; music CC BY 4.0 (credit description me).

## Termux notes

- 5.4GB RAM / ~1.3GB free: 720p daily, 1080p weekly best.
- 1080p, 6 min video ≈ 40–90 min render.
- `output/` auto cleanup: `python run.py --clean <job-id>` (published ke baad).
- Storage growth: 2 channels × 30 din ≈ 30–60GB bina cleanup ke.
