"""লোকাল স্ক্র্যাপার (আপনার বাংলাদেশি IP থেকে চালানোর জন্য)।
GitHub-এর বিদেশি সার্ভার যে সাইটগুলো 403 দিয়ে আটকে দেয়, সেগুলো থেকে খবর এনে
data/local_feed.json ফাইলে জমা করে ও GitHub-এ পুশ করে।

এই স্ক্রিপ্ট কখনোই সরাসরি Facebook-এ পোস্ট করে না —
ফলে একই খবর দুইবার পোস্ট হওয়ার ঝুঁকি শূন্য (একমাত্র GitHub bot state.json মিলিয়ে পোস্ট করে)।

ব্যবহার:
  python bot/local_scraper.py            শুধু লোকালভাবে data/local_feed.json আপডেট
  python bot/local_scraper.py --push     আপডেট করে GitHub-এ পুশ
"""
import json, os, random, subprocess, sys, time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, sources as S, editorial as ED

FEED_PATH = os.path.join(C.ROOT, "data", "local_feed.json")

# যে সাইটগুলো GitHub সার্ভারের বিদেশি IP থেকে সাধারণত 403 দেয় বা পুরোনো RSS দেয়
DEFAULT_LOCAL_ONLY = {
    "ittefaq_en", "ittefaq", "samakal", "bdpratidin", "kalerkantho",
    "jugantor", "dhakatribune", "banglatribune", "banglanews24",
    "ntvbd", "dailystar",
}


def load_existing():
    try:
        with open(FEED_PATH, encoding="utf-8") as f:
            j = json.load(f)
            return j.get("items") if isinstance(j, dict) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def _check_cooldown(min_gap_minutes):
    """একই IP থেকে বারবার চালিয়ে স্প্যাম হওয়া রোধ করে।"""
    try:
        with open(FEED_PATH, encoding="utf-8") as f:
            upd = (json.load(f) or {}).get("updated_at") or ""
        if upd:
            last = datetime.fromisoformat(upd.replace("Z", "+00:00"))
            mins = (C.now_utc() - last).total_seconds() / 60.0
            if mins < min_gap_minutes:
                return False, max(1, int(min_gap_minutes - mins))
    except (FileNotFoundError, json.JSONDecodeError, ValueError):
        pass
    return True, 0


def run_scrape(push=False, include_all=False, force=False):
    cfg = C.load_config()
    state = C.load_state()
    min_gap = int(cfg.get("local_cooldown_minutes", 45))
    if not force:
        ok, wait_m = _check_cooldown(min_gap)
        if not ok:
            print("IP সুরক্ষার জন্য বিরতি চলছে — আরও প্রায় %d মিনিট পর চালান। (জোর করে চালাতে --force দিন)" % wait_m)
            return
    ratio = float(cfg.get("similar_title_ratio", 0.48))
    max_age = int(cfg.get("max_age_hours", 12))
    cutoff = C.now_utc() - timedelta(hours=max_age)
    lang_mode = cfg.get("language_mode", "bn")
    disabled = set(cfg.get("disabled_sources") or [])
    local_ids = set(cfg.get("local_scraper_sources") or [])
    use_filter = bool(local_ids) and not include_all
    per_src = min(int(cfg.get("local_per_source", 4)), 4)
    total_cap = int(cfg.get("local_max_articles_per_run", 40))

    # আগে জমে থাকা তাজা আইটেম রাখো (ডুপ্লিকেট ও Google News লিংক বাদে)
    kept = []
    for it in load_existing():
        if "news.google.com" in str(it.get("link", "")):
            continue
        try:
            pub = datetime.fromisoformat(str(it.get("published", "")).replace("Z", "+00:00"))
            if pub < cutoff:
                continue
        except ValueError:
            continue
        if C.is_seen(state, it.get("link", ""), it.get("title", ""), ratio):
            continue
        if not any(C.norm_url(it.get("link")) == C.norm_url(u.get("link")) or C.similar(it.get("title", ""), u.get("title", ""), ratio) for u in kept):
            kept.append(it)

    added = 0
    blocked_now = []
    sources = list(cfg.get("sources", []))
    random.shuffle(sources)
    for idx, src in enumerate(sources):
        if added >= total_cap:
            print("এই রানের নিরাপদ সীমা (%dটি) পূর্ণ হয়েছে — বাকিগুলো পরের রানে নেওয়া হবে।" % total_cap)
            break
        sid = src["id"]
        if sid in disabled:
            continue
        if use_filter and sid not in local_ids:
            continue
        if idx > 0:
            time.sleep(random.uniform(2.5, 4.5))  # সাইট থেকে সাইটে নিরাপদ বিরতি
        print("স্ক্র্যাপ হচ্ছে:", src["name"], "(" + sid + ") ...")
        items, tries = S.fetch_source(src, timeout=20, scrape_max=min(int(cfg.get("scrape_max_articles", 8)), 6), allow_google_news=False)
        if not items:
            last_st = tries[-1].get("status") if tries else None
            if last_st in (403, 429, 503):
                blocked_now.append(sid)
                print("  -> HTTP %s (সুরক্ষিতভাবে এড়িয়ে যাওয়া হলো — পুনরায় চেষ্টা নয়)" % last_st)
            else:
                print("  -> পাওয়া যায়নি:", last_st or "-")
            continue
        got = 0
        for it in sorted(items, key=lambda x: x["published"] or C.now_utc(), reverse=True):
            if got >= per_src or added >= total_cap:
                break
            pub = it.get("published")
            if not pub or pub < cutoff:
                continue
            title = (it.get("title") or "").strip()
            link = (it.get("link") or "").strip()
            if not title or not link:
                continue
            if not ED.matches_language(title, it.get("description", ""), lang_mode):
                continue
            blk, _ = ED.is_blocked(cfg, title, it.get("description", ""))
            if blk:
                continue
            if cfg.get("skip_low_value", True) and ED.is_low_value(title, it.get("description", "")):
                continue
            # ডুপ্লিকেট চেক: state.json + আগের local_feed + এই ব্যাচ
            if C.is_seen(state, link, title, ratio):
                continue
            if any(C.norm_url(link) == C.norm_url(u.get("link")) or C.similar(title, u.get("title", ""), ratio) for u in kept):
                continue
            # আর্টিকেল পেজে নিরাপদ বিরতি রেখে যাওয়া (একবারে ঝড় নয়)
            time.sleep(random.uniform(1.5, 3.0))
            is_gnews = "news.google.com/" in link
            meta = {} if is_gnews else S.article_meta(link, timeout=20)
            img = meta.get("image") or it.get("image") or ""
            if "lh3.googleusercontent.com" in img:
                img = ""
            if not img and not cfg.get("allow_text_card", True):
                continue
            desc = (meta.get("description") or it.get("description") or "")[:400]
            if "comprehensive up-to-date news coverage" in desc.lower():
                desc = ""
            kept.append({
                "title": title,
                "link": link,
                "source": src["name"],
                "source_id": sid,
                "published": pub.astimezone(timezone.utc).isoformat(),
                "image": img,
                "description": desc,
                "body": (meta.get("body") or "")[:1200],
            })
            got += 1
            added += 1
        print("  -> নতুন যোগ হলো:", got)

    # নতুন থেকে পুরোনো সাজানো, সর্বোচ্চ ১২০টি রাখা
    kept.sort(key=lambda x: x.get("published", ""), reverse=True)
    kept = kept[:120]
    os.makedirs(os.path.dirname(FEED_PATH), exist_ok=True)
    with open(FEED_PATH, "w", encoding="utf-8") as f:
        json.dump({"updated_at": C.now_utc().isoformat(), "items": kept}, f, ensure_ascii=False, indent=2)
    print("মোট local_feed.json আইটেম:", len(kept), "(এই রানে নতুন:", added, ")")

    if push:
        git_push_feed()


def git_push_feed():
    def g(*args, check=True):
        return subprocess.run(["git", *args], cwd=C.ROOT, check=check, capture_output=True, text=True)
    g("pull", "--rebase", "-q", "origin", "main", check=False)
    g("add", "data/local_feed.json")
    diff = g("diff", "--cached", "--quiet", "--", "data/local_feed.json", check=False)
    if diff.returncode == 0:
        print("কোনো নতুন পরিবর্তন নেই — পুশ করা হলো না।")
        return
    g("commit", "-q", "-m", "Update local_feed.json from local scraper", "--", "data/local_feed.json")
    r = g("push", "-q", "origin", "main", check=False)
    if r.returncode == 0:
        print("✅ GitHub-এ data/local_feed.json সফলভাবে পুশ হয়েছে!")
    else:
        print("❌ Git push ব্যর্থ:", r.stderr.strip())


if __name__ == "__main__":
    do_push = "--push" in sys.argv
    do_all = "--all" in sys.argv
    do_force = "--force" in sys.argv
    run_scrape(push=do_push, include_all=do_all, force=do_force)
