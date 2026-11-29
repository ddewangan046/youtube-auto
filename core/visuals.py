"""Visuals — multi-source, free, mostly key-less.

Priority:
  1. Pexels        (key, best stock)        [optional]
  2. Pixabay       (key, stock)             [optional]
  3. Wikimedia Commons video/image (no key)  -> archive paintings, engravings, maps
  4. Openverse image (no key)                -> museums, Flickr CC
  5. Procedural cinematic background         -> always works
"""
import hashlib
import json
import os
import random
import re
import time
from collections import Counter

import requests
from PIL import Image, ImageDraw, ImageFilter

from .utils import ensure_dir, log

UA = {
    "User-Agent": (
        "youtube-auto/1.0 (documentary video project; "
        "contact: harmesh@example.com) python-requests"
    )
}
PEXELS_URL = "https://api.pexels.com/videos/search"
PIXABAY_URL = "https://pixabay.com/api/videos/"
WIKI_API = "https://commons.wikimedia.org/w/api.php"
OPENVERSE_URL = "https://api.openverse.org/v1/images/"
MET_SEARCH = "https://collectionapi.metmuseum.org/public/collection/v1.1/search"
MET_OBJECT = "https://collectionapi.metmuseum.org/public/collection/v1/objects/{}"
WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"

SESSION = requests.Session()
SESSION.headers.update(UA)

CACHE_TTL = 7 * 24 * 3600
_last_wiki = [0.0]

HISTORIC_HINTS = (
    "painting", "engraving", "portrait", "map", "photograph", "lithograph",
    "illustration", "drawing", "etching", "woodcut", "sketch", "manuscript",
)
MODERN_BAD = (
    "highway", "road", "car ", "automobile", "train station", "airport",
    "airplane", "skyscraper", "modern", "21st century", "electric",
    "factory", "subway", "motorcycle", "truck", "shopping", "skyline",
    "traffic", "bus stop", "camera", "computer", "cell phone",
)


def _env_key(cfg, name):
    return (cfg.get(name.lower()) or os.environ.get(name, "")).strip()


def _throttle(min_gap=1.1):
    wait = _last_wiki[0] + min_gap - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_wiki[0] = time.monotonic()


def _get(url, params=None, headers=None, tries=3, timeout=40):
    """GET with 429/5xx backoff."""
    last = None
    for i in range(tries):
        try:
            r = SESSION.get(url, params=params, headers=headers, timeout=timeout)
            if r.status_code in (429, 500, 502, 503, 504):
                last = requests.HTTPError(f"{r.status_code} {url[:60]}")
                time.sleep(2 + i * 4)
                continue
            r.raise_for_status()
            return r
        except Exception as e:
            last = e
            time.sleep(1.5 + i * 2)
    raise last


def _json_cached(url, params, cache, ttl=CACHE_TTL):
    key = hashlib.md5((url + json.dumps(params, sort_keys=True)).encode()).hexdigest()
    p = os.path.join(cache, "search_" + key + ".json")
    if os.path.exists(p) and (time.time() - os.path.getmtime(p)) < ttl:
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    data = _get(url, params=params).json()
    try:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception:
        pass
    return data


# ---------------- Pexels / Pixabay ----------------

def _pexels(query, key, per_page=8):
    r = _get(
        PEXELS_URL,
        params={"query": query, "orientation": "landscape", "per_page": per_page, "size": "medium"},
        headers={"Authorization": key},
    )
    out = []
    for v in r.json().get("videos", []):
        files = [f for f in v.get("video_files", []) if f.get("link")]
        hd = [f for f in files if (f.get("width") or 0) >= 1920]
        for f in sorted(hd or files, key=lambda f: (f.get("width") or 0))[:1]:
            out.append({"url": f["link"], "kind": "video"})
    return out


def _pixabay(query, key, per_page=8):
    r = _get(
        PIXABAY_URL,
        params={"key": key, "q": query, "video_type": "film", "per_page": per_page, "safesearch": "true"},
    )
    out = []
    for hit in r.json().get("hits", []):
        vids = hit.get("videos", {})
        for size in ("large", "medium", "small"):
            v = vids.get(size) or {}
            if v.get("url"):
                out.append({"url": v["url"], "kind": "video"})
                break
    return out


# ---------------- Wikimedia Commons ----------------

def _wikimedia(query, kind, cache, limit=8):
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": f"filetype:{kind} {query}",
        "gsrnamespace": "6",
        "gsrlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|size|mime",
        "iiurlwidth": "1920",
    }
    _throttle()
    data = _json_cached(WIKI_API, params, cache)
    out = []
    for p in data.get("query", {}).get("pages", {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        out.append(
            {
                "title": p.get("title"),
                "url": ii.get("url"),
                "thumb": ii.get("thumburl"),
                "mime": ii.get("mime") or "",
                "width": ii.get("width") or 0,
                "height": ii.get("height") or 0,
                "size": ii.get("size") or 0,
            }
        )
    return out


# ---------------- Openverse ----------------

def _openverse(query, cache, limit=10):
    params = {"q": query, "page_size": limit, "size": "large", "aspect_ratio": "wide"}
    data = _json_cached(OPENVERSE_URL, params, cache)
    return data.get("results", [])


# ---------------- helpers ----------------

def _download(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 50_000:
        return dest
    r = _get(url, timeout=180)
    tmp = dest + ".part"
    with open(tmp, "wb") as f:
        for chunk in r.iter_content(1 << 20):
            f.write(chunk)
    os.replace(tmp, dest)
    return dest


def _cache(cache, url, ext):
    return os.path.join(cache, hashlib.md5(url.encode()).hexdigest() + ext)


def _simplify(q):
    parts = q.split()
    return " ".join(parts[:4]) if len(parts) > 4 else q


def _is_historic(q):
    ql = q.lower()
    return any(h in ql for h in HISTORIC_HINTS) or any(c.isdigit() for c in ql)


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def make_bg(query, cfg, out, seed=0, w=1920, h=1080):
    rnd = random.Random(seed)
    colors = [_hex(c) for c in cfg.get("colors", ["#0a1428", "#123055", "#f0a500"])]
    top, bottom, accent = colors[0], colors[1], colors[-1]

    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=_lerp(top, bottom, y / h))

    layer = Image.new("RGB", (w, h), (0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for _ in range(36):
        r = rnd.randint(int(w * 0.02), int(w * 0.12))
        x, y = rnd.randint(-r, w + r), rnd.randint(-r, h + r)
        a = rnd.randint(12, 55)
        ld.ellipse([x - r, y - r, x + r, y + r], fill=tuple(int(c * a / 255) for c in accent))
    layer = layer.filter(ImageFilter.GaussianBlur(70))
    img = Image.blend(img, layer, 0.35)

    noise = Image.effect_noise((w, h), 18).convert("RGB")
    img = Image.blend(img, noise, 0.05)

    img.save(out, quality=92)
    return out


# ---------------- main ----------------

def _credit(cache, path, info):
    """Source/license registry har downloaded asset ke liye."""
    p = os.path.join(cache, "CREDITS.json")
    d = {}
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            d = {}
    d[os.path.basename(path)] = info
    try:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _img_ok(path):
    """Scan/book page/बहुत पतली image reject karo."""
    try:
        im = Image.open(path).convert("RGB")
    except Exception:
        return False
    w, h = im.size
    if w < 1200:
        return False
    ar = w / max(1, h)
    if ar > 2.7 or ar < 0.72:
        return False

    small = im.resize((180, max(1, int(180 / ar))))
    px = list(small.getdata())
    n = len(px)
    if not n:
        return False

    white = sum(1 for p in px if p[0] > 232 and p[1] > 232 and p[2] > 232)
    if white / n > 0.30:
        return False

    # scan color-bar: top strip me bahut si saturated hues
    top_h = max(2, int(small.size[1] * 0.02))
    strip = [px[y * small.size[0] + x] for y in range(top_h) for x in range(small.size[0])]
    vivid = sum(1 for p in strip if max(p) - min(p) > 95)
    if strip and vivid / len(strip) > 0.45:
        return False
    return True


def _title_score(title):
    t = (title or "").lower()
    good = ("painting", "engraving", "map", "portrait", "print", "drawing",
            "lithograph", "etching", "woodcut", "illustration", "photograph")
    bad = ("logo", "icon", "diagram", "chart", "graph", "cover", "poster", "book")
    return (2 if any(g in t for g in good) else 0) - (3 if any(b in t for b in bad) else 0)


def _autocrop(path):
    """Painting frame / scan border hatao (edge spike detect karke)."""
    try:
        im = Image.open(path).convert("RGB")
    except Exception:
        return path
    w, h = im.size
    g = im.convert("L")
    sw = 400
    sh = max(1, int(sw * h / w))
    sm = g.resize((sw, sh))
    px = sm.load()

    def rowdiff(y):
        a, b = int(sw * 0.08), int(sw * 0.92)
        return sum(abs(px[x, y] - px[x, y - 1]) for x in range(a, b)) / (b - a)

    def coldiff(x):
        a, b = int(sh * 0.08), int(sh * 0.92)
        return sum(abs(px[x, y] - px[x - 1, y]) for y in range(a, b)) / (b - a)

    def edge(profile, limit):
        vals = [v for v, _ in profile]
        if not vals:
            return 0
        vals_sorted = sorted(vals)
        med = vals_sorted[len(vals_sorted) // 2] or 1
        best, pos = max(profile)
        if best < med * 3.0 or pos < 2:
            return 0
        return pos

    lim_y = max(3, int(sh * 0.16))
    lim_x = max(3, int(sw * 0.16))

    top = edge([(rowdiff(y), y) for y in range(1, lim_y)], lim_y)
    bottom = edge([(rowdiff(sh - y), y) for y in range(1, lim_y)], lim_y)
    left = edge([(coldiff(x), x) for x in range(1, lim_x)], lim_x)
    right = edge([(coldiff(sw - x), x) for x in range(1, lim_x)], lim_x)

    if not any((top, bottom, left, right)):
        return path

    sx, sy = w / sw, h / sh
    box = (
        int(left * sx),
        int(top * sy),
        w - int(right * sx),
        h - int(bottom * sy),
    )
    if box[2] - box[0] < w * 0.6 or box[3] - box[1] < h * 0.6:
        return path

    out = os.path.splitext(path)[0] + "_c.jpg"
    im.crop(box).save(out, quality=94)
    return out


def _try_stock(query, cfg, cache):
    pkey = _env_key(cfg, "PEXELS_API_KEY")
    if pkey:
        try:
            for v in _pexels(query, pkey):
                p = _download(v["url"], _cache(cache, v["url"], ".mp4"))
                _credit(cache, p, {"source": "pexels", "license": "Pexels License", "page": v["url"]})
                return p, "video", "pexels"
        except Exception as e:
            log(f"pexels fail '{query}': {type(e).__name__}")

    bkey = _env_key(cfg, "PIXABAY_API_KEY")
    if bkey:
        try:
            for v in _pixabay(query, bkey):
                p = _download(v["url"], _cache(cache, v["url"], ".mp4"))
                _credit(cache, p, {"source": "pixabay", "license": "Pixabay License", "page": v["url"]})
                return p, "video", "pixabay"
        except Exception as e:
            log(f"pixabay fail '{query}': {type(e).__name__}")
    return None


def _try_wikimedia(query, cache, used, want_video, historic=False):
    if want_video:
        try:
            for v in _wikimedia(query, "video", cache):
                if not v["url"] or v["size"] > 60_000_000 or v["width"] < 1280:
                    continue
                if v["url"] in used or os.path.basename(v["url"]) in used:
                    continue
                ext = os.path.splitext(v["url"])[1].lower() or ".webm"
                p = _download(v["url"], _cache(cache, v["url"], ext))
                _credit(cache, p, {
                    "source": "wikimedia", "title": v.get("title"),
                    "page": "https://commons.wikimedia.org/wiki/" + str(v.get("title") or "").replace(" ", "_"),
                    "license": "see Commons file page",
                })
                return p, "video", "wikimedia"
        except Exception as e:
            log(f"wikimedia video fail '{query}': {type(e).__name__}")

    try:
        cands = [
            im for im in _wikimedia(query, "image", cache)
            if im["url"] and im["width"] >= 1200 and im["url"] not in used
            and os.path.basename(im["url"]) not in used
            and _modern_ok(im.get("title"), historic)
        ]
        cands.sort(key=lambda im: (im["width"] <= im["height"], -_title_score(im.get("title")), -im["width"]))
        for im in cands:
            url = im.get("thumb") or im["url"]
            p = _download(url, _cache(cache, url, ".jpg"))
            p = _autocrop(p)
            if _img_ok(p):
                page = "https://commons.wikimedia.org/wiki/" + str(im.get("title") or "").replace(" ", "_")
                _credit(cache, p, {
                    "source": "wikimedia", "title": im.get("title"),
                    "page": page, "license": "see Commons file page",
                })
                return p, "image", "wikimedia-img"
    except Exception as e:
        log(f"wikimedia image fail '{query}': {type(e).__name__}")
    return None


def _try_openverse(query, cache, used, historic=False):
    try:
        cands = [
            im for im in _openverse(query, cache)
            if (im.get("width") or 0) >= 1200
            and im.get("url")
            and im["url"] not in used
            and os.path.basename(im["url"]) not in used
            and _modern_ok(im.get("title"), historic)
        ]
        cands.sort(key=lambda im: (im["width"] <= (im.get("height") or 1), -im["width"]))
        for im in cands:
            p = _download(im["url"], _cache(cache, im["url"], ".jpg"))
            p = _autocrop(p)
            if _img_ok(p):
                _credit(cache, p, {
                    "source": "openverse",
                    "title": im.get("title"),
                    "creator": im.get("creator"),
                    "page": im.get("foreign_landing_url"),
                    "license": im.get("license"),
                })
                return p, "image", "openverse"
    except Exception as e:
        log(f"openverse fail '{query}': {type(e).__name__}")
    return None


def _met_images(query, cache):
    """Met Museum Open Access — CC0, no key. Historical art/objects."""
    data = _json_cached(
        MET_SEARCH, {"q": query, "hasImages": "true", "limit": 12}, cache
    )
    out = []
    for oid in (data.get("objectIDs") or [])[:8]:
        try:
            obj = _json_cached(MET_OBJECT.format(oid), {}, cache)
            if not obj.get("isPublicDomain"):
                continue
            url = obj.get("primaryImageSmall") or obj.get("primaryImage")
            if not url:
                continue
            out.append({
                "url": url, "title": obj.get("title"),
                "creator": obj.get("artistDisplayName"),
                "page": obj.get("objectURL"), "license": "CC0 (Met Open Access)",
            })
        except Exception:
            continue
    return out


def _wiki_images(query, cache):
    """Wikipedia page images — no key, CC BY-SA / public domain."""
    s = _json_cached(
        WIKIPEDIA_API,
        {"action": "query", "format": "json", "list": "search",
         "srsearch": query, "srlimit": 6},
        cache,
    )
    titles = [r["title"] for r in (s.get("query") or {}).get("search", [])]
    if not titles:
        return []
    p = _json_cached(
        WIKIPEDIA_API,
        {"action": "query", "format": "json", "titles": "|".join(titles),
         "prop": "pageimages", "pithumbsize": 1600},
        cache,
    )
    out = []
    for page in (p.get("query") or {}).get("pages", {}).values():
        thumb = (page.get("thumbnail") or {}).get("source")
        if not thumb:
            continue
        title = page.get("title") or ""
        out.append({
            "url": thumb, "title": title, "creator": "",
            "page": "https://en.wikipedia.org/wiki/" + title.replace(" ", "_"),
            "license": "Wikipedia — dekh licence file page par",
        })
    return out


def _try_online(query, cache, used, historic=False, name="met"):
    """Free online source — no key, CC0/CC. Download + license registry."""
    finder = {"met": _met_images, "wiki": _wiki_images}[name]
    try:
        for im in finder(query, cache):
            url = im.get("url")
            if not url or url in used or os.path.basename(url) in used:
                continue
            if not _modern_ok(im.get("title"), historic):
                continue
            p = _download(url, _cache(cache, url, ".jpg"))
            p = _autocrop(p)
            if _img_ok(p):
                _credit(cache, p, {
                    "source": name, "title": im.get("title"),
                    "creator": im.get("creator"), "page": im.get("page"),
                    "license": im.get("license"),
                })
                return p, "image", name
    except Exception as e:
        log(f"{name} fail '{query}': {type(e).__name__}")
    return None


def _variants(query, alt, historic=False):
    """Search queries — full, alt, aur chhote variants (Commons literal match)."""
    q = (query or "").strip()
    out = []
    for x in (q, (alt or "").strip()):
        if x and x not in out:
            out.append(x)

    words = q.split()
    if len(words) > 3:
        for n in (4, 3):
            for v in (" ".join(words[:n]), " ".join(words[-n:])):
                if v and v not in out:
                    out.append(v)

    if historic:
        safe = []
        for v in out:
            safe.append(v)
            if not any(h in v.lower() for h in HISTORIC_HINTS):
                sv = v + " painting"
                if sv not in safe:
                    safe.append(sv)
        out = safe
    return out


def _modern_ok(title, historic):
    if not historic:
        return True
    t = " " + (title or "").lower() + " "
    return not any(w in t for w in MODERN_BAD)


def _fetch(query, cfg, cache, used):
    """Ek query ke liye pehla valid visual."""
    historic = _is_historic(query)
    got = (
        _try_stock(query, cfg, cache)
        or _try_online(query, cache, used, historic, name="met")
        or _try_wikimedia(query, cache, used, not historic, historic)
        or _try_openverse(query, cache, used, historic)
        or _try_online(query, cache, used, historic, name="wiki")
    )
    return got


HI_EN = {
    "समुद्र": "ocean", "समंदर": "ocean", "सागर": "ocean", "अरब सागर": "arabian sea",
    "लहर": "wave", "तूफान": "storm", "आंधी": "storm", "दलदल": "swamp",
    "खुदाई": "excavation", "पुरातत्व": "archaeology", "पुरातत्वविद": "archaeologist",
    "मंदिर": "temple", "मूर्ति": "statue", "जहाज": "ship", "जहाज़": "ship",
    "नाव": "boat", "पत्थर": "stone", "सिक्का": "coin", "सिक्के": "coins",
    "ग्रंथ": "manuscript", "पांडुलिपि": "manuscript", "डूबी": "submerged",
    "गोताखोर": "diver", "वैज्ञानिक": "scientist", "नगरी": "city", "शहर": "city",
    "किला": "fort", "दीवार": "wall", "दीवारें": "walls", "खंडहर": "ruins",
    "अवशेष": "remains", "बंदरगाह": "harbour", "कृष्ण": "krishna",
    "द्वारका": "dwarka", "महाभारत": "mahabharata", "जंगल": "forest",
    "आग": "fire", "बारिश": "rain", "सूर्य": "sun", "चाँद": "moon",
}


STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "then",
    "were", "was", "have", "has", "had", "their", "his", "her", "they",
    "been", "more", "but", "not", "all", "one", "two", "over", "under",
    "after", "before", "when", "what", "where", "who", "how", "said",
    "according", "likely", "could", "would", "should", "very", "about",
    "के", "की", "कि", "और", "में", "से", "पर", "था", "थी", "थे", "है", "हैं",
    "एक", "दो", "तो", "भी", "जो", "क्या", "कहाँ", "जब", "तब", "उस", "इस",
}
VISUAL_HINTS = (
    "armada", "hurricane", "storm", "swamp", "swamp", "dig", "excavat",
    "archaeolog", "shipwreck", "ocean", "sea", "wave", "coast", "forest",
    "fire", "baby", "birth", "map", "letter", "skeleton", "gold", "temple",
    "coin", "fort", "palisade", "settler", "sail", "stormy", "underwater",
    "जहाज़", "समंदर", "तूफान", "दलदल", "खुदाई", "पुरातत्व", "खंडहर", "मंदिर",
)


def _narration_queries(scene, base, n):
    """Narration के महत्वपूर्ण शब्दों से visual queries — scene के moment से match."""
    text = scene.get("narration") or ""
    # Devanagari शब्द English archive search में काम नहीं करते — Hindi cue का
    # English equivalents से mappings करो, बाकी Latin शब्द जैसे हैं वैसे रखो.
    raw = re.findall(r"[A-Za-z][A-Za-z'-]{3,}|[\u0900-\u097F]{3,}", text.lower())
    words = []
    for w in raw:
        if w.isascii():
            words.append(w)
            continue
        hit = next(
            (en for hi, en in HI_EN.items() if w.startswith(hi) or hi.startswith(w)),
            None,
        )
        if hit:
            words.append(hit)
            words.extend(hit.split())
    freq = Counter(
        w for w in words
        if w not in STOP_WORDS and len(w) > 3
    )
    ranked = [w for w, _ in freq.most_common(30)]
    cues = [
        w for w in ranked
        if any(h in w for h in VISUAL_HINTS)
    ]
    picked = []
    for w in cues + ranked:
        if w not in picked:
            picked.append(w)
        if len(picked) >= n:
            break

    seed = " ".join((base or "cinematic documentary").split()[:2])
    out = []
    for w in picked:
        q = f"{seed} {w}"
        if q not in out:
            out.append(q)
    return out


def _fetch_many(query, alt, cfg, cache, used, n, extras=None):
    """Ek scene ke liye alag-alag visuals (cut density badhane ke liye)."""
    out = []
    seen_q, seen_file = set(), set()
    base = _variants(query, alt, _is_historic(query))
    extra = [q for q in (extras or []) if q not in base]
    # Interleave: base query, narration cue, base variant, narration cue...
    # warna narration-matched queries lambi variant list ke andar dab jati hain.
    queries = []
    for i in range(max(len(base), len(extra))):
        if i < len(base) and base[i] not in queries:
            queries.append(base[i])
        if i < len(extra) and extra[i] not in queries:
            queries.append(extra[i])
    for q in queries[:n + 6]:
        if q in seen_q:
            continue
        seen_q.add(q)
        got = _fetch(q, cfg, cache, used)
        if not got:
            continue
        src, kind, source = got
        base = os.path.basename(src)
        if base in seen_file:
            continue
        seen_file.add(base)
        used.add(base)
        out.append({"src": src, "kind": kind, "source": source, "query": q})
        if len(out) >= n:
            break
    return out


def prepare(scenes, cfg, workdir, fast=False, durations=None):
    """Returns scene-wise list of visuals: [[{src,kind,source,query}, ...], ...]."""
    cache = ensure_dir(os.path.join(cfg["root"], "assets", "cache"))
    w, h = (1280, 720) if fast else (1920, 1080)
    per_scene = max(1, int(cfg.get("visuals_per_scene", 2)))
    out, used = [], set()

    for i, sc in enumerate(scenes):
        q = (sc.get("visual") or "cinematic documentary").strip()
        alt = (sc.get("visual_alt") or "").strip()
        extras = _narration_queries(sc, q, per_scene)
        got = _fetch_many(q, alt, cfg, cache, used, per_scene, extras=extras)

        if not got:
            src = make_bg(q, cfg, os.path.join(workdir, f"bg_{i:02d}.jpg"), seed=i, w=w, h=h)
            got = [{"src": src, "kind": "image", "source": "procedural", "query": q}]

        out.append(got)
        log(f"visual {i + 1}/{len(scenes)}: {len(got)} clips <- {got[0]['query']}")

    return out
