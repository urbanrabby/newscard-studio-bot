"""সিস্টেমের মূল প্রোগ্রাম।
  python bot/main.py prepare        নতুন খবর খুঁজে কার্ড বানায় (approve মোডে Issue, auto মোডে সরাসরি পোস্ট)
  python bot/main.py review         Issue-তে approve/reject লেবেল পড়লে পোস্ট বা বাতিল
  python bot/main.py check-feeds    ১৩টি সাইটের ফিড GitHub থেকে পরীক্ষা করে রিপোর্ট দেয়
  python bot/main.py check-setup    Facebook টোকেন ও পেজ যাচাই (কিছু প্রকাশ না করে)
  python bot/main.py sample IMG     লোকাল ছবি দিয়ে নমুনা কার্ড
"""
import json, os, re, shutil, sys, tempfile, time
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, sources as S, fb, gh, cards_branch as CB, editorial as ED, telegram_bot as TG


def mode():
    m = (os.environ.get("POST_MODE") or "approve").strip().lower()
    return "auto" if m == "auto" else "approve"


def clean_desc(desc, title, max_chars=220):
    d = re.sub(r"<[^>]+>", " ", desc or "")
    d = re.sub(r"এই খবরটি পডকাস্টে শুনুন[ঃ:।]?\s*", "", d)
    d = re.sub(r"\s+", " ", d).strip()
    if not d or "comprehensive up-to-date news coverage" in d.lower():
        return ""
    if title and d.lower().startswith(title.strip().lower()):
        d = d[len(title.strip()):].lstrip(" :-–—|.,")
    if not d or len(d) < 15:
        return ""
    if len(d) > max_chars:
        cut = d[:max_chars].rsplit(" ", 1)[0]
        d = (cut if cut else d[:max_chars]).rstrip(" ,;:-–—") + "…"
    return d


def strip_hl_markers(text):
    """কার্ডের [[শব্দ]] হাইলাইট চিহ্ন মুছে পরিষ্কার টেক্সট দেয় (ক্যাপশন/শিরোনামে ব্যবহার)।"""
    return re.sub(r"\[\[([^\]]+)\]\]", r"\1", text or "").strip()


def due_scheduled_issues(state, now_dt=None):
    """যেসব অপেক্ষমাণ কার্ডের scheduled_at সময় হয়ে গেছে তাদের Issue নম্বরগুলো দেয়।"""
    now_dt = now_dt or C.now_utc()
    out = []
    for num, p in (state.get("pending") or {}).items():
        raw = (p.get("scheduled_at") or "").strip()
        if not raw:
            continue
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt <= now_dt:
                out.append(str(num))
        except ValueError:
            continue
    return out


def caption(cfg, a):
    clean = dict(a)
    for k in ("title", "_card_title"):
        if clean.get(k):
            clean[k] = strip_hl_markers(clean[k])
    return ED.build_caption(cfg, clean)


def _extract_caption_from_body(body):
    m = re.search(r"```\r?\n([\s\S]*?)\r?\n```", body or "")
    return m.group(1).strip() if m else ""


def _keep_files(pending_dict, extra=()):
    keep = set(extra)
    for p in pending_dict.values():
        if p.get("file"):
            keep.add(p["file"])
        if p.get("raw_file"):
            keep.add(p["raw_file"])
    return keep


def _load_local_feed(cfg, state, cutoff):
    """লোকাল স্ক্র্যাপার থেকে আসা data/local_feed.json আইটেম লোড করে (ডুপ্লিকেট বাদে)।"""
    path = os.path.join(C.ROOT, "data", "local_feed.json")
    try:
        with open(path, encoding="utf-8") as f:
            items = (json.load(f) or {}).get("items") or []
    except (FileNotFoundError, json.JSONDecodeError):
        return []
    disabled = set(cfg.get("disabled_sources") or [])
    out = []
    for raw in items:
        sid = raw.get("source_id", "")
        if sid in disabled:
            continue
        link = (raw.get("link") or "").strip()
        title = (raw.get("title") or "").strip()
        if not link or not title:
            continue
        pub = None
        if raw.get("published"):
            try:
                pub = datetime.fromisoformat(str(raw["published"]).replace("Z", "+00:00"))
                if pub.tzinfo is None:
                    pub = pub.replace(tzinfo=timezone.utc)
            except ValueError:
                pub = None
        if pub and pub < cutoff:
            continue
        if C.is_seen(state, link, title, cfg["similar_title_ratio"]):
            continue
        img = raw.get("image") or None
        if img and "lh3.googleusercontent.com" in img:
            img = None
        desc = raw.get("description") or ""
        if "comprehensive up-to-date news coverage" in desc.lower():
            desc = ""
        out.append({
            "title": title,
            "link": link,
            "published": pub,
            "image": img,
            "description": desc,
            "body": raw.get("body") or "",
            "source": raw.get("source") or sid or "Local",
            "source_id": sid,
            "_from_local": True,
        })
    return out


def collect(cfg, state):
    cutoff = C.now_utc() - timedelta(hours=cfg["max_age_hours"])
    per_source = []
    for src in cfg["sources"]:
        if src["id"] in cfg.get("disabled_sources", []):
            continue
        items, _ = S.fetch_source(src, scrape_max=cfg.get("scrape_max_articles", 12))
        fresh = []
        for it in sorted(items, key=lambda i: i["published"] or C.now_utc(), reverse=True)[: cfg["per_source"]]:
            if it["published"] and it["published"] < cutoff:
                continue
            if C.is_seen(state, it["link"], it["title"], cfg["similar_title_ratio"]):
                continue
            it["source"], it["source_id"] = src["name"], src["id"]
            for sep in (" | ", " - ", " – ", " — "):
                if it["title"].endswith(sep + src["name"]):
                    it["title"] = it["title"][: -len(sep + src["name"])].strip()
            fresh.append(it)
        per_source.append(fresh)
    # লোকাল স্ক্র্যাপার (data/local_feed.json) থেকে আসা খবর যুক্ত করা (ডুপ্লিকেট ফাইনাল চেক নিচে)
    local_items = _load_local_feed(cfg, state, cutoff)
    if local_items:
        print("লোকাল ফিড থেকে তাজা আইটেম:", len(local_items))
        per_source.append(local_items)
    # সব সাইট থেকে পালাক্রমে নেওয়া, যাতে একটি সাইটই সব জায়গা না নেয়
    mixed, i = [], 0
    while any(per_source):
        for lst in per_source:
            if lst:
                mixed.append(lst.pop(0))
    # একই খবর একাধিক সাইটে থাকলে একটিই রাখা (URL + Jaccard + সাবসেট ম্যাচ)
    uniq = []
    for it in mixed:
        if not any(C.similar(it["title"], u["title"], cfg["similar_title_ratio"]) or C.norm_url(it["link"]) == C.norm_url(u["link"]) for u in uniq):
            uniq.append(it)
    # মানুষের মতো ভাইরাল স্কোর দিয়ে সাজানো, ভাষা ও ব্লক-শব্দ ফিল্টার, কম মানের পোস্ট বাদ দেওয়া
    last_src = state["posted"][-1]["source"] if state.get("posted") else None
    skip_low = cfg.get("skip_low_value", True)
    min_score = int(cfg.get("min_viral_score", 25))
    lang_mode = cfg.get("language_mode", "bn")
    scored = []
    for it in uniq:
        if not ED.matches_language(it["title"], it.get("description", ""), lang_mode):
            continue
        blk, bw = ED.is_blocked(cfg, it["title"], it.get("description", ""))
        if blk:
            print("বাদ (ব্লক শব্দ '%s'):" % bw, it["title"][:50])
            C.mark_seen(state, it["link"], it["title"])
            continue
        sc, topic, brk, reason = ED.score_article(it, last_src, cfg.get("priority_topics"))
        if skip_low and topic == "low_value":
            print("বাদ (কম রিচ/বিজ্ঞাপন):", it["title"][:50])
            C.mark_seen(state, it["link"], it["title"])
            continue
        if sc < min_score:
            continue
        it["_score"], it["_topic"], it["_breaking"], it["_reason"] = sc, topic, brk, reason
        scored.append(it)
    scored.sort(key=lambda x: x["_score"], reverse=True)
    return scored


def issue_body(cfg, a, fname, safety_info=None):
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    img = "https://github.com/%s/blob/cards/cards/%s?raw=true" % (repo, fname)
    vbadge = "**ভাইরাল স্কোর:** %d/100 (%s)  \n" % (a.get("_score", 0), a.get("_reason", "সাধারণ")) if a.get("_score") else ""
    sbadge = ""
    if safety_info:
        sbadge = "**⚠️ সেফটি রিভিউ:** %s (`%s`) — অনুমোদন ছাড়া অটো-পোস্ট হয়নি  \n" % (safety_info[0], safety_info[1])
    ai_badge = "**✨ AI রিরাইট:** সক্রিয়  \n" if a.get("_ai_used") else ""
    return ("![কার্ড](%s)\n\n"
            "%s%s%s**সূত্র:** %s  \n**লিংক:** %s\n\n"
            "**Facebook-এ যে লেখা যাবে:**\n```\n%s\n```\n\n"
            "---\n✅ পোস্ট করতে ডানের **Labels** থেকে `approve` দিন।  \n❌ বাদ দিতে `reject` দিন।  \n"
            "ছবি না দেখালে [এখানে চাপুন](%s)।") % (img, sbadge, vbadge, ai_badge, a["source"], a["link"], caption(cfg, a), img)


def post_now(cfg, a, jpeg, custom_caption=None):
    cap = ED.clean_banglish_mix(strip_hl_markers((custom_caption or "").strip() or caption(cfg, a)))
    post_id, _ = fb.post_photo(cfg, jpeg, cap)
    comment_note = ""
    cparts = []
    if cfg.get("link_placement", "none") == "comment" and a.get("link"):
        cparts.append("বিস্তারিত: " + a["link"])
    if cfg.get("auto_first_comment", False):
        fc = ED.clean_banglish_mix(ED.sanitize_safe_language((cfg.get("first_comment_text") or "").strip()))
        if fc:
            cparts.append(fc)
    if cparts:
        try:
            fb.post_comment(cfg, post_id, "\n\n".join(cparts))
        except fb.FBError as ex:
            comment_note = " (১ম কমেন্ট দেওয়া যায়নি: %s)" % ex
    return post_id, comment_note


def _review_one(cfg, state, num, action):
    """একটি ইস্যুর approve/reject সম্পন্ন করে। (ok, message)"""
    p = state["pending"].get(str(num))
    if not p:
        return False, "এই Issue অপেক্ষমাণ তালিকায় নেই (আগে পোস্ট/বাতিল হয়েছে বা মেয়াদ শেষ)।"
    if action == "reject":
        state["pending"].pop(str(num))
        # প্রথমে Issue স্থায়ীভাবে মুছে ফেলার চেষ্টা (GH_ADMIN_TOKEN/admin হলে); নাহলে বন্ধ করে দেবে
        deleted = False
        try:
            node_id = gh.get_issue(num).get("node_id", "")
            deleted = gh.delete_issue(node_id)
        except Exception:
            deleted = False
        if not deleted:
            gh.comment(num, "বাদ দেওয়া হলো এবং কার্ডের ছবি মুছে ফেলা হয়েছে।")
            gh.close(num)
        return True, ("🗑️ #%s এবং এর ছবি GitHub থেকে স্থায়ীভাবে মুছে ফেলা হয়েছে।" % num) if deleted else ("❌ #%s বাতিল ও ছবি মুছে ফেলা হয়েছে।" % num)
    if action == "approve":
        d = C.day(state)
        if d["posted"] >= cfg["max_posts_per_day"]:
            msg = "আজকের পোস্টের সীমা (%d) শেষ। কাল আবার `approve` দিন।" % cfg["max_posts_per_day"]
            gh.comment(num, msg)
            gh.remove_label(num, "approve")
            return False, msg
        try:
            with open(os.path.join(CB.CARDS, p["file"]), "rb") as f:
                jpeg = f.read()
            custom_cap = ""
            try:
                custom_cap = _extract_caption_from_body(gh.get_issue(num).get("body", ""))
            except Exception:
                pass
            pid, cnote = post_now(cfg, p, jpeg, custom_cap)
        except (fb.FBError, OSError) as ex:
            msg = "পোস্ট হয়নি: %s" % ex
            gh.comment(num, msg + "\n\nসমস্যা ঠিক করে `approve` লেবেলটি সরিয়ে আবার দিন।")
            gh.remove_label(num, "approve")
            return False, msg
        d["posted"] += 1
        state["posted"].append({"title": strip_hl_markers(p["title"]), "link": p.get("link", ""), "source": p["source"], "post": str(pid), "at": C.now_utc().isoformat()})
        state["pending"].pop(str(num))
        url = fb.post_url(pid)
        gh.comment(num, "✅ পোস্ট হয়েছে: " + url + cnote)
        gh.close(num, "posted")
        return True, "✅ পোস্ট হয়েছে: " + url + cnote
    return False, "অজানা অ্যাকশন"


def _process_telegram_actions(cfg, state):
    if not TG.is_configured():
        return 0
    acts = TG.poll_actions(state)
    done = 0
    for act, num, cb_id, msg_id in acts:
        ok, note = _review_one(cfg, state, num, act)
        TG.ack_callback(cb_id, note)
        if ok:
            TG.mark_message(msg_id, note)
            done += 1
        print("Telegram অ্যাকশন #%s (%s):" % (num, act), note)
    return done


def cmd_prepare():
    cfg, state = C.load_config(), C.load_state()
    m = mode()
    print("মোড:", m)
    CB.pull()
    gh.ensure_labels()
    # Telegram থেকে চাপা Approve/Reject বাটন আগে প্রসেস করা
    tg_done = _process_telegram_actions(cfg, state)
    # নির্ধারিত সময়ের শিডিউল করা কার্ডগুলো পোস্ট করা
    sched_done = 0
    for snum in due_scheduled_issues(state):
        ok, snote = _review_one(cfg, state, snum, "approve")
        print("শিডিউল পোস্ট #%s:" % snum, snote)
        if ok:
            sched_done += 1
            if TG.is_configured():
                try:
                    TG.send_text("⏰ শিডিউল পোস্ট সম্পন্ন: " + snote)
                except Exception:
                    pass
    if tg_done or sched_done:
        CB.push(_keep_files(state["pending"]))
    # মেয়াদ পেরোনো অপেক্ষমাণ কার্ড বাদ
    exp = C.now_utc() - timedelta(hours=cfg["pending_expire_hours"])
    for num, p in list(state["pending"].items()):
        if p["created"] < exp.isoformat():
            gh.comment(num, "মেয়াদ শেষ (%d ঘণ্টা)। কার্ডটি বাদ দেওয়া হলো।" % cfg["pending_expire_hours"])
            gh.close(num)
            state["pending"].pop(num)
    d = C.day(state)
    room = cfg["max_posts_per_day"] - d["cards"]
    if room <= 0:
        print("আজকের সীমা শেষ (%d)।" % cfg["max_posts_per_day"])
    cands = collect(cfg, state) if room > 0 else []
    if m == "auto" and cands:
        top = cands[0]
        ok, why = ED.can_post_now(cfg, state, top.get("_score", 0), top.get("_breaking", False))
        print("স্মার্ট শিডিউল:", why)
        if not ok:
            C.save_state(state)
            return
        limit = min(room, int(cfg.get("max_auto_per_run", 1)))
    elif m == "auto":
        limit = 0
    else:
        limit = min(room, cfg["max_cards_per_run"])
    made = 0
    staged = []
    tmpdir = tempfile.mkdtemp()
    from render import Renderer, SkipArticle
    with Renderer(cfg) as R:
        for a in cands:
            if made >= limit:
                break
            try:
                is_gnews = "news.google.com/" in (a.get("link") or "")
                meta = {} if (is_gnews or (a.get("_from_local") and a.get("image") and a.get("description"))) else S.article_meta(a["link"])
                img_url = meta.get("image") or a.get("image")
                img_path = None
                if img_url:
                    try:
                        img_path = S.download_image(img_url, a["link"], os.path.join(tmpdir, "img%d" % made))
                    except Exception as dex:
                        if not cfg.get("allow_text_card", True):
                            raise
                        print("ছবি নামানো যায়নি (ব্রেকিং কার্ড হবে):", a["title"][:40], "-", type(dex).__name__)
                        img_path = None
                if not img_path and not cfg.get("allow_text_card", True):
                    raise SkipArticle("ছবি পাওয়া যায়নি")
                raw_desc = meta.get("description") or a.get("description") or ""
                a["description"] = clean_desc(raw_desc, a["title"], cfg.get("description_max_chars", 220))
                a["body"] = meta.get("body") or a.get("body") or ""
                # সেফটি গার্ড চেক
                sens_flag, sens_cat, sens_kw = (False, "", "")
                if cfg.get("safety_guard", True):
                    sens_flag, sens_cat, sens_kw = ED.check_sensitivity(a["title"], a["description"], a["body"])
                a["_safety"] = (sens_cat, sens_kw) if sens_flag else None
                # Gemini AI শিরোনাম ও ক্যাপশন রিরাইট (GEMINI_API_KEY থাকলে)
                ai_head, ai_cap = ED.gemini_rewrite(cfg, a)
                a["_card_title"] = ai_head or a["title"]
                a["_ai_caption"] = ai_cap
                a["_ai_used"] = bool(ai_head or ai_cap)
                pub = a["published"] or C.now_utc()
                a["_date"] = pub.astimezone(C.DHAKA).strftime("%Y-%m-%d")
                a["_img_path"] = img_path
                a["_card_tag"] = ED.resolve_card_tag(cfg, a)
                try:
                    jpeg = R.card(a["_card_title"], a["source"], a["_date"], img_path, card_tag=a["_card_tag"])
                except SkipArticle:
                    if img_path and cfg.get("allow_text_card", True):
                        a["_img_path"] = None
                        jpeg = R.card(a["_card_title"], a["source"], a["_date"], None, card_tag=a["_card_tag"])
                    else:
                        raise
            except SkipArticle as ex:
                print("বাদ:", a["title"][:50], "-", ex)
                C.mark_seen(state, a["link"], a["title"])   # একই খবর আবার চেষ্টা করা হবে না
                continue
            except Exception as ex:
                print("ত্রুটি (পরে আবার চেষ্টা):", a["title"][:50], "-", type(ex).__name__, ex)
                continue
            hold_for_review = (m != "auto") or bool(a.get("_safety"))
            if not hold_for_review:
                try:
                    pid, cnote = post_now(cfg, a, jpeg)
                except fb.FBError as ex:
                    print("Facebook ত্রুটি:", ex)
                    if ex.code in (190, 102, 4, 17, 32, 368):   # টোকেন/সীমার সমস্যা: আর চেষ্টা নয়
                        break
                    continue
                C.mark_seen(state, a["link"], a["title"])
                d["cards"] += 1; d["posted"] += 1
                state["posted"].append({"title": a["_card_title"], "link": a["link"], "source": a["source"], "post": str(pid), "at": C.now_utc().isoformat()})
                print("পোস্ট হয়েছে:", a["_card_title"][:60])
                if TG.is_configured():
                    try:
                        TG.send_text("✅ অটো পোস্ট হয়েছে: %s\n%s%s" % (a["_card_title"], fb.post_url(pid), cnote))
                    except Exception:
                        pass
            else:
                if m == "auto" and a.get("_safety"):
                    print("সেফটি গার্ডে আটকানো হলো:", a["title"][:50], a["_safety"])
                fname = "%s-%d.jpg" % (C.dhaka_today(), int(time.time() * 1000) % 10**9 + made)
                with open(os.path.join(CB.CARDS, fname), "wb") as f:
                    f.write(jpeg)
                raw_fname = ""
                if a.get("_img_path") and os.path.exists(a["_img_path"]):
                    ext = os.path.splitext(a["_img_path"])[1].lower() or ".jpg"
                    raw_fname = "raw-" + os.path.splitext(fname)[0] + ext
                    try:
                        shutil.copy(a["_img_path"], os.path.join(CB.CARDS, raw_fname))
                    except OSError:
                        raw_fname = ""
                a["_file"] = fname
                a["_raw_file"] = raw_fname
                a["_jpeg"] = jpeg
                a["_pending"] = {"title": a["_card_title"], "link": a["link"], "source": a["source"], "description": a.get("description", ""), "date": a.get("_date", C.dhaka_today()), "card_tag": a.get("_card_tag", cfg.get("card_tag", "সর্বশেষ")), "file": fname, "raw_file": raw_fname, "safety": list(a["_safety"]) if a.get("_safety") else None, "created": C.now_utc().isoformat()}
                staged.append(a)
            made += 1
    if staged:
        extra = [a["_file"] for a in staged] + [a["_raw_file"] for a in staged if a.get("_raw_file")]
        CB.push(_keep_files(state["pending"], extra))     # ছবি আগে আপলোড, তারপর Issue
        for a in staged:
            labels = ["safety-review"] if a.get("_safety") else None
            prefix = "[সেফটি রিভিউ] " if a.get("_safety") else "[অনুমোদন] "
            num = gh.create_issue(prefix + a["_card_title"][:80], issue_body(cfg, a, a["_file"], a.get("_safety")), labels=labels)
            state["pending"][str(num)] = a["_pending"]
            C.mark_seen(state, a["link"], a["title"])
            d["cards"] += 1
            print("অনুমোদনের Issue #%s: %s" % (num, a["_card_title"][:60]))
            if TG.is_configured():
                try:
                    TG.notify_card(num, a["_jpeg"], a["_card_title"], a["source"], a["link"], a.get("_score", 0), a.get("_reason", ""), a.get("_safety"), caption(cfg, a))
                except Exception as ex:
                    print("Telegram পাঠানো যায়নি:", type(ex).__name__)
    C.save_state(state)
    print("এই রানে কার্ড:", made)


def cmd_review():
    cfg, state = C.load_config(), C.load_state()
    num = os.environ.get("ISSUE_NUMBER", "").strip()
    action = os.environ.get("LABEL_NAME", "").strip()
    CB.pull()
    ok, note = _review_one(cfg, state, num, action)
    print(note)
    if action == "approve" and not ok and "পোস্ট হয়নি" in note:
        C.save_state(state)
        sys.exit(1)
    if TG.is_configured() and ok:
        try:
            TG.send_text(note)
        except Exception:
            pass
    CB.push(_keep_files(state["pending"]))
    C.save_state(state)


def _source_name_for_url(cfg, url):
    from urllib.parse import urlsplit
    h = (urlsplit(url).netloc or "").lower()
    if h.startswith("www."):
        h = h[4:]
    for src in cfg.get("sources") or []:
        for p in (src.get("pages") or []) + (src.get("urls") or []):
            ph = (urlsplit(p).netloc or "").lower()
            if ph.startswith("www."):
                ph = ph[4:]
            if ph and ph != "news.google.com" and (h == ph or h.endswith("." + ph)):
                return src.get("name") or h
    return h or "News"


def _is_safe_public_url(url):
    from urllib.parse import urlsplit
    import ipaddress
    u = urlsplit((url or "").strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        return False
    host = u.hostname.lower()
    if host in ("localhost", "localhost.localdomain"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return False
    except ValueError:
        pass
    return True


def cmd_make_one():
    """কন্ট্রোল প্যানেল থেকে যেকোনো খবরের লিংক দিয়ে নিরাপদভাবে অটো কার্ড বানায়।"""
    cfg, state = C.load_config(), C.load_state()
    target = (os.environ.get("NEWS_LINK") or "").strip()
    if not target or not _is_safe_public_url(target):
        print("নিরাপত্তার জন্য অবৈধ/অরক্ষিত লিংক বাতিল করা হলো।")
        sys.exit(1)
    tnorm = C.norm_url(target)
    if C.is_seen(state, target, "", cfg["similar_title_ratio"]):
        print("এই খবরটি আগেই কার্ড/পোস্ট হয়েছে (ডুপ্লিকেট বাদ)।")
        return
    # data/local_feed.json থেকে খোঁজা
    item = None
    feed_path = os.path.join(C.ROOT, "data", "local_feed.json")
    try:
        with open(feed_path, encoding="utf-8") as f:
            for raw in (json.load(f) or {}).get("items") or []:
                if C.norm_url(raw.get("link")) == tnorm:
                    item = dict(raw)
                    break
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    if not item:
        meta = S.article_meta(target)
        if not meta.get("title"):
            print("খবরটির শিরোনাম পাওয়া যায়নি (সাইটটি GitHub থেকে ব্লক হতে পারে)।")
            sys.exit(1)
        src_name = _source_name_for_url(cfg, target)
        item = {
            "title": C.clean_title(meta["title"]),
            "link": target,
            "source": src_name,
            "published": meta["published"].isoformat() if meta.get("published") else "",
            "image": meta.get("image") or "",
            "description": meta.get("description") or "",
            "body": meta.get("body") or "",
        }
    else:
        item["source"] = item.get("source") or _source_name_for_url(cfg, target)
    # ডুপ্লিকেট শিরোনাম চেক
    if C.is_seen(state, item["link"], item["title"], cfg["similar_title_ratio"]):
        print("এই খবরটি আগেই কার্ড/পোস্ট হয়েছে (শিরোনাম মিল)।")
        return
    CB.pull()
    gh.ensure_labels()
    tmpdir = tempfile.mkdtemp()
    img_path = None
    # ১. কন্ট্রোল প্যানেল থেকে পাঠানো ছবি (পাথ-ট্রাভার্সাল সুরক্ষাসহ শুধু ফাইলনাম নেওয়া)
    raw_picked = (os.environ.get("IMAGE_FILE") or "").strip()
    picked_name = os.path.basename(raw_picked) if raw_picked and "/" not in raw_picked and "\\" not in raw_picked and ".." not in raw_picked else ""
    if picked_name and os.path.exists(os.path.join(CB.CARDS, picked_name)):
        img_path = os.path.join(tmpdir, "picked" + (os.path.splitext(picked_name)[1] or ".jpg"))
        shutil.copy(os.path.join(CB.CARDS, picked_name), img_path)
    # ২. না থাকলে URL থেকে ডাউনলোড করা
    if not img_path:
        img_url = item.get("image") or ""
        if "lh3.googleusercontent.com" in img_url:
            img_url = ""
        if img_url:
            try:
                img_path = S.download_image(img_url, item["link"], os.path.join(tmpdir, "one"))
            except Exception as ex:
                print("ছবি নামানো যায়নি (ব্রেকিং কার্ড হবে):", type(ex).__name__, ex)
    a = {
        "title": item["title"],
        "link": item["link"],
        "source": item.get("source") or "News",
        "description": clean_desc(item.get("description") or "", item["title"], cfg.get("description_max_chars", 220)),
        "body": item.get("body") or "",
    }
    sc, topic, brk, reason = ED.score_article(a)
    a["_score"], a["_topic"], a["_breaking"], a["_reason"] = sc, topic, brk, reason
    sf, scat, skw = (False, "", "")
    if cfg.get("safety_guard", True):
        sf, scat, skw = ED.check_sensitivity(a["title"], a["description"], a["body"])
    a["_safety"] = (scat, skw) if sf else None
    ah, ac = ED.gemini_rewrite(cfg, a)
    a["_card_title"] = ah or a["title"]
    a["_ai_caption"] = ac
    a["_ai_used"] = bool(ah or ac)
    pub = None
    if item.get("published"):
        try:
            pub = datetime.fromisoformat(str(item["published"]).replace("Z", "+00:00"))
        except ValueError:
            pass
    a["_date"] = (pub or C.now_utc()).astimezone(C.DHAKA).strftime("%Y-%m-%d")
    a["_card_tag"] = ED.resolve_card_tag(cfg, a)
    from render import Renderer, SkipArticle
    with Renderer(cfg) as R:
        try:
            jpeg = R.card(a["_card_title"], a["source"], a["_date"], img_path, card_tag=a["_card_tag"])
        except SkipArticle:
            img_path = None
            jpeg = R.card(a["_card_title"], a["source"], a["_date"], None, card_tag=a["_card_tag"])
    fname = "%s-%d.jpg" % (C.dhaka_today(), int(time.time() * 1000) % 10**9)
    with open(os.path.join(CB.CARDS, fname), "wb") as f:
        f.write(jpeg)
    raw_fname = ""
    if img_path and os.path.exists(img_path):
        ext = os.path.splitext(img_path)[1].lower() or ".jpg"
        raw_fname = "raw-" + os.path.splitext(fname)[0] + ext
        try:
            shutil.copy(img_path, os.path.join(CB.CARDS, raw_fname))
        except OSError:
            raw_fname = ""
    CB.push(_keep_files(state["pending"], [fname] + ([raw_fname] if raw_fname else [])))
    labels = ["safety-review"] if a.get("_safety") else None
    prefix = "[সেফটি রিভিউ] " if a.get("_safety") else "[অনুমোদন] "
    num = gh.create_issue(prefix + a["_card_title"][:80], issue_body(cfg, a, fname, a.get("_safety")), labels=labels)
    state["pending"][str(num)] = {"title": a["_card_title"], "link": a["link"], "source": a["source"], "description": a["description"], "date": a["_date"], "card_tag": a.get("_card_tag", cfg.get("card_tag", "সর্বশেষ")), "file": fname, "raw_file": raw_fname, "safety": list(a["_safety"]) if a.get("_safety") else None, "created": C.now_utc().isoformat()}
    C.mark_seen(state, a["link"], a["title"])
    C.day(state)["cards"] += 1
    if TG.is_configured():
        try:
            TG.notify_card(num, jpeg, a["_card_title"], a["source"], a["link"], sc, reason, a.get("_safety"), caption(cfg, a))
        except Exception:
            pass
    C.save_state(state)
    print("✅ নির্বাচিত খবর থেকে Issue #%s তৈরি হয়েছে!" % num)


def cmd_telegram_poll():
    cfg, state = C.load_config(), C.load_state()
    if not TG.is_configured():
        print("Telegram সিক্রেট বসানো নেই।")
        return
    CB.pull()
    n = _process_telegram_actions(cfg, state)
    if n:
        CB.push(_keep_files(state["pending"]))
    C.save_state(state)
    print("Telegram অ্যাকশন প্রসেস হয়েছে:", n)


def cmd_telegram_test():
    ok, info = TG.test_connection()
    msg = ("✅ Telegram বট কাজ করছে: @" + info) if ok else ("❌ " + info)
    print(msg)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("## Telegram পরীক্ষা\n\n" + msg + "\n")
    if not ok:
        sys.exit(1)


def apply_recard_overrides(p, headline="", tag="", font_scale=""):
    changed = []
    h = (headline or "").strip()[:200]
    t = (tag or "").strip()[:40]
    fs = (font_scale or "").strip().lower()
    if h:
        p["title"] = h
        changed.append("শিরোনাম")
    if t:
        p["card_tag"] = t
        changed.append("ট্যাগ")
    if fs in ("sm", "md", "lg"):
        p["font_scale"] = fs
        changed.append("ফন্ট সাইজ")
    return changed


def cmd_recard():
    cfg, state = C.load_config(), C.load_state()
    num = os.environ.get("ISSUE_NUMBER", "").strip()
    p = state["pending"].get(num)
    if not p:
        print("এই Issue অপেক্ষমাণ তালিকায় নেই।")
        sys.exit(1)
    headline_ov = os.environ.get("HEADLINE_OVERRIDE", "").strip()
    tag_ov = os.environ.get("TAG_OVERRIDE", "").strip()
    fs_ov = os.environ.get("FONT_SCALE_OVERRIDE", "").strip()
    changed = apply_recard_overrides(p, headline_ov, tag_ov, fs_ov)
    CB.pull()
    custom_path = os.path.join(CB.CARDS, "custom-%s.jpg" % num)
    src_path = custom_path if os.path.exists(custom_path) else (os.path.join(CB.CARDS, p["raw_file"]) if p.get("raw_file") else "")
    if not src_path or not os.path.exists(src_path):
        print("কাস্টম বা মূল ছবি পাওয়া যায়নি।")
        sys.exit(1)
    rcfg = dict(cfg, min_image_width=min(cfg.get("min_image_width", 500), 300))
    from render import Renderer
    with Renderer(rcfg) as R:
        jpeg = R.card(p["title"], p["source"], p.get("date") or C.dhaka_today(), src_path, card_tag=p.get("card_tag") or ED.resolve_card_tag(cfg, p), font_scale=p.get("font_scale"))
    with open(os.path.join(CB.CARDS, p["file"]), "wb") as f:
        f.write(jpeg)
    if os.path.exists(custom_path):
        new_raw = "raw-" + os.path.splitext(p["file"])[0] + ".jpg"
        shutil.copy(custom_path, os.path.join(CB.CARDS, new_raw))
        p["raw_file"] = new_raw
        os.remove(custom_path)
        changed.insert(0, "ছবি/ক্রপ")
    CB.push(_keep_files(state["pending"]))
    C.save_state(state)
    what = ", ".join(changed) if changed else "কার্ড"
    gh.comment(num, "✨ নতুন %s দিয়ে কার্ডটি আপডেট হয়েছে।" % what)
    print("কার্ড আপডেট হয়েছে:", p["file"], what)


def cmd_schedule():
    state = C.load_state()
    num = os.environ.get("ISSUE_NUMBER", "").strip()
    sched = (os.environ.get("SCHEDULED_AT") or "").strip()
    p = state["pending"].get(num)
    if not p:
        print("এই Issue অপেক্ষমাণ তালিকায় নেই।")
        sys.exit(1)
    gh.ensure_labels()
    if sched.lower() in ("clear", "none", ""):
        p.pop("scheduled_at", None)
        try:
            gh.remove_label(num, "scheduled")
        except Exception:
            pass
        gh.comment(num, "❌ শিডিউল বাতিল করা হয়েছে।")
        print("শিডিউল বাতিল:", num)
    else:
        dt = datetime.fromisoformat(sched.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        p["scheduled_at"] = dt.astimezone(timezone.utc).isoformat()
        try:
            gh.add_label(num, "scheduled")
        except Exception:
            pass
        bd_str = dt.astimezone(C.DHAKA).strftime("%Y-%m-%d %I:%M %p")
        gh.comment(num, "⏰ শিডিউল সেট হয়েছে: %s (বাংলাদেশ সময়)" % bd_str)
        print("শিডিউল সেট:", num, p["scheduled_at"])
    C.save_state(state)


def cmd_custom_card():
    """নিজস্ব শিরোনাম/ট্যাগ/ঐচ্ছিক ছবি দিয়ে কাস্টম কার্ড বানায় (অনুমোদন বা সরাসরি পোস্ট)।"""
    cfg, state = C.load_config(), C.load_state()
    headline = (os.environ.get("HEADLINE") or "").strip()[:200]
    if not headline:
        print("শিরোনাম দেওয়া হয়নি।")
        sys.exit(1)
    plain_title = strip_hl_markers(headline)
    tag = (os.environ.get("CARD_TAG") or "").strip()[:40] or "ব্রেকিং"
    src_name = (os.environ.get("SOURCE_NAME") or "").strip()[:60] or (cfg.get("site_text") or "বিশেষ সংবাদ")
    cap_in = strip_hl_markers((os.environ.get("CAPTION_TEXT") or "").strip())
    post_immediately = (os.environ.get("POST_NOW") or "false").strip().lower() == "true"

    CB.pull()
    gh.ensure_labels()
    tmpdir = tempfile.mkdtemp()
    img_path = None
    raw_picked = (os.environ.get("IMAGE_FILE") or "").strip()
    picked_name = os.path.basename(raw_picked) if raw_picked and "/" not in raw_picked and "\\" not in raw_picked and ".." not in raw_picked else ""
    if picked_name and os.path.exists(os.path.join(CB.CARDS, picked_name)):
        img_path = os.path.join(tmpdir, "custom" + (os.path.splitext(picked_name)[1] or ".jpg"))
        shutil.copy(os.path.join(CB.CARDS, picked_name), img_path)

    date_iso = C.dhaka_today()
    from render import Renderer, SkipArticle
    rcfg = dict(cfg, min_image_width=min(cfg.get("min_image_width", 500), 200))
    with Renderer(rcfg) as R:
        try:
            jpeg = R.card(headline, src_name, date_iso, img_path, card_tag=tag)
        except SkipArticle:
            img_path = None
            jpeg = R.card(headline, src_name, date_iso, None, card_tag=tag)

    cap_parts = [plain_title]
    if cap_in and cap_in != plain_title:
        cap_parts = [cap_in]
    elif cfg.get("hashtags"):
        cap_parts.append(cfg["hashtags"].strip())
    final_cap = "\n\n".join(x for x in cap_parts if x).strip()

    a = {"title": plain_title, "_card_title": plain_title, "source": src_name, "link": "", "_date": date_iso, "_card_tag": tag}
    d = C.day(state)
    if post_immediately:
        pid, cnote = post_now(cfg, a, jpeg, final_cap)
        d["cards"] += 1; d["posted"] += 1
        state["posted"].append({"title": plain_title, "link": "", "source": src_name, "post": str(pid), "at": C.now_utc().isoformat()})
        C.save_state(state)
        print("কাস্টম কার্ড পোস্ট হয়েছে:", fb.post_url(pid) + cnote)
        if TG.is_configured():
            try:
                TG.send_text("✅ কাস্টম কার্ড পোস্ট হয়েছে: %s\n%s" % (plain_title, fb.post_url(pid)))
            except Exception:
                pass
        return

    fname = "%s-%d.jpg" % (C.dhaka_today(), int(time.time() * 1000) % 10**9)
    with open(os.path.join(CB.CARDS, fname), "wb") as f:
        f.write(jpeg)
    raw_fname = ""
    if img_path and os.path.exists(img_path):
        ext = os.path.splitext(img_path)[1].lower() or ".jpg"
        raw_fname = "raw-" + os.path.splitext(fname)[0] + ext
        try:
            shutil.copy(img_path, os.path.join(CB.CARDS, raw_fname))
        except OSError:
            raw_fname = ""
    extra = [fname] + ([raw_fname] if raw_fname else [])
    CB.push(_keep_files(state["pending"], extra))
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    img_url = "https://github.com/%s/blob/cards/cards/%s?raw=true" % (repo, fname)
    body = ("![কার্ড](%s)\n\n**সূত্র:** %s  \n**ট্যাগ:** %s\n\n"
            "**Facebook-এ যে লেখা যাবে:**\n```\n%s\n```\n\n"
            "---\n✅ পোস্ট করতে ডানের **Labels** থেকে `approve` দিন।  \n❌ বাদ দিতে `reject` দিন।") % (img_url, src_name, tag, final_cap)
    num = gh.create_issue("[অনুমোদন] " + plain_title[:80], body)
    state["pending"][str(num)] = {"title": headline, "link": "", "source": src_name, "description": "", "date": date_iso, "card_tag": tag, "file": fname, "raw_file": raw_fname, "safety": None, "created": C.now_utc().isoformat()}
    d["cards"] += 1
    C.save_state(state)
    print("কাস্টম কার্ড Issue #%s তৈরি হয়েছে।" % num)
    if TG.is_configured():
        try:
            TG.notify_card(num, jpeg, plain_title, src_name, "", 100, "কাস্টম কার্ড", None, final_cap)
        except Exception:
            pass


def _why(t):
    if t.get("mode") == "scrape":
        return "ওয়েবসাইট স্ক্র্যাপ → HTTP %s, লিংক %s, তারিখ ছাড়া বাদ %s" % (t["status"] or t["error"] or "-", t.get("links", 0), t.get("undated", 0))
    return "%s → %s" % (t["url"].split("//")[-1][:40], t["status"] or t["error"] or "খালি")


def cmd_check_feeds():
    cfg = C.load_config()
    rows = ["| সাইট | ফল | আইটেম | ছবিসহ | সর্বশেষ | কাজ করা URL / ত্রুটি |", "|---|---|---|---|---|---|"]
    ok = bad = 0
    status_map = {}
    for src in cfg["sources"]:
        items, tries = S.fetch_source(src, scrape_max=cfg.get("scrape_max_articles", 12))
        good = next((t for t in tries if t["items"]), None)
        if good:
            ok += 1
            is_scrape = good.get("mode") == "scrape"
            how = "✅ চলছে" if not is_scrape else "🟡 RSS নেই, ওয়েবসাইট থেকে"
            status_map[src["id"]] = {
                "status": "scrape" if is_scrape else "ok",
                "items": good["items"],
                "with_image": good.get("with_image", 0),
                "newest": (good.get("newest") or "")[:16],
            }
            rows.append(("| %s | " % src["name"]) + how + (" | %d | %d | %s | %s |" % (good["items"], good.get("with_image", 0), (good.get("newest") or "-")[:16], good["url"])))
        else:
            bad += 1
            why = "; ".join(_why(t) for t in tries)
            status_map[src["id"]] = {"status": "fail", "items": 0, "with_image": 0, "newest": "", "note": why[:140]}
            rows.append("| %s | ❌ পাওয়া যায়নি | 0 | 0 | - | %s |" % (src["name"], why))
    try:
        os.makedirs(os.path.join(C.ROOT, "data"), exist_ok=True)
        with open(os.path.join(C.ROOT, "data", "feed_status.json"), "w", encoding="utf-8") as f:
            json.dump({"updated_at": C.now_utc().isoformat(), "ok": ok, "bad": bad, "sources": status_map}, f, ensure_ascii=False, indent=2)
    except Exception as ex:
        print("feed_status.json লেখা যায়নি:", ex)
    out = "## ফিড পরীক্ষা (GitHub-এর সার্ভার থেকে)\n\n✅ %d টি চলছে, ❌ %d টি চলছে না\n\n%s\n" % (ok, bad, "\n".join(rows))
    print(out)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(out)


def cmd_check_setup():
    cfg = C.load_config()
    lines = []
    try:
        info = fb.page_info(cfg)
        lines.append("✅ টোকেন কাজ করছে। পেজ: %s (id %s)" % (info.get("name"), info.get("id")))
    except fb.FBError as ex:
        lines.append("❌ পেজ যাচাই ব্যর্থ: %s" % ex)
        print("\n".join(lines)); _summary(lines); sys.exit(1)
    # প্রকাশ না করে পোস্টের অনুমতি পরীক্ষা: অপ্রকাশিত ছবি আপলোড করে সঙ্গে সঙ্গে মুছে ফেলা
    try:
        sample = os.path.join(C.ROOT, "card", "test.jpg")
        jpeg = open(sample, "rb").read() if os.path.exists(sample) else b""
        if jpeg:
            _, obj = fb.post_photo(cfg, jpeg, "test", published=False)
            fb.delete_object(cfg, obj)
            lines.append("✅ পোস্ট করার অনুমতি আছে (পরীক্ষামূলক অপ্রকাশিত ছবি আপলোড করে মুছে ফেলা হয়েছে)")
        else:
            lines.append("⚠️ card/test.jpg নেই, তাই পোস্টের অনুমতি পরীক্ষা করা হয়নি")
    except fb.FBError as ex:
        lines.append("❌ পোস্টের অনুমতি নেই: %s" % ex)
        print("\n".join(lines)); _summary(lines); sys.exit(1)
    lines.append("মোড এখন: **%s**" % ("অটো (সরাসরি পোস্ট)" if mode() == "auto" else "অনুমোদন (আপনি approve দিলে পোস্ট)"))
    # ঐচ্ছিক: Gemini AI যাচাই
    if (os.environ.get("GEMINI_API_KEY") or "").strip():
        ah, ac = ED.gemini_rewrite(cfg, {
            "title": "ঢাকায় শীতের তীব্রতা বেড়েছে",
            "description": "তাপমাত্রা আরও কমতে পারে বলে জানিয়েছে আবহাওয়া অধিদপ্তর।",
            "body": "সারা দেশে শীতের দাপট বাড়ছে। উত্তরাঞ্চলে কুয়াশা ঘন হয়েছে।",
            "source": "প্রথম আলো",
            "link": "https://example.com",
        })
        if ah or ac:
            lines.append("✅ Gemini AI কাজ করছে (শিরোনাম ও ক্যাপশন রিরাইট সফল)")
        else:
            lines.append("⚠️ Gemini AI যাচাই হয়নি — উপরে লগে HTTP কোড দেখুন")
    else:
        lines.append("ℹ️ GEMINI_API_KEY বসানো নেই (বিল্ট-ইন ফ্রি বাংলা ইঞ্জিন চলছে)")
    # ঐচ্ছিক: Telegram বট যাচাই
    if TG.is_configured():
        try:
            ok, info = TG.test_connection()
            lines.append(("✅ Telegram বট কাজ করছে (@%s)" % info) if ok else ("❌ Telegram ত্রুটি: %s" % info))
        except Exception as ex:
            lines.append("⚠️ Telegram ত্রুটি: %s" % ex)
    else:
        lines.append("ℹ️ Telegram সিক্রেট বসানো নেই")
    print("\n".join(lines)); _summary(lines)


def _summary(lines):
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("## সেটআপ পরীক্ষা\n\n" + "\n\n".join(lines) + "\n")


def cmd_sample(img, out):
    from render import Renderer
    cfg = C.load_config()
    with Renderer(cfg) as R:
        jpeg = R.card(sys.argv[4] if len(sys.argv) > 4 else "নমুনা শিরোনাম", sys.argv[5] if len(sys.argv) > 5 else "সূত্র", C.dhaka_today(), img)
    open(out, "wb").write(jpeg)
    print("লেখা হলো:", out)


if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    if c == "prepare": cmd_prepare()
    elif c == "review": cmd_review()
    elif c == "recard": cmd_recard()
    elif c == "schedule": cmd_schedule()
    elif c == "custom-card": cmd_custom_card()
    elif c == "make-one": cmd_make_one()
    elif c == "telegram-poll": cmd_telegram_poll()
    elif c == "telegram-test": cmd_telegram_test()
    elif c == "check-feeds": cmd_check_feeds()
    elif c == "check-setup": cmd_check_setup()
    elif c == "sample": cmd_sample(sys.argv[2], sys.argv[3])
    else: print(__doc__)
