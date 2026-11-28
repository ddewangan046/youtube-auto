"""Fact-check gate — script me doubtful claims ko review ke liye flag karo.

Ye AI se 'sach' decide nahi karta; sirf risk flag karta hai:
- dates / large numbers / absolute claims
- unknown entities (Wikipedia search)
- medical, legal, financial advice
- copyrighted lyrics/quotes patterns

Final decision human review hai (stage: factcheck = review | done).
"""
import re

import requests

from .utils import log

UA = {"User-Agent": "youtube-auto/1.0 (fact-check; educational project)"}

ABSOLUTE = (
    "first ever", "only one", "never before", "always", "definitely",
    "proven", "100%", "the biggest", "the only", "no one has ever",
)
ADVICE = (
    "you should invest", "doctor says", "take this medicine", "legal advice",
    "guaranteed return", "cure for", "you must buy", "medical advice",
)
COPYRIGHT = ("lyrics:", "song lyrics", "©", "all rights reserved", "quote from the film")
TITLES = (
    "Governor", "Sir", "Captain", "Colonel", "General", "President",
    "King", "Queen", "Doctor", "Dr", "Mr", "Mrs", "Ms", "The", "Lord",
)
NUM = re.compile(r"\b(\d{4}|\d+(?:\.\d+)?\s*(?:million|billion|trillion|percent|%))\b", re.I)
ENTITY = re.compile(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})\b")


def _wiki_exists(name):
    try:
        r = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query", "format": "json", "titles": name,
                "redirects": "1", "formatversion": "2",
            },
            headers=UA,
            timeout=20,
        )
        r.raise_for_status()
        pages = r.json().get("query", {}).get("pages", [])
        return bool(pages and not pages[0].get("missing"))
    except Exception:
        return None  # network fail -> flag nahi


def check(cfg, sc):
    text = " ".join(
        [sc.get("hook", ""), sc.get("title", "")]
        + [s.get("narration", "") for s in sc.get("scenes", [])]
    )
    flags = []

    for w in ABSOLUTE:
        if w in text.lower():
            flags.append(f"absolute claim: '{w}'")
    for w in ADVICE:
        if w in text.lower():
            flags.append(f"advice/policy risk: '{w}'")
    for w in COPYRIGHT:
        if w in text.lower():
            flags.append(f"copyright risk: '{w}'")

    nums = sorted(set(NUM.findall(text)))
    if len(nums) > 6:
        flags.append(f"{len(nums)} numbers/dates — verify: {', '.join(nums[:8])}")

    # top entities — sirf 6 lookup (rate-limit safe)
    names = []
    for m in ENTITY.finditer(sc.get("hook", "") + " " + sc.get("title", "")):
        n = m.group(1)
        if n not in names and len(n.split()) >= 2 and n.lower() not in ("the first", "in the"):
            names.append(n)
        if len(names) >= 6:
            break
    unknown = []
    for n in names:
        parts = n.split()
        while parts and parts[0] in TITLES:
            parts = parts[1:]
        if not parts:
            continue
        n = " ".join(parts)
        if _wiki_exists(n) is False:
            unknown.append(n)
    if unknown:
        flags.append("Wikipedia me nahi mile (verify karo): " + ", ".join(unknown))

    res = {
        "pass": not flags,
        "flags": flags,
        "numbers_checked": len(nums),
        "entities_checked": len(names),
        "note": "Auto flags only. Final judgement human review hai.",
    }
    log(f"factcheck: {len(flags)} flag(s), {len(nums)} numbers, {len(names)} entities")
    return res
