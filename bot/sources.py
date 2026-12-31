"""সংবাদ সাইট থেকে খবরের তালিকা আনা: RSS/Atom এবং নিউজ সাইটম্যাপ।"""
import re
import json
import time
from urllib.parse import urljoin, urlsplit, urlunsplit, parse_qsl, urlencode, unquote
from datetime import datetime, timezone, timedelta
from calendar import timegm
import requests
import feedparser
from bs4 import BeautifulSoup
from common import UA, clean_title

HDR = {"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"}


def clean_image_url(url):
    """ওয়েবসাইটের মূল পরিষ্কার ছবি নেয় — সোশ্যাল শেয়ার ব্যানার (যেমন ogImage=true) বাদ দেয়।"""
    if not url:
        return url
    u = url.strip()
    if u.startswith("//"):
        u = "https:" + u
    parts = urlsplit(u)
    if not parts.query:
        return u
    qs = parse_qsl(parts.query, keep_blank_values=True)
    drop_keys = {"ogimage", "og_image", "overlay", "watermark", "branding", "frame"}
    new_qs = [(k, v) for k, v in qs if k.lower() not in drop_keys]
    if len(new_qs) == len(qs):
        return u
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(new_qs, doseq=True), parts.fragment))


def _img_from_entry(e):
    for k in ("media_content", "media_thumbnail"):
        for m in e.get(k, []) or []:
            if m.get("url"):
                return m["url"]
    for en in e.get("enclosures", []) or []:
        if en.get("type", "").startswith("image") and en.get("href"):
            return en["href"]
    for l in e.get("links", []) or []:
        if l.get("rel") == "enclosure" and l.get("type", "").startswith("image"):
            return l.get("href")
    blob = " ".join([e.get("summary", "")] + [c.get("value", "") for c in e.get("content", []) or []])
    m = re.search(r'<img[^>]+src=["\']([^"\']+)', blob)
    return clean_image_url(m.group(1)) if m else None


def parse_feed(content):
    d = feedparser.parse(content)
    out = []
    for e in d.entries:
        link = e.get("link")
        title = clean_title(e.get("title", ""))
        if not link or not title:
            continue
        # Google News RSS-এ শিরোনামের শেষে " - পত্রিকার নাম" থাকে — সেটি বাদ দেওয়া
        src_obj = e.get("source")
        pub_name = (src_obj.get("title") if isinstance(src_obj, dict) else "") or ""
        if pub_name:
            for sep in (" - ", " | ", " – ", " — "):
                if title.endswith(sep + pub_name):
                    title = title[: -len(sep + pub_name)].strip()
        ts = e.get("published_parsed") or e.get("updated_parsed")
        pub = datetime.fromtimestamp(timegm(ts), timezone.utc) if ts else None
        raw_sum = e.get("summary") or e.get("description") or ""
        # Google News summary-তে শুধু HTML anchor লিংক থাকে — সেটি বিবরণ হিসেবে না নেওয়া
        if "news.google.com" in link and "<a " in raw_sum and len(BeautifulSoup(raw_sum, "html.parser").get_text(" ").strip()) < len(title) + 25:
            desc = ""
        else:
            desc = re.sub(r"\s+", " ", BeautifulSoup(raw_sum, "html.parser").get_text(" ")).strip() if raw_sum else ""
        out.append({"title": title, "link": link, "published": pub, "image": clean_image_url(_img_from_entry(e)), "description": desc})
    return out


def parse_sitemap(content):
    soup = BeautifulSoup(content, "xml")
    out = []
    for u in soup.find_all("url"):
        loc = u.find("loc")
        t = u.find("news:title") or u.find("title")
        if not loc or not t:
            continue
        d = u.find("news:publication_date") or u.find("lastmod")
        pub = None
        if d and d.text.strip():
            try:
                pub = datetime.fromisoformat(d.text.strip().replace("Z", "+00:00"))
                if pub.tzinfo is None:
                    pub = pub.replace(tzinfo=timezone.utc)
            except ValueError:
                pass
        im = u.find("image:loc")
        out.append({"title": clean_title(t.text), "link": loc.text.strip(), "published": pub,
                    "image": im.text.strip() if im else None})
    return out


_SKIP = ("/tag/", "/tags/", "/category/", "/author/", "/topic/", "/video", "/photo", "/gallery", "/live",
         "/search", "/page/", "/epaper", "/about", "/contact", "/privacy", "/terms", "/archive", "/podcast",
         "/cartoon", "/opinion/author", "/sitemap", "/feed", "/rss", "/advertise", "/login", "/subscribe")


def _host(u):
    h = urlsplit(u).netloc.lower()
    return h[4:] if h.startswith("www.") else h


def looks_like_article(href, text, base_host):
    u = urlsplit(href)
    if u.scheme not in ("http", "https") or _host(href).split(":")[0] != base_host:
        return False
    path = unquote(u.path)
    low = path.lower()
    if path.strip("/") == "" or any(k in low for k in _SKIP) or re.search(r"\.(pdf|jpg|png|mp4|zip)$", low):
        return False
    last = path.rstrip("/").rsplit("/", 1)[-1]
    has_id = bool(re.search(r"\d{5,}", path))
    long_slug = len(last) >= 18 or last.count("-") >= 3
    return len(text.strip()) >= 12 and (has_id or long_slug)


def scrape_listing(src, max_articles=12, timeout=25):
    """RSS না থাকলে হোমপেজ/ক্যাটাগরি পেজ থেকে খবরের লিংক বের করে প্রতিটি আর্টিকেল পেজ থেকে
    শিরোনাম, ছবি ও সময় নেয়। সময় না পেলে খবরটি বাদ (পুরনো খবর পোস্টের ঝুঁকি এড়াতে)।"""
    rec = {"url": "ওয়েবসাইট স্ক্র্যাপ", "status": None, "items": 0, "error": "", "mode": "scrape"}
    links, seen = [], set()
    for page in src.get("pages", []):
        try:
            r = requests.get(page, headers={"User-Agent": UA}, timeout=timeout)
            rec["status"] = r.status_code
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.content, "html.parser")
            host = _host(page).split(":")[0]
            for a in soup.find_all("a", href=True):
                href = urljoin(page, a["href"]).split("#")[0]
                text = a.get_text(" ", strip=True) or a.get("title", "")
                if href in seen or not looks_like_article(href, text, host):
                    continue
                seen.add(href)
                links.append((href, text))
        except requests.RequestException as ex:
            rec["error"] = type(ex).__name__
    rec["links"] = len(links)
    items, undated, noimg = [], 0, 0
    for href, text in links[:max_articles]:
        time.sleep(0.8)
        m = article_meta(href, timeout)
        if not m.get("published"):
            undated += 1
            continue
        title = clean_title(m.get("title") or text)
        if not title:
            continue
        if not m.get("image"):
            noimg += 1
        items.append({"title": title, "link": href, "published": m["published"].astimezone(timezone.utc), "image": m.get("image")})
    rec["items"] = len(items)
    rec["undated"] = undated
    if items:
        rec["with_image"] = len(items) - noimg
        rec["newest"] = max(i["published"] for i in items).astimezone().isoformat()
        rec["sample"] = items[0]["title"]
    return items, rec


def fetch_source(src, timeout=25, scrape_max=12, allow_google_news=True):
    """প্রথম যে URL কাজ করে তার ফল ফেরত দেয়। রিপোর্টের জন্য প্রতিটি চেষ্টার ফলও দেয়।"""
    tries = []
    for url in src["urls"]:
        if not allow_google_news and "news.google.com" in url:
            continue
        rec = {"url": url, "status": None, "items": 0, "error": ""}
        tries.append(rec)
        try:
            if "news.google.com" in url:
                time.sleep(1.5)
            r = requests.get(url, headers=HDR, timeout=timeout)
            rec["status"] = r.status_code
            if r.status_code != 200:
                continue
            items = parse_sitemap(r.content) if src.get("type") == "sitemap" else parse_feed(r.content)
            rec["items"] = len(items)
            if items:
                rec["with_image"] = sum(1 for i in items if i["image"])
                dated = [i["published"] for i in items if i["published"]]
                rec["newest"] = max(dated).astimezone().isoformat() if dated else ""
                rec["sample"] = items[0]["title"]
                return items, tries
        except requests.RequestException as ex:
            rec["error"] = type(ex).__name__
    if src.get("pages"):
        items, rec = scrape_listing(src, scrape_max, timeout)
        tries.append(rec)
        if items:
            return items, tries
    return [], tries


def _parse_dt(v):
    if not v:
        return None
    try:
        d = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone(timedelta(hours=6)))  # বাংলাদেশের সময় ধরা
    return d


def _is_branded_or_junk_img(url):
    low = (url or "").lower()
    if not low or low.startswith("data:"):
        return True
    bad = (
        "logo", "icon", "avatar", "sprite", "ads", "/ads/", "placeholder",
        "default-img", "default_img", "no-image", "noimage", "1x1", "spacer",
        "/og/", "_og.", "-og.", "/og-", "ogimage", "og_image", "overlay",
        "watermark", "share-image", "social-share", "fb-share", "lh3.googleusercontent.com",
    )
    return any(b in low for b in bad)


def _best_img_from_tag(tag, base_url):
    """<img> ট্যাগ থেকে সর্বোচ্চ রেজোলিউশনের পরিষ্কার URL নেয়।"""
    srcset = tag.get("srcset") or tag.get("data-srcset") or ""
    if srcset:
        best_u, best_w = "", -1
        for part in srcset.split(","):
            toks = part.strip().split()
            if not toks:
                continue
            u = toks[0]
            w = 0
            if len(toks) > 1 and toks[1].endswith("w"):
                try:
                    w = int(toks[1][:-1])
                except ValueError:
                    w = 0
            if not _is_branded_or_junk_img(u) and w >= best_w:
                best_u, best_w = u, w
        if best_u:
            u = best_u
        else:
            u = tag.get("data-src") or tag.get("data-original") or tag.get("src") or ""
    else:
        u = tag.get("data-src") or tag.get("data-original") or tag.get("src") or ""
    if not u or _is_branded_or_junk_img(u):
        return ""
    if u.startswith("//"):
        u = "https:" + u
    elif not u.startswith("http"):
        u = urljoin(base_url, u)
    return clean_image_url(u)


def _pick_clean_article_image(soup, link, fallback_og):
    """সব নিউজ সাইটের জন্য: og:image ব্যানারের বদলে আর্টিকেলের আসল পরিষ্কার ছবি আগে নেয়।"""
    og = clean_image_url(fallback_og) if fallback_og else ""
    # ১. আর্টিকেল বডির প্রধান <figure><img> বা <article><img> আগে খোঁজা
    containers = []
    art = soup.find("article")
    if art:
        containers.extend(art.find_all("figure")[:2])
        containers.append(art)
    main = soup.find("main")
    if main and main is not art:
        containers.extend(main.find_all("figure")[:2])
        containers.append(main)
    for box in containers:
        for tag in box.find_all("img")[:8]:
            # ছোট আইকন/থাম্বনেইল এড়িয়ে চলা
            w_attr = str(tag.get("width") or "").strip().rstrip("px")
            if w_attr.isdigit() and int(w_attr) < 250:
                continue
            cand = _best_img_from_tag(tag, link)
            if cand:
                return cand
    # ২. না পেলে পরিষ্কার করা og:image (ogImage/overlay প্যারামিটার বাদ দিয়ে)
    return og


def article_meta(link, timeout=25):
    """আর্টিকেল পেজ থেকে og:title, মূল পরিষ্কার ছবি, প্রকাশের সময়, বিবরণ ও বডি নেয়।"""
    try:
        r = requests.get(link, headers={"User-Agent": UA}, timeout=timeout)
        if r.status_code != 200:
            return {}
        soup = BeautifulSoup(r.content, "html.parser")  # bytes: এনকোডিং নিজে শনাক্ত করে
        def meta(*names):
            for n in names:
                tag = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
                if tag and tag.get("content"):
                    return tag["content"].strip()
        og_img = meta("og:image", "twitter:image")
        img = _pick_clean_article_image(soup, link, og_img)
        pub = _parse_dt(meta("article:published_time", "og:published_time", "datePublished", "publish-date", "pubdate"))
        if not pub:
            for sc in soup.find_all("script", type="application/ld+json"):
                m = re.search(r'"datePublished"\s*:\s*"([^"]+)"', sc.string or sc.get_text() or "")
                if m:
                    pub = _parse_dt(m.group(1))
                    break
        if not pub:
            t = soup.find("time", attrs={"datetime": True})
            pub = _parse_dt(t["datetime"]) if t else None
        desc = meta("og:description", "twitter:description", "description") or ""
        # মূল আর্টিকেল বডি থেকে সংক্ষিপ্ত টেক্সট (Gemini AI ক্যাপশন রিরাইটের জন্য)
        body_parts = []
        root = soup.find("article") or soup.find("main") or soup
        for p in root.find_all("p"):
            pt = re.sub(r"\s+", " ", p.get_text(" ")).strip()
            if len(pt) >= 40:
                body_parts.append(pt)
            if sum(len(x) for x in body_parts) >= 1200:
                break
        body_text = " ".join(body_parts)[:1400]
        return {"image": img, "title": meta("og:title"), "published": pub, "description": desc, "body": body_text}
    except requests.RequestException:
        return {}


def download_image(url, referer, dest_noext):
    url = clean_image_url(url)
    img_hdr = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        "Accept-Language": "bn-BD,bn;q=0.9,en;q=0.8",
        "Referer": referer,
    }
    r = requests.get(url, headers=img_hdr, timeout=30, stream=True)
    r.raise_for_status()
    ct = r.headers.get("content-type", "").split(";")[0].strip().lower()
    ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/avif": ".avif", "image/gif": ".gif"}.get(ct)
    if not ext:
        raise ValueError("ছবি নয়: " + ct)
    data = b""
    for chunk in r.iter_content(65536):
        data += chunk
        if len(data) > 15 * 1024 * 1024:
            raise ValueError("ছবি খুব বড়")
    path = dest_noext + ext
    with open(path, "wb") as f:
        f.write(data)
    return path
