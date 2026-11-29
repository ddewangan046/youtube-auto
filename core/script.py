"""Script generation — free LLM se JSON script, warna template fallback."""
from . import llm
from .utils import log

SYSTEM = (
    "You are a senior YouTube scriptwriter and documentary storyteller. "
    "You write original, accurate, high-retention scripts. "
    "You never copy other videos and never invent facts."
)


def _lang_name(cfg):
    return "natural Hindi (Devanagari script)" if cfg["language"].startswith("hi") else "American English"


def _prompt(cfg, topic):
    minutes = cfg.get("target_minutes", 6)
    words = int(minutes * 150)
    return f"""Write a YouTube script for a {_lang_name(cfg)} channel.

TOPIC: {topic}
AUDIENCE: {cfg.get('audience', 'general audience')}
STYLE: {cfg.get('style', 'cinematic documentary')}
TARGET LENGTH: {minutes} minutes (~{words} words of narration)
NICHE GUIDANCE: {cfg.get('niche_hint', '')}

Rules:
- Original angle. Do not copy any existing video or article.
- Strong hook in the first 15 seconds.
- 14 to 16 scenes. Each scene narration MUST be 60-85 words (count the words).
  Total narration must be 850-1000 words — this is a hard requirement.
- Tell the story with concrete detail, sensory description and rising tension.
  Never summarise when you can dramatise.
- Narration must be in {_lang_name(cfg)}.
- No false claims. No medical, legal or financial advice.
- End with a natural call to action INSIDE the final narration sentence only
  (like + subscribe + comment question). It must never become its own scene.

VISUAL QUERIES (very important):
- "visual" = an English archive/stock search query, 3-6 words, describing ONE concrete shot.
- Include the era/place when the story is historical (e.g. "victorian london street painting",
  "1890s sailing ship engraving", "old world map 1800s"). This makes archive searches accurate.
- Prefer subjects that exist in public-domain archives: paintings, engravings, old photographs,
  maps, landscapes, ships, buildings, portraits, documents, crowds.
- Never use abstract words like "mystery", "truth", "power", "cinematic".
- "visual_alt" = a broader 2-4 word fallback (e.g. "old map closeup", "stormy sea").
- "text" = optional 2-4 word on-screen caption, or empty string.
- NEVER use "subscribe button", "logo", "graphic", "animation", "on screen",
  "icon", "UI" or social-media words as a visual query. Every visual must show
  the STORY (a place, person, object, document or landscape).

Return ONLY valid JSON in this exact shape:
{{
  "title": "under 70 characters, curiosity + emotion, no clickbait lie",
  "hook": "the first 15 seconds, spoken",
  "description": "150-250 words, SEO friendly, ends with 3 hashtags",
  "tags": ["10-15 short tags"],
  "thumbnail_text": "2-4 WORDS MAX",
  "scenes": [
    {{"narration": "...", "visual": "era specific archive query", "visual_alt": "broad fallback query", "text": "SHORT CAPTION"}}
  ]
}}"""


def generate(cfg, topic):
    if llm.available():
        try:
            raw = llm.chat(
                [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": _prompt(cfg, topic)},
                ],
                temperature=0.85,
                max_tokens=6000,
                json_mode=True,
            )
            return _normalize(llm.parse_json(raw), cfg, topic)
        except Exception as e:
            log(f"LLM script fail: {e} -> template fallback")
    else:
        log("LLM_API_KEY nahi hai -> template fallback")
    return _fallback(cfg, topic)


CTA_VISUAL_BAD = (
    "subscribe", "like button", "share button", "logo", "graphic", "animation",
    "on screen", "button", "icon", "ui ", "social media", "notification",
    "bell", "thumbs up", "screen recording",
)


def _clean_visual(raw, fallback):
    """Visual query ko English, concrete aur story-related rakho."""
    q = (raw or "").strip()
    low = q.lower()
    if any(b in low for b in CTA_VISUAL_BAD):
        return fallback
    # Hindi/Devanagari shabdon ko English archive search se bahar rakho.
    q = " ".join(w for w in q.split() if w.isascii())
    if len(q.split()) < 2:
        return fallback
    return q


def _normalize(data, cfg, topic):
    scenes = []
    last_good = "historic landscape painting"
    for s in data.get("scenes") or []:
        narration = (s.get("narration") or "").strip()
        if not narration:
            continue
        visual = _clean_visual(s.get("visual"), last_good)
        alt = _clean_visual(s.get("visual_alt"), "")
        scenes.append(
            {
                "narration": narration,
                "visual": visual,
                "visual_alt": alt,
                "text": (s.get("text") or "").strip(),
            }
        )
        last_good = visual
    if not scenes:
        raise ValueError("LLM ne koi scene nahi diya")

    words = sum(len(s["narration"].split()) for s in scenes)
    target = int(cfg.get("target_minutes", 6) * 150)
    if words < target * 0.8:
        log(f"script chhoti hai: {words} words (target ~{target})")

    return {
        "title": _clip(data.get("title") or topic, 100),
        "hook": (data.get("hook") or "").strip(),
        "description": (data.get("description") or "").strip(),
        "tags": [str(t) for t in (data.get("tags") or [])][:15],
        "thumbnail_text": (data.get("thumbnail_text") or topic[:24]).upper()[:30],
        "scenes": scenes,
        "topic": topic,
        "language": cfg["language"],
        "source": "llm",
    }


# --- template fallback (bina API key ke bhi pipeline chale) ---

_EN = [
    ("What if the story you were told about {topic} was only half the truth? Tonight we go deeper than anyone has before, and what we found changes everything.",
     "dark stormy ocean aerial", "THE HALF TRUTH"),
    ("It starts like any ordinary day. Nothing about the morning suggests that in a few hours, everything will change forever.",
     "quiet town morning fog", ""),
    ("Then the first sign appears. It is small, easy to miss, and most people ignore it. But the ones who noticed would never forget.",
     "close up old map", "FIRST SIGN"),
    ("Within days the story spreads. Witnesses give different accounts, and every new detail makes the puzzle harder to solve.",
     "old newspaper archive", "CONTRADICTIONS"),
    ("Experts stepped in. They studied the evidence for years, yet the most important question still had no answer.",
     "laboratory scientist research", "NO ANSWER"),
    ("Then, decades later, a single discovery reopened the entire case, and it pointed somewhere no one expected.",
     "dramatic reveal light", "REOPENED"),
    ("Today the truth is still debated. But one thing is certain: the official version was never the whole story.",
     "abandoned building sunset", "STILL DEBATED"),
    ("If this changed how you see it, hit like and subscribe, because the next story is even stranger. And tell us in the comments: what do you believe really happened?",
     "cinematic night sky stars", "SUBSCRIBE"),
]

_HI = [
    ("क्या आपने कभी सोचा है कि {topic} के पीछे का असली सच क्या है? आज हम उस कहानी को खोलेंगे, जिसे जानकर आप हैरान रह जाएंगे।",
     "dark cinematic mystery", "असली सच"),
    ("सब कुछ एक सामान्य दिन से शुरू होता है। उस सुबह किसी को अंदाज़ा भी नहीं था कि कुछ ही घंटों में सब कुछ बदल जाएगा।",
     "quiet town morning fog", ""),
    ("फिर पहला संकेत मिलता है — छोटा, जिसे ज़्यादातर लोग नज़रअंदाज़ कर देते हैं। लेकिन जिसने उसे देखा, वह कभी नहीं भूला।",
     "close up old map", "पहला संकेत"),
    ("कुछ ही दिनों में यह कहानी हर जगह फैल जाती है। गवाहों के बयान अलग-अलग हैं, और हर नया सबूत पहेली को और मुश्किल बना देता है।",
     "old newspaper archive", "विरोधाभास"),
    ("विशेषज्ञों ने सालों तक सबूतों की जाँच की, फिर भी सबसे बड़ा सवाल आज भी अनसुलझा है।",
     "laboratory scientist research", "कोई जवाब नहीं"),
    ("फिर दशकों बाद एक ऐसी खोज होती है जो पूरे मामले को दोबारा खोल देती है — और वह ऐसी जगह ले जाती है जहाँ किसी ने सोचा भी नहीं था।",
     "dramatic reveal light", "दोबारा खुला"),
    ("आज भी सच पर बहस होती है। लेकिन एक बात तय है — जो आधिकारिक कहानी बताई गई, वह पूरी सच्चाई कभी नहीं थी।",
     "abandoned building sunset", "अब भी बहस"),
    ("अगर इस वीडियो ने आपकी सोच बदली, तो लाइक और सब्सक्राइब ज़रूर करें — क्योंकि अगली कहानी और भी रोचक है। कमेंट में बताइए, आपके हिसाब से असल में क्या हुआ था?",
     "cinematic night sky stars", "सब्सक्राइब"),
]


def _clip(text, n):
    """Word boundary par truncate karo, beech ke shabd me nahi."""
    text = (text or "").strip()
    if len(text) <= n:
        return text
    return text[:n].rsplit(" ", 1)[0].rstrip(" ,.;:-")


def _fallback(cfg, topic):
    hi = cfg["language"].startswith("hi")
    rows = _HI if hi else _EN
    scenes = [
        {"narration": n.replace("{topic}", topic), "visual": v, "visual_alt": "", "text": t}
        for n, v, t in rows
    ]
    thumb = " ".join(topic.split()[:3]).upper()
    if hi:
        desc = (
            f"इस वीडियो में हम {topic} की पूरी कहानी समझेंगे — शुरुआत से लेकर आज तक के अनसुलझे सवालों तक। "
            "अगर आपको ऐसी कहानियाँ पसंद हैं तो चैनल को सब्सक्राइब करें।\n\n"
            "#rahasy #kahani #documentary"
        )
        tags = ["rahasy", "kahani", "itihas", "documentary", "hindi"]
    else:
        desc = (
            f"In this video we explore the full story of {topic}, from the first sign to the questions "
            "that are still unanswered today. If you enjoy deep-dive documentaries, subscribe for more.\n\n"
            "#mystery #documentary #truestory"
        )
        tags = ["mystery", "documentary", "true story", "explained", "history"]
    tags += [w.strip(".,!?").lower() for w in topic.split() if len(w) > 3][:8]

    return {
        "title": _clip(topic, 90),
        "hook": scenes[0]["narration"],
        "description": desc,
        "tags": tags,
        "thumbnail_text": thumb,
        "scenes": scenes,
        "topic": topic,
        "language": cfg["language"],
        "source": "fallback",
    }
