"""Trend research + viral score.

Sources (dono free, koi API key nahi):
  - Google Trends RSS
  - Google News RSS (top stories)

Sports scores / betting / weather jaise low-value topics block hote hain.
"""
import json
import math
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests

from . import state
from .utils import log

CURIOSITY = [
    "why", "how", "secret", "mystery", "hidden", "truth", "real", "revealed",
    "shocking", "unbelievable", "disappeared", "vanished", "found", "abandoned",
    "finally", "banned", "strange", "kya", "kaise", "kyun", "raaz", "sach",
    "gayab", "anokha", "rahasy",
]

RISK = [
    "war", "attack", "shooting", "killed", "kills", "suicide", "rape", "terror",
    "communal", "riot", "murder", "explosion", "blast", "dead", "bodies",
    # Hindi / India
    "रेप", "हत्या", "गोली", "मारे", "मृत्यु", "बम", "आतंक", "दंगा",
    "साम्प्रदायिक", "आत्महत्या", "बलात्कार",
]

# Documentary channel ke liye bekaar topics
BLOCK = [
    r"\bvs\.?\b", r"\bv\b", r"standings", r"\bscore\b", r"\bmatch\b",
    r"\bf\.?c\.?\b", r"premier league", r"\bnfl\b", r"\bnba\b", r"\bmlb\b",
    r"\bnhl\b", r"\bipl\b", r"\bcricket\b", r"\bbetting\b", r"\bodds\b",
    r"\blineup\b", r"\btransfer news\b", r"\bhighlights?\b", r"\bweather\b",
    r"\btraffic\b", r"\blottery\b", r"\bhoroscope\b", r"\bobituary\b",
    r"\bdeath toll\b", r"\bresult\b", r"\bfixture\b", r"\bfootball\b",
    r"\bplayoffs?\b", r"\bcoach\b", r"\bquarterback\b", r"\broster\b",
    r"\binjur(y|ies)\b", r"\bdraft pick\b", r"\bsemifinal\b",
    r"\bchampionship\b", r"\bgames?\b", r"\bdeals?\b", r"\bdiscount\b",
    r"\bblack friday\b", r"\bcoupon\b", r"\bgifts?\b", r"\bxbox\b",
    r"\bplaystation\b", r"\bnintendo\b", r"\bgaming\b", r"\bfortnite\b",
    r"\bminecraft\b", r"\bshopping\b", r"\bsale\b", r"\bprincess\b",
    r"\broyal family\b", r"\bparade\b", r"\bcancer\b", r"\bcelebrity\b",
    # USA: sports/legal news jo documentary niche me nahi
    r"\bgrand prix\b", r"\bgp\b", r"qualifying", r"formula 1", r"\bf1\b",
    r"\bnascar\b", r"\btrial\b", r"\bverdict\b", r"sentencing", r"\bcourt\b",
    r"\blawsuit\b", r"\bplea\b", r"\barraigned?\b", r"\bhearing\b",
    # India: politics/crime news (Hindi)
    r"लोकसभा", r"राज्यसभा", r"सांसद", r"गठबंधन", r"परिसीमन", r"विपक्ष",
    r"मंत्री", r"सरकार", r"चुनाव", r"भाजपा", r"बीजेपी", r"कांग्रेस",
    r"शिवसेना", r"व्हीप", r"ईवीएम", r"मतदान", r"राजनीति", r"नेता",
    r"गिरफ्तार", r"एफआईआर", r"जेल", r"अदालत", r"कोर्ट", r"आरोपी",
]
BLOCK_RE = re.compile("|".join(BLOCK), re.I)


def _has_kw(text, kw):
    """Word-boundary match — 'ai' ko 'said'/'Air' me na gine."""
    return re.search(rf"(?<![a-z0-9]){re.escape(kw.lower())}(?![a-z0-9])", text) is not None


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def blocked(title):
    return bool(BLOCK_RE.search(title or ""))


def _get(url, params=None):
    return requests.get(
        url,
        params=params,
        headers={"User-Agent": "Mozilla/5.0 (Linux; Android 13; Pixel 7)"},
        timeout=30,
    )


def _parse_items(content, source, limit):
    root = ET.fromstring(content)
    items = []
    for el in root.iter():
        if _local(el.tag) != "item":
            continue
        d = {
            "title": None, "traffic": None, "pub": None,
            "link": None, "news": [], "source": source,
        }
        for ch in el:
            k = _local(ch.tag)
            if k == "title":
                d["title"] = (ch.text or "").strip()
            elif k == "approx_traffic":
                d["traffic"] = (ch.text or "").strip()
            elif k == "pubDate":
                d["pub"] = (ch.text or "").strip()
            elif k == "link":
                d["link"] = (ch.text or "").strip()
            elif k == "news_item":
                for sub in ch:
                    if _local(sub.tag) == "news_item_title" and sub.text:
                        d["news"].append(sub.text.strip())
        if d["title"]:
            # Google News title me " - Source" hota hai
            d["title"] = re.sub(r"\s+-\s+[^-]{2,40}$", "", d["title"]).strip()
            items.append(d)
        if len(items) >= limit:
            break
    return items


def fetch_google_trends(geo="US", limit=25):
    r = _get(f"https://trends.google.com/trending/rss?geo={geo}")
    r.raise_for_status()
    return _parse_items(r.content, "trends", limit)


def fetch_google_news(geo="US", limit=25):
    if geo.upper() == "IN":
        url = "https://news.google.com/rss?hl=hi&gl=IN&ceid=IN:hi"
    else:
        url = "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en"
    r = _get(url)
    r.raise_for_status()
    return _parse_items(r.content, "news", limit)


NICHE_QUERIES = {
    "IN": [
        "प्राचीन सभ्यता खोज रहस्य", "इतिहास रहस्य सच", "विज्ञान अंतरिक्ष खोज",
    ],
    "US": [
        "ancient mystery discovery history", "lost vanished archaeology",
        "science space discovery mystery",
    ],
}


def fetch_niche_news(geo="US", limit=25):
    """Har region ke liye apni bhasha me documentary-style topic feeds."""
    key = "IN" if geo.upper() == "IN" else "US"
    hl, gl, ceid = (
        ("hi", "IN", "IN:hi") if key == "IN" else ("en-US", "US", "US:en")
    )
    out = []
    for q in NICHE_QUERIES[key]:
        try:
            r = _get(
                "https://news.google.com/rss/search",
                params={"q": q, "hl": hl, "gl": gl, "ceid": ceid},
            )
            r.raise_for_status()
            out += _parse_items(r.content, "niche", limit)
        except Exception as e:
            log(f"niche '{q}' fail: {type(e).__name__}")
    return out


def traffic_num(s):
    if not s:
        return 0
    s = s.replace("+", "").replace(",", "").strip().upper()
    m = re.match(r"([\d.]+)\s*([KMB]?)", s)
    if not m:
        return 0
    mult = {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}[m.group(2)]
    return int(float(m.group(1)) * mult)


def score(item, cfg):
    """100-point viral score: trend 25 + interest 20 + viral 20
    + competition 15 + freshness 10 + monetization 10."""
    title = (item.get("title") or "").strip()
    low = title.lower()
    words = low.split()
    reasons = []

    # 1. trend (25)
    tr = traffic_num(item.get("traffic"))
    if tr:
        trend = 25 * min(1.0, math.log10(max(tr, 1) / 1000 + 1) / math.log10(501))
        reasons.append(f"traffic {item.get('traffic')}")
    else:
        trend = 4.0

    # 2. interest (20)
    interest = 0.0
    for kw in cfg.get("boost_keywords", []):
        if _has_kw(low, kw):
            interest += 5
            reasons.append(kw)
    interest = min(20.0, interest)

    # 3. viral / curiosity (20)
    viral = 0.0
    for kw in CURIOSITY:
        if _has_kw(low, kw):
            viral += 4
            reasons.append(kw)
    viral = min(20.0, viral)

    # 4. competition (15) — chhota aur specific topic better
    n = len(words)
    if 2 <= n <= 5:
        comp = 15.0
    elif n == 1:
        comp = 6.0
    elif 6 <= n <= 8:
        comp = 10.0
    else:
        comp = 5.0

    # 5. freshness (10)
    fresh = 4.0
    try:
        dt = parsedate_to_datetime(item.get("pub"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age_h = (datetime.now(timezone.utc) - dt).total_seconds() / 3600
        if age_h <= 24:
            fresh = 10.0
        elif age_h <= 48:
            fresh = 7.0
        elif age_h <= 72:
            fresh = 4.0
        else:
            fresh = 2.0
    except Exception:
        pass

    # 6. monetization / safety (10)
    money = 8.0
    for kw in cfg.get("avoid_keywords", []):
        if _has_kw(low, kw):
            money = 0.0
            reasons.append(f"avoid:{kw}")
            break
    for kw in RISK:
        if _has_kw(low, kw):
            money = 0.0
            reasons.append(f"risk:{kw}")
            break

    total = trend + interest + viral + comp + fresh + money

    # 7. context penalty — 1-2 word topics (aksar bas naam) kamzor hote hain
    if len(words) <= 2:
        has_boost = any(_has_kw(low, kw) for kw in cfg.get("boost_keywords", []))
        if not has_boost:
            total -= 15
            reasons.append("short/no-context")

    return round(max(0.0, min(100.0, total)), 1), reasons


def rank(items, cfg):
    out = []
    for it in items:
        s, reasons = score(it, cfg)
        out.append({"item": it, "score": s, "reasons": reasons})
    out.sort(key=lambda x: x["score"], reverse=True)
    return out


def _norm(t):
    return re.sub(r"[^a-z0-9]+", "", (t or "").lower())


def _with_strategy(cfg):
    """data/strategy.json se seekhe gaye keywords config me merge karo."""
    ch = cfg.get("channel") or ""
    specific = state.OUTPUT.parent / "data" / f"strategy_{ch}.json" if ch else None
    p = specific if (specific and specific.exists()) else state.OUTPUT.parent / "data" / "strategy.json"
    if not p.exists():
        return cfg
    try:
        with open(p, encoding="utf-8") as f:
            s = json.load(f)
        extra = [str(x) for x in s.get("boost_keywords", []) if str(x).strip()]
        if not extra:
            return cfg
        out = dict(cfg)
        out["boost_keywords"] = list(
            dict.fromkeys(list(cfg.get("boost_keywords", [])) + extra)
        )
        log(f"strategy se {len(extra)} keywords add hue")
        return out
    except Exception:
        return cfg


def pick(cfg, n=5):
    cfg = _with_strategy(cfg)
    geo = cfg.get("geo", "US")
    items = []
    for name, fn in (
        ("trends", fetch_google_trends),
        ("news", fetch_google_news),
        ("niche", fetch_niche_news),
    ):
        try:
            got = fn(geo, limit=30)
            log(f"{name} {geo}: {len(got)} items mile")
            items += got
        except Exception as e:
            log(f"{name} fail: {e}")

    seen = set()
    uniq = []
    for it in items:
        key = _norm(it.get("title"))
        if not key or key in seen:
            continue
        seen.add(key)
        if blocked(it.get("title")):
            continue
        uniq.append(it)

    if not uniq:
        uniq = [
            {"title": t, "traffic": None, "pub": None, "news": [], "source": "fallback"}
            for t in cfg.get("fallback_topics", [])
        ]
        log("Sab topics filter ho gaye -> fallback topics use ho rahe hain")

    return rank(uniq, cfg)[:n]
