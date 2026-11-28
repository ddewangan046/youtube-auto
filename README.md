# youtube-auto

Fully automated, faceless YouTube system for two channels:

- **USA** → English, `en-US-AndrewNeural`
- **India** → Hindi, `hi-IN-MadhurNeural`

Free tools only. Trend → script → voice → visuals → music → cinematic edit →
thumbnail → QC → **approval** → upload → analytics → data-based learning.

> Upload kabhi automatically nahi hota — pehle approval (CLI ya Telegram) zaroori.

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
| Approve / Reject | `python run.py --approve <id> [--note "..."]` / `--reject <id>` |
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
trend → script → factcheck* → voice → visuals → music → edit → thumb
      → seo → qc → approve → upload → analytics → strategy
```

`factcheck` stage runs auto flags (absolute claims, numbers, unknown entities,
advice/copyright risk) and marks the job **review**; final judgement is human.

**Visual sources (all free):** Wikimedia Commons, Openverse, Pexels key,
Pixabay key, procedural fallback. Book-page scans reject hote hain, painting
frames auto-crop, duplicates avoid.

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
  phir `python run.py --telegram-listen`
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
