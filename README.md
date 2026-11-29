# youtube-auto

Fully automated, faceless YouTube system for two channels:

- **USA** → English, `en-US-AndrewNeural`
- **India** → Hindi, `hi-IN-MadhurNeural`

Free tools only. Trend → script → fact-check → voice → **narration-matched
multi-shot visuals** → music + **SFX** → cinematic edit + **logo watermark** +
**like/share/subscribe outro** → thumbnail → QC → **Telegram approval** →
upload → analytics → data-based learning.

> Upload kabhi automatically nahi hota — pehle approval (CLI ya Telegram) zaroori.
> Reject hone par video automatically improve karke dobara banaya jata hai.

---

## Quick start (Termux)

```bash
pkg update && pkg upgrade -y
pkg install python ffmpeg git -y
cd ~/projects
git clone <YOUR_REPO_URL> youtube-auto
cd youtube-auto
pip install -r requirements.txt
cp .env.example .env
nano .env            # LLM_API_KEY bharo (free: aistudio.google.com/apikey)
```

Test without any key:

```bash
python run.py --channel usa --topic "The ship that vanished without a trace"
```

Full video (720p, ~10–15 min render on phone):

```bash
python run.py --channel usa --topic "The lost colony of Roanoke" --full --fast
```

`--fast` hatao to 1080p (slow, better).

---

## Commands

| Kaam | Command |
|---|---|
| Trending topic + script | `python run.py --channel usa` |
| Apna topic | `python run.py --channel usa --topic "..."` |
| Purane job se video | `python run.py --job <id> --full --fast` |
| Sirf kuch scenes (test) | `python run.py --job <id> --full --fast --scenes 5` |
| Sab jobs | `python run.py --list` |
| Job details | `python run.py --show <id>` |
| QC report | `python run.py --qc <id>` |
| Ready list | `python run.py --pending` |
| Approve | `python run.py --approve <id> [--note "..."]` |
| Reject → auto improve + rebuild | `python run.py --reject <id> --note "zyada visuals" --fast` |
| Sirf improve + rebuild | `python run.py --improve <id> --fast` |
| Reject ke baad rebuild rokna | `--reject <id> --no-improve` |
| Upload | `python run.py --upload <id>` |
| Schedule upload | `python run.py --upload <id> --publish-at "2026-12-01T15:00Z"` |
| Vertical short | `python run.py --short <id> --seconds 45` |
| One-shot auto | `python run.py --auto usa --fast` |
| Daily daemon | `python run.py --daemon usa,india --hours 24 --fast` |
| YouTube login | `python run.py --auth usa` / `--status` |
| Analytics collect | `python run.py --analytics` |
| Self-learning | `python run.py --learn` |
| Telegram listener | `python run.py --telegram-listen` |
| Cleanup assets | `python run.py --clean <id>` |

---

## Pipeline

```
trend → script → factcheck* → voice → visuals(x4, narration-matched) → music+sfx
      → outro → edit+logo → thumb → seo → qc → approve → upload → analytics → strategy
                     ↑                                  │
                     └──── reject → improve → rebuild ──┘
```

`factcheck` stage runs auto flags (absolute claims, numbers, unknown entities,
advice/copyright risk) and marks the job **review**; final judgement is human.

**Visuals:** har scene ke liye `visuals_per_scene` (default 4) alag-alag clips
download/choose hote hain, chhote xfade cuts ke saath (~3–4 sec me naya shot).
Scene ki `visual` query ke saath narration ke important shabdon (armada,
hurricane, swamp, excavation, …) se bhi queries banayi jati hain, taaki visual
usi moment se match kare. Static images par slow zoom-in / zoom-out / pan camera
motion hota hai. Sources (all free): Wikimedia Commons, Openverse, Pexels key,
Pixabay key, procedural fallback. Book-page scans reject, painting frames
auto-crop, duplicates avoid aur source/license har asset ke liye
`CREDITS.json` me likhi jati hai.

**Retention:** har scene ki shuruat me chapter label (`01 · ROANOKE 1590`) aur
12 sec se lambe scenes me beech me chhota curiosity hook overlay aata hai.

**SFX:** free procedural sound design — low ambient bed (wind/room tone) aur
har scene cut par chhota filtered whoosh. Koi paid ya downloaded SFX nahi.
`config/*/json` me `sfx: false` karke band kiya ja sakta hai.

**Branding:** `assets/logo.png` ho to watermark ke roop me overlay hota hai,
warna `channel_tag` se text logo banta hai. End me like/share/subscribe card
+ spoken line (Hindi/English) judi hai; TTS na ho to silent fallback.

Config me `visuals_per_scene`, `logo`, `outro`, `sfx` badal sakte ho
(`config/usa.json`, `config/india.json`). `--fast` = 720p (test), binā `--fast`
= 1080p (final production).

**Music:** Kevin MacLeod (incompetech.com, CC BY 4.0) auto-download;
apne tracks `assets/music/` me rakho. Credit description me auto add.

**Voice:** edge-tts neural (word timings ke saath). Network fail par
per-scene cache se resume.

**QC:** duration 5–8 min, ≥720p, −16 LUFS, peak ≤ −1.5 dBTP, black frames,
silence gaps, subtitles, thumbnail.

---

## Setup integrations

- YouTube upload: [docs/SETUP_YOUTUBE.md](docs/SETUP_YOUTUBE.md)
- Telegram approval (optional): `.env` me `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`,
  phir `python run.py --telegram-listen`. Har ready job ka **poora video**
  (480p preview, <45MB) caption ke saath bheja jata hai, usi message par
  **Approve / Reject** buttons hote hain:
  - Approve → seedha YouTube upload.
  - Reject → `core/improve.py` visuals +1 karta hai, logo/outro ON rakhta hai,
    note me `slow`/`voice` ho to voice thodi slow, phir video dobara banakar
    naya approval request bhejta hai (sirf data/parameters, code nahi badalta).
- Architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

---

## Rules

1. Free-first, paid API nahi.
2. Upload se pehle approval.
3. Self-learning sirf data (`data/strategy.json`) se — code khud nahi badalta.
4. AI content disclosure YouTube Studio me manually set karo.
5. Secrets (`.env`, `client_secret.json`, `tokens/`) kabhi commit na karo.

## License

MIT — see [LICENSE](LICENSE).
