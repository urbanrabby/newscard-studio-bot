"""সাধারণ সহায়ক ফাংশন: কনফিগ, স্টেট, তারিখ, শিরোনাম মেলানো।"""
import json, os, re, unicodedata, html
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_PATH = os.path.join(ROOT, "data", "state.json")
DHAKA = timezone(timedelta(hours=6))
UA = "Mozilla/5.0 (compatible; NewsCardBot/1.0; +https://github.com)"


def load_config():
    with open(os.path.join(ROOT, "bot", "config.json"), encoding="utf-8") as f:
        return json.load(f)


def now_utc():
    return datetime.now(timezone.utc)


def dhaka_today():
    return datetime.now(DHAKA).strftime("%Y-%m-%d")


def load_state():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            s = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        s = {}
    s.setdefault("seen_urls", {})      # লিংক -> সময়
    s.setdefault("seen_titles", [])    # [স্বাভাবিক শিরোনাম, সময়]
    s.setdefault("daily", {})          # তারিখ -> {cards, posted}
    s.setdefault("pending", {})        # issue নম্বর -> কার্ডের তথ্য
    s.setdefault("posted", [])         # সর্বশেষ পোস্টের তালিকা
    return s


def save_state(s):
    cutoff = (now_utc() - timedelta(days=30)).isoformat()
    s["seen_urls"] = {u: t for u, t in s["seen_urls"].items() if t >= cutoff}
    s["seen_titles"] = [x for x in s["seen_titles"] if x[1] >= cutoff][-3000:]
    keep = sorted(s["daily"])[-10:]
    s["daily"] = {k: s["daily"][k] for k in keep}
    posted_cut = (now_utc() - timedelta(days=90)).isoformat()
    s["posted"] = [p for p in s["posted"] if (p.get("at") or "") >= posted_cut][-200:]
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=1, sort_keys=True)


def clean_title(t):
    t = html.unescape(re.sub(r"<[^>]+>", "", t or ""))
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s*[|\-–—]\s*(প্রথম আলো|Prothom Alo|The Daily Star|Dhaka Tribune|bdnews24\.com|বাংলা ট্রিবিউন|জাগো নিউজ.*|ইত্তেফাক|সমকাল|যুগান্তর|কালের কণ্ঠ)\s*$", "", t, flags=re.I)
    if len(t) > 150:
        t = t[:147].rstrip() + "…"
    return t


def norm_url(u):
    u = (u or "").strip()
    u = re.sub(r"[?#].*$", "", u)
    u = re.sub(r"^https?://(www\.)?", "", u, flags=re.I)
    return u.rstrip("/").lower()


def tokens(title):
    s = "".join(" " if unicodedata.category(c)[0] in "PSZ" else c for c in (title or "").lower())
    # সাধারণ সংযোজক শব্দ বাদ দিয়ে মূল শব্দের ওপর তুলনা
    stop = {"ও", "এবং", "করে", "হয়েছে", "হয়েছে", "হবে", "থেকে", "জন্য", "নিয়ে", "নিয়ে", "কিন্তু", "আর", "এই", "ওই", "বলেন", "জানান", "the", "and", "for", "with", "from", "in", "on", "to", "of", "is", "are", "at", "by"}
    raw = {w for w in s.split() if len(w) > 1}
    filtered = {w for w in raw if w not in stop}
    return filtered if len(filtered) >= 2 else raw


def norm_title(title):
    return " ".join(sorted(tokens(title)))


def similar(a, b, ratio):
    ta = a if isinstance(a, set) else tokens(a)
    tb = b if isinstance(b, set) else tokens(b)
    if not ta or not tb:
        return False
    inter = len(ta & tb)
    if inter == 0:
        return False
    # ১. Jaccard অনুপাত
    if inter / len(ta | tb) >= ratio:
        return True
    # ২. ছোট শিরোনাম যদি বড় শিরোনামের ৭৫%+ অংশ জুড়ে থাকে (ভিন্ন সাইটের একই খবর ধরার জন্য)
    min_len = min(len(ta), len(tb))
    if min_len >= 3 and inter / min_len >= 0.75:
        return True
    return False


def is_seen(state, url, title, ratio):
    nu = norm_url(url)
    if nu and nu in state["seen_urls"]:
        return True
    # অপেক্ষমাণ (pending) ও পোস্ট হওয়া (posted) তালিকাতেও চেক করা
    for p in (state.get("pending") or {}).values():
        if nu and norm_url(p.get("link")) == nu:
            return True
        if similar(p.get("title", ""), title, ratio):
            return True
    for p in (state.get("posted") or []):
        if nu and norm_url(p.get("link")) == nu:
            return True
        if similar(p.get("title", ""), title, ratio):
            return True
    nt = norm_title(title)
    tt = tokens(title)
    for old, _ in state["seen_titles"]:
        if old == nt:
            return True
        if similar(set(old.split()), tt, ratio):
            return True
    return False


def mark_seen(state, url, title):
    ts = now_utc().isoformat()
    state["seen_urls"][norm_url(url)] = ts
    state["seen_titles"].append([norm_title(title), ts])


def day(state):
    return state["daily"].setdefault(dhaka_today(), {"cards": 0, "posted": 0})
