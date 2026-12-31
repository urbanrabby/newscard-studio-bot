"""মানুষের মতো সম্পাদকীয় সিদ্ধান্ত: ভাইরাল স্কোর, পিক টাইম শিডিউল, হুক ক্যাপশন ও স্মার্ট হ্যাশট্যাগ।"""
import os, re, json, random
from datetime import datetime, timedelta, timezone
import requests

DHAKA = timezone(timedelta(hours=6))

# বাংলাদেশের Facebook-এর শীর্ষ পিক এনগেজমেন্ট সময় (ঢাকার সময়, (start_hour, start_min, end_hour, end_min, label))
PEAK_WINDOWS = [
    (8, 0, 10, 30, "সকালের পিক (০৮:০০–১০:৩০)"),
    (12, 30, 14, 30, "দুপুরের পিক (১২:৩০–০২:৩০)"),
    (17, 30, 19, 30, "সন্ধ্যার পিক (০৫:৩০–০৭:৩০)"),
    (20, 30, 23, 30, "রাতের মেগা পিক (০৮:৩০–১১:৩০)"),
]

LOW_VALUE_WORDS = (
    "চাকরি", "নিয়োগ বিজ্ঞপ্তি", "নিয়োগ বিজ্ঞপ্তি", "আবেদন করুন", "পদের নাম",
    "রাশিফল", "টেন্ডার", "দরপত্র", "বিজ্ঞাপন", "ডিলার", "শুভেচ্ছা", "শোকবাণী",
    "দোয়া মাহফিল", "দোয়া মাহফিল", "বৃত্তান্ত", "career", "vacancy", "job alert",
    "horoscope", "sponsored", "press release", "tender", "circular", "apply now",
    "city bank", "brac bank", "recruitment"
)

TOPICS = {
    "sports": {
        "label": "খেলাধুলা",
        "emoji": "🏏",
        "words": ("ক্রিকেট", "ফুটবল", "বিশ্বকাপ", "বিসিবি", "বাফুফে", "সাকিব", "তামিম", "মুশফিক", "লিটন",
                  "মেসি", "রোনালদো", "ভারত", "পাকিস্তান", "অস্ট্রেলিয়া", "অস্ট্রেলিয়া", "ইংল্যান্ড",
                  "ম্যাচ", "গোল", "উইকেট", "শতক", "সেঞ্চুরি", "চ্যাম্পিয়ন", "টুর্নামেন্ট", "আইপিএল", "বিপিএল",
                  "cricket", "football", "world cup", "fifa", "icc", "match", "final", "goal", "win", "tour"),
        "tags": ["#Sports", "#BangladeshCricket", "#খেলাধুলা"],
        "ctas": [
            "আপনার মতে এই পারফরম্যান্স/সিদ্ধান্ত কেমন হলো? কমেন্টে জানান!",
            "খেলার এই খবরে আপনার প্রতিক্রিয়া কী? কমেন্টে লিখুন।",
            "ক্রিকেট/ফুটবলপ্রেমীদের সাথে শেয়ার করে মতামত নিন!",
        ],
    },
    "politics": {
        "label": "রাজনীতি",
        "emoji": "📰",
        "words": ("নির্বাচন", "সংসদ", "সরকার", "উপদেষ্টা", "প্রধানমন্ত্রী", "রাষ্ট্রপতি", "মন্ত্রণালয়", "মন্ত্রণালয়",
                  "বিএনপি", "আওয়ামী", "আওয়ামী", "জামায়াত", "জামায়াত", "হাসিনা", "খালেদা", "তারেক", "ইউনূস",
                  "রাজনীতি", "দল", "আন্দোলন", "সমাবেশ", "ভোট", "সচিবালয়", "সচিবালয়", "এমপি", "মন্ত্রী",
                  "election", "government", "parliament", "minister", "bnp", "hasina", "yunus", "politics", "vote", "protest"),
        "tags": ["#BangladeshPolitics", "#রাজনীতি", "#সংবাদ"],
        "ctas": [
            "এ বিষয়ে আপনার মতামত কী? কমেন্টে জানান।",
            "এই সিদ্ধান্তকে আপনি কীভাবে দেখছেন? শালীনভাবে মতামত লিখুন।",
            "বিষয়টি নিয়ে আপনার ভাবনা কী? কমেন্টে শেয়ার করুন।",
        ],
    },
    "economy": {
        "label": "অর্থনীতি ও বাজার",
        "emoji": "💰",
        "words": ("অর্থনীতি", "ডলার", "টাকা", "ব্যাংক", "বাজেট", "সোনা", "স্বর্ণ", "তেল", "গ্যাস", "বিদ্যুৎ",
                  "বাজার", "দাম", "মূল্যবৃদ্ধি", "মুদ্রাস্ফীতি", "রেমিট্যান্স", "রপ্তানি", "আমদানি", "শেয়ার", "শেয়ার",
                  "economy", "bank", "gold", "dollar", "remittance", "inflation", "price", "market", "budget", "tax", "oil"),
        "tags": ["#Economy", "#বাজারদর", "#অর্থনীতি"],
        "ctas": [
            "এর প্রভাব সাধারণ মানুষের জীবনে কেমন পড়বে বলে মনে করেন?",
            "আপনার এলাকার বাজারে অবস্থা এখন কেমন? কমেন্টে জানান!",
            "গুরুত্বপূর্ণ অর্থনৈতিক খবর—পরিবার ও বন্ধুদের সাথে শেয়ার করুন।",
        ],
    },
    "education": {
        "label": "শিক্ষা",
        "emoji": "🎓",
        "words": ("পরীক্ষা", "ফল", "রেজাল্ট", "এইচএসসি", "এসএসসি", "ভর্তি", "বিশ্ববিদ্যালয়", "বিশ্ববিদ্যালয়",
                  "স্কুল", "কলেজ", "শিক্ষার্থী", "শিক্ষক", "বৃত্তি", "রুটিন", "স্থগিত", "সময়সূচি", "সময়সূচি",
                  "hsc", "ssc", "exam", "result", "admission", "university", "student", "education", "schedule", "supplementary"),
        "tags": ["#Education", "#শিক্ষা", "#BangladeshStudents"],
        "ctas": [
            "শিক্ষার্থী ও অভিভাবকদের জন্য জরুরি—শেয়ার করে জানিয়ে দিন!",
            "আপনার পরিচিত শিক্ষার্থীদের মেনশন বা শেয়ার করে দিন।",
        ],
    },
    "weather": {
        "label": "আবহাওয়া",
        "emoji": "🌦️",
        "words": ("আবহাওয়া", "আবহাওয়া", "শীত", "শৈত্যপ্রবাহ", "বৃষ্টি", "বন্যা", "ঘূর্ণিঝড়", "ঘূর্ণিঝড়",
                  "তাপমাত্রা", "গরম", "কুয়াশা", "কুয়াশা", "ভূমিকম্প", "সতর্কতা", "নদীবন্দর",
                  "weather", "cold wave", "rain", "temperature", "cyclone", "flood", "earthquake", "forecast", "winter"),
        "tags": ["#Weather", "#আবহাওয়া", "#BangladeshWeather"],
        "ctas": [
            "আপনার এলাকায় আবহাওয়া এখন কেমন? কমেন্টে জানান!",
            "সতর্ক থাকতে পোস্টটি শেয়ার করে সবাইকে জানিয়ে দিন।",
        ],
    },
    "dhaka": {
        "label": "ঢাকা",
        "emoji": "🏙️",
        "words": ("ঢাকা", "মেট্রোরেল", "যানজট", "উত্তরা", "মিরপুর", "ধানমন্ডি", "গুলশান", "বনানী", "মতিঝিল",
                  "ফার্মগেট", "শাহবাগ", "রাজধানী", "সিটি কর্পোরেশন", "ঢাবির", "ঢাবি",
                  "dhaka", "metro rail", "traffic", "capital", "uttara", "mirpur", "gulshan", "dhanmondi"),
        "tags": ["#Dhaka", "#ঢাকা", "#DhakaCity"],
        "ctas": [
            "ঢাকাবাসী—আপনার এলাকার পরিস্থিতি কেমন? কমেন্টে জানান!",
            "রাজধানীর গুরুত্বপূর্ণ আপডেট—যাতায়াতকারীদের সাথে শেয়ার করুন।",
        ],
    },
    "tech": {
        "label": "টেক ও গ্যাজেট",
        "emoji": "📱",
        "words": ("প্রযুক্তি", "আইফোন", "অ্যান্ড্রয়েড", "স্মার্টফোন", "ফেসবুক", "হোয়াটসঅ্যাপ", "ইউটিউব", "গুগল",
                  "কৃত্রিম বুদ্ধিমত্তা", "ইন্টারনেট", "সাইবার", "হ্যাক", "অ্যাপ", "স্টারলিংক",
                  "ai", "tech", "apple", "iphone", "google", "meta", "facebook", "whatsapp", "cyber", "internet", "app"),
        "tags": ["#TechNews", "#প্রযুক্তি", "#Technology"],
        "ctas": [
            "আপনি এই নতুন আপডেট/ফিচারটি নিয়ে কী ভাবছেন? কমেন্টে লিখুন!",
            "প্রযুক্তিপ্রেমী বন্ধুদের সাথে শেয়ার করে জানান।",
        ],
    },
    "crime": {
        "label": "অপরাধ ও দুর্ঘটনা",
        "emoji": "⚠️",
        "words": ("দুর্ঘটনা", "মৃত্যু", "নিহত", "আহত", "মরদেহ", "হত্যা", "গ্রেপ্তার", "মামলা", "পুলিশ", "র‍্যাব",
                  "আগুন", "অগ্নিকাণ্ড", "ছিনতাই", "ডাকাতি", "দুর্নীতি", "প্রতারণা", "হামলা", "সংঘর্ষ",
                  "accident", "dead", "killed", "injured", "murder", "arrest", "police", "fire", "crash", "fake", "scam"),
        "tags": ["#BangladeshNews", "#সংবাদ", "#Breaking"],
        "ctas": [
            "এ ধরনের ঘটনা রোধে আমাদের কী করা উচিত? কমেন্টে জানান।",
            "সতর্কতা বাড়াতে সবার সাথে শেয়ার করুন।",
        ],
    },
    "international": {
        "label": "আন্তর্জাতিক",
        "emoji": "🌍",
        "words": ("যুক্তরাষ্ট্র", "ট্রাম্প", "চীন", "রাশিয়া", "রাশিয়া", "ইউক্রেন", "ইসরায়েল", "ইসরায়েল", "গাজা",
                  "ফিলিস্তিন", "ইরান", "সৌদি", "মালয়েশিয়া", "মালয়েশিয়া", "ভারতীয়", "ভারতীয়", "সীমান্ত", "পেট্রাপোল",
                  "usa", "trump", "china", "russia", "ukraine", "israel", "gaza", "iran", "india", "border", "world"),
        "tags": ["#WorldNews", "#আন্তর্জাতিক", "#GlobalNews"],
        "ctas": [
            "আন্তর্জাতিক এই ঘটনা নিয়ে আপনার মতামত কী? কমেন্টে জানান।",
            "বিশ্বজুড়ে আলোচিত খবর—আপনার ভাবনা কী?",
        ],
    },
}

BREAKING_WORDS = (
    "ব্রেকিং", "জরুরি", "এইমাত্র", "তাজা খবর", "বড় সিদ্ধান্ত", "বড় সিদ্ধান্ত",
    "ঘোষণা", "স্থগিত", "নিহত", "ভূমিকম্প", "শৈত্যপ্রবাহ", "পদত্যাগ", "গ্রেপ্তার",
    "breaking", "urgent", "just in", "alert", "announced", "resigns", "earthquake"
)

# সংবেদনশীল / বিতর্কিত খবরের সেফটি গার্ড (auto মোডেও মানুষের অনুমোদনের জন্য আটকে রাখবে)
SENSITIVE_GROUPS = [
    ("ধর্মীয় স্পর্শকাতর", (
        "ব্লাসফেমি", "ইসলাম অবমাননা", "ধর্ম অবমাননা", "ধর্মীয় অনুভূতি", "ধর্মীয় অনুভূতি",
        "সাম্প্রদায়িক", "সাম্প্রদায়িক", "মন্দিরে হামলা", "মসজিদে হামলা", "মাজারে হামলা",
        "ফতোয়া", "ফতোয়া", "ধর্মান্তর", "blasphemy", "communal violence", "religious tension",
    )),
    ("সহিংসতা ও গ্রাফিক", (
        "ধর্ষণ", "গণধর্ষণ", "আত্মহত্যা", "শিশু নির্যাতন", "এসিড নিক্ষেপ", "অ্যাসিড নিক্ষেপ",
        "খণ্ডিত", "গলা কাটা", "গণপিটুনি", "ক্রসফায়ার", "ক্রসফায়ার", "জঙ্গি", "সন্ত্রাসী হামলা",
        "মরদেহ উদ্ধার", "rape", "gang rape", "suicide", "acid attack", "beheaded", "mob beating",
        "militant", "terrorist attack", "self-harm",
    )),
    ("গুজব ও মানহানি ঝুঁকি", (
        "গুজব", "ভাইরাল ভিডিও", "ফাঁস হওয়া", "ফাঁস হওয়া", "অশ্লীল", "নগ্ন", "ধর্ষণের অভিযোগ",
        "পরকীয়া", "পরকীয়া", "ব্ল্যাকমেইল", "unverified", "rumour", "rumor", "leaked video",
        "alleged scam", "obscenity", "defamation",
    )),
]


def bengali_ratio(text):
    letters = [ch for ch in (text or "") if ch.isalpha() or ("\u0980" <= ch <= "\u09FF")]
    if not letters:
        return 0.0
    bn = sum(1 for ch in letters if "\u0980" <= ch <= "\u09FF")
    return bn / len(letters)


def matches_language(title, desc="", lang_mode="all"):
    m = (lang_mode or "all").strip().lower()
    if m == "all":
        return True
    r = bengali_ratio((title or "") + " " + (desc or "")[:120])
    if m == "bn":
        return r >= 0.30
    if m == "en":
        return r < 0.30
    return True


def is_blocked(cfg, title, desc=""):
    words = cfg.get("blocked_words") or []
    if isinstance(words, str):
        words = [w.strip() for w in words.split(",") if w.strip()]
    if not words:
        return False, ""
    text = ((title or "") + " " + (desc or "")).lower()
    for w in words:
        wl = str(w).strip().lower()
        if wl and wl in text:
            return True, w
    return False, ""


# Facebook Community Standards-এর জন্য মার্জিত ও নিরপেক্ষ সাংবাদিকতার শব্দ (কোনো * বা বিকৃত বানান নয়)
SAFE_REPLACEMENTS = [
    ("গণধর্ষণ", "দলবদ্ধ যৌন নিপীড়ন"),
    ("ধর্ষণ", "যৌন নিপীড়ন"),
    ("আত্মহত্যা", "অস্বাভাবিক মৃত্যু"),
    ("জঙ্গিগোষ্ঠী", "সশস্ত্র গোষ্ঠী"),
    ("জঙ্গি", "সশস্ত্র গোষ্ঠী"),
    ("সন্ত্রাসীদের", "সশস্ত্র সদস্যদের"),
    ("সন্ত্রাসীরা", "সশস্ত্র সদস্যরা"),
    ("সন্ত্রাসী", "সশস্ত্র সদস্য"),
    ("সন্ত্রাস", "সহিংসতা"),
    ("গলা কাটা", "নৃশংস হামলা"),
    ("রক্তাক্ত", "আহত"),
    ("খণ্ডিত", "ছিন্ন"),
    ("লাশটা", "মরদেহটি"),
    ("লাশ", "মরদেহ"),
    ("খুন", "হত্যা"),
]


def sanitize_safe_language(text):
    """অস্বস্তিকর/সংবেদনশীল শব্দকে * ছাড়া নিরপেক্ষ সাংবাদিকতার বাংলায় বদলায়।"""
    out = text or ""
    for bad, safe in SAFE_REPLACEMENTS:
        out = out.replace(bad, safe)
    return out


def check_sensitivity(title, desc="", body=""):
    """সংবেদনশীল হলে (True, category, matched_word), নিরাপদ হলে (False, '', '') ফেরত দেয়।"""
    text = ((title or "") + " " + (desc or "") + " " + (body or "")[:400]).lower()
    for cat, kws in SENSITIVE_GROUPS:
        for kw in kws:
            if kw.lower() in text:
                return True, cat, kw
    return False, "", ""


def now_dhaka():
    return datetime.now(DHAKA)


def current_peak_window(dt=None):
    """এখন ঢাকার পিক টাইম কি না ও পরবর্তী পিক টাইম রিটার্ন করে।"""
    dt = dt or now_dhaka()
    cur = dt.hour * 60 + dt.minute
    for sh, sm, eh, em, label in PEAK_WINDOWS:
        if sh * 60 + sm <= cur <= eh * 60 + em:
            return True, label, label
    for sh, sm, eh, em, label in PEAK_WINDOWS:
        if cur < sh * 60 + sm:
            return False, "", label
    return False, "", PEAK_WINDOWS[0][4] + " (আগামীকাল)"


# URL সেগমেন্ট থেকে ১০০% নির্ভুল ক্যাটাগরি ট্যাগ (দীর্ঘ/নির্দিষ্ট সেগমেন্ট আগে রাখা হয়েছে)
URL_CATEGORY_TAGS = [
    (("cricket",), "ক্রিকেট"),
    (("football",), "ফুটবল"),
    (("sports", "sport", "khela"), "খেলাধুলা"),
    (("law-courts", "court", "law", "ain-adalot", "judiciary"), "আইন-আদালত"),
    (("education", "campus", "university", "exam", "shikkha"), "শিক্ষা"),
    (("politics", "rajniti", "election"), "রাজনীতি"),
    (("international", "world", "global", "bidesh", "antorjatik"), "আন্তর্জাতিক"),
    (("technology", "tech", "science", "ict", "prozukti"), "প্রযুক্তি"),
    (("entertainment", "showbiz", "culture", "binodon", "cinema"), "বিনোদন"),
    (("economy", "business", "finance", "bank", "share-market", "orthoniti", "banijjo"), "অর্থনীতি"),
    (("health", "medical", "sasthyo"), "স্বাস্থ্য"),
    (("lifestyle", "fashion", "recipe", "travel"), "লাইফস্টাইল"),
    (("weather", "environment", "climate", "abohawa", "poribesh"), "আবহাওয়া"),
    (("opinion", "editorial", "column", "motamot"), "মতামত"),
    (("religion", "islam", "dhormo"), "ধর্ম"),
    (("accident", "durghotona", "fire", "crash"), "দুর্ঘটনা"),
    (("crime", "oporadh"), "অপরাধ"),
    (("dhaka", "capital", "rajdhani"), "ঢাকা"),
    (("city-news", "country", "district", "saradesh", "deshjure", "across-country", "regional", "all-bangladesh", "bangladesh-news"), "দেশজুড়ে"),
    (("national", "bangladesh", "jatio"), "জাতীয়"),
    (("chakri", "jobs", "career"), "চাকরি"),
]


def resolve_card_tag(cfg, a):
    """ভুল না করে নির্ভুল কার্ড ট্যাগ নির্ধারণ করে:
    ১) শিরোনামের স্পষ্ট দুর্ঘটনা / অপরাধ সংকেত (যাতে 'স্কুলশিক্ষার্থীকে হত্যা' -> শিক্ষা বা 'ট্রেন দুর্ঘটনা' -> অপরাধ না হয়)
    ২) URL পাথ সেগমেন্ট
    ৩) উচ্চ-আত্মবিশ্বাসের টপিক কীওয়ার্ড (কমপক্ষে ২টি ম্যাচ)
    ৪) নিশ্চিত না হলে নিরাপদে ডিফল্ট card_tag ('সর্বশেষ')।"""
    fallback = (cfg.get("card_tag") or "সর্বশেষ").strip() or "সর্বশেষ"
    if not cfg.get("auto_card_tag", True):
        return fallback
    title = (a.get("title") or "")
    desc = (a.get("description") or "")
    tlow = title.lower()
    text = (title + " " + desc).lower()
    accident_cues = (
        "দুর্ঘটনা", "ট্রেনের ধাক্কা", "ট্রেন দুর্ঘটনা", "সড়ক দুর্ঘটনা", "সড়ক দুর্ঘটনা",
        "বাস উল্টে", "বাসের ধাক্কা", "ট্রাকের ধাক্কা", "মুখোমুখি সংঘর্ষ", "দুমড়ে-মুচড়ে",
        "দুমড়ে-মুচড়ে", "দুমড়েমুচড়ে", "দুমড়েমুচড়ে", "রেলক্রসিং", "নৌকাডুবি", "লঞ্চডুবি",
        "অগ্নিকাণ্ড", "আগুন লেগে", "বিমান দুর্ঘটনা", "মোটরসাইকেল দুর্ঘটনা",
        "train hit", "train crash", "road accident", "bus crash", "fire broke out", "collision",
    )
    crime_cues = (
        "কুপিয়ে হত্যা", "কুপিয়ে হত্যা", "গুলি করে হত্যা", "পিটিয়ে হত্যা", "পিটিয়ে হত্যা",
        "শ্বাসরোধে হত্যা", "হত্যা", "খুন", "ধর্ষণ", "গণধর্ষণ", "অপহরণ", "ছিনতাই", "ডাকাতি",
        "চাঁদাবাজি", "গ্রেপ্তার", "গ্রেফতার", "মরদেহ উদ্ধার", "প্রতারণা", "মাদক", "সন্ত্রাসী",
        "hacked to death", "shot dead", "murder", "killed in attack", "arrested", "robbery", "rape",
    )
    if any(w in tlow for w in accident_cues):
        return "দুর্ঘটনা"
    if any(w in tlow for w in crime_cues):
        return "অপরাধ"
    link = (a.get("link") or "").lower()
    if link and "news.google.com/" not in link:
        m = re.match(r"^https?://[^/]+(/[^?#]*)", link)
        segs = [s for s in (m.group(1).split("/") if m else []) if s and not s.isdigit()]
        # প্রথম ৩টি সেগমেন্টেই সাধারণত ওয়েবসাইটের আসল ক্যাটাগরি থাকে
        head_segs = set(segs[:3])
        for keys, tag in URL_CATEGORY_TAGS:
            if any(k in head_segs for k in keys):
                return tag
    # URL থেকে নিশ্চিত হওয়া না গেলে শুধু ২+ শক্তিশালী কীওয়ার্ড ম্যাচ হলেই টপিক ট্যাগ দেব
    if any(w in text for w in accident_cues):
        return "দুর্ঘটনা"
    best_label, best_hits = "", 0
    for key, info in TOPICS.items():
        hits = sum(1 for w in info["words"] if w in text)
        if hits > best_hits:
            best_label, best_hits = info["label"], hits
    if best_hits >= 2 and best_label:
        # সংক্ষিপ্ত ও পরিষ্কার কার্ড ট্যাগ রাখা
        if best_label == "অর্থনীতি ও বাজার":
            return "অর্থনীতি"
        if best_label == "অপরাধ ও দুর্ঘটনা":
            return "দুর্ঘটনা" if any(w in text for w in ("দুর্ঘটনা", "ট্রেন", "রেল", "আগুন", "অগ্নিকাণ্ড", "accident", "crash", "fire")) else "অপরাধ"
        if best_label == "টেক ও গ্যাজেট":
            return "প্রযুক্তি"
        return best_label
    return fallback


def detect_topic(title, desc=""):
    text = (title + " " + desc).lower()
    best_key, best_hits = "general", 0
    for key, info in TOPICS.items():
        hits = sum(1 for w in info["words"] if w in text)
        if hits > best_hits:
            best_key, best_hits = key, hits
    return best_key


def is_low_value(title, desc=""):
    text = (title + " " + desc).lower()
    return any(w in text for w in LOW_VALUE_WORDS)


def score_article(article, last_source=None, priority_topics=None):
    """০–১০০ ভাইরাল স্কোর। (score, topic, is_breaking, reason)"""
    title = article.get("title", "")
    desc = article.get("description", "")
    text = (title + " " + desc).lower()
    if is_low_value(title, desc):
        return 0, "low_value", False, "বিজ্ঞাপন/চাকরি/কম রিচ"

    score = 20
    # ১. নতুনত্ব (0–35)
    pub = article.get("published")
    if pub:
        age_h = (datetime.now(timezone.utc) - pub.astimezone(timezone.utc)).total_seconds() / 3600.0
        if age_h <= 1:
            score += 35
        elif age_h <= 3:
            score += 27
        elif age_h <= 6:
            score += 18
        elif age_h <= 12:
            score += 10
        else:
            score += 2
    else:
        score += 10

    # ২. টপিক ম্যাচ ও এনগেজমেন্ট সম্ভাবনা (0–25)
    topic = detect_topic(title, desc)
    if topic != "general":
        hits = sum(1 for w in TOPICS[topic]["words"] if w in text)
        score += min(25, 10 + hits * 5)

    # ৩. ব্রেকিং / জরুরি শব্দ (0–15)
    is_breaking = any(w in text for w in BREAKING_WORDS)
    if is_breaking:
        score += 15

    # ৪. শিরোনামের আদর্শ দৈর্ঘ্য ও কৌতূহল (0–8)
    tl = len(title)
    if 32 <= tl <= 95:
        score += 5
    if any(ch in title for ch in ("?", "?", "!", "‘", "“", ":")):
        score += 3

    # ৫. সোর্স বৈচিত্র্য (পরপর একই সাইট না নেওয়া)
    if last_source and article.get("source") == last_source:
        score -= 8
    elif last_source:
        score += 4

    # ৬. প্রায়োরিটি টপিক বুস্ট (#5)
    pri = {str(t).strip().lower() for t in (priority_topics or []) if str(t).strip()}
    is_pri = bool(pri and topic in pri)
    if is_pri:
        score += 18

    score = max(0, min(100, score))
    if is_breaking and is_pri:
        reason = "প্রায়োরিটি · ব্রেকিং"
    elif is_breaking:
        reason = "ব্রেকিং"
    elif is_pri and topic in TOPICS:
        reason = "প্রায়োরিটি · " + TOPICS[topic]["label"]
    else:
        reason = TOPICS[topic]["label"] if topic in TOPICS else "সাধারণ"
    return score, topic, is_breaking, reason


def can_post_now(cfg, state, best_score=0, is_breaking=False):
    """অটো মোডে মানুষের মতো পিক টাইম ও পোস্ট গ্যাপ চেক করে।"""
    if not cfg.get("smart_schedule", True):
        return True, "স্মার্ট শিডিউল বন্ধ"
    in_peak, label, next_label = current_peak_window()
    gap_min = max(15, int(cfg.get("min_post_gap_minutes", 90)))
    posted = state.get("posted") or []
    if posted:
        try:
            last_at = datetime.fromisoformat(posted[-1]["at"].replace("Z", "+00:00"))
            mins_since = (datetime.now(timezone.utc) - last_at).total_seconds() / 60.0
            if mins_since < gap_min:
                return False, "বিরতি চলছে (শেষ পোস্ট %.0f মিনিট আগে, প্রয়োজন %d মিনিট)" % (mins_since, gap_min)
        except (KeyError, ValueError):
            pass
    if is_breaking and best_score >= 82:
        return True, "জরুরি ব্রেকিং খবর (স্কোর %d) — সাথে সাথে পোস্ট" % best_score
    if not in_peak:
        return False, "এখন অফ-পিক সময় — পরবর্তী পিক: " + next_label
    return True, "পিক টাইম চলছে: " + label


def build_hashtags(cfg, topic, title=""):
    tags = []
    # ব্র্যান্ড ট্যাগ সবসময় প্রথমে
    raw_site = (cfg.get("site_text") or "").strip()
    raw_site = re.sub(r"^(https?://)?(www\.)?(facebook\.com/|fb\.com/)", "", raw_site, flags=re.I)
    site = re.sub(r"[^A-Za-z0-9]", "", raw_site)
    if site:
        tags.append("#" + site)
    tags.append("#BangladeshNews")
    if topic in TOPICS:
        for t in TOPICS[topic]["tags"]:
            if t not in tags:
                tags.append(t)
    else:
        for t in ("#বাংলাদেশ", "#সংবাদ"):
            if t not in tags:
                tags.append(t)
    # কাস্টম হ্যাশট্যাগ থাকলে যোগ
    for t in (cfg.get("hashtags") or "").split():
        t = t if t.startswith("#") else "#" + t
        if t not in tags:
            tags.append(t)
    return " ".join(tags[:6])


def _strip_urls(text):
    return re.sub(r"\s*https?://\S+", "", text or "").strip()


BANGLISH_FIXES = (
    ("crossings", "ক্রসিং"), ("crossing", "ক্রসিং"), ("update", "আপডেট"),
    ("updates", "আপডেট"), ("report", "প্রতিবেদন"), ("breaking", "ব্রেকিং"),
    ("source", "সূত্র"), ("meeting", "বৈঠক"), ("decision", "সিদ্ধান্ত"),
    ("announcement", "ঘোষণা"), ("alert", "সতর্কতা"), ("accident", "দুর্ঘটনা"),
    ("arrest", "গ্রেপ্তার"), ("police", "পুলিশ"), ("protest", "বিক্ষোভ"),
    ("market", "বাজার"), ("price", "দাম"), ("school", "স্কুল"),
    ("college", "কলেজ"), ("university", "বিশ্ববিদ্যালয়"),
)


def clean_banglish_mix(text):
    """বাংলা বাক্যের ভেতরে ঢুকে পড়া অবাঞ্ছিত ইংরেজি শব্দ (যেমন 'রেল crossings-গুলোতে') খাঁটি বাংলায় ঠিক করে।
    হ্যাশট্যাগ ও ইংরেজি-প্রধান বাক্য অপরিবর্তিত রাখে।"""
    if not text or bengali_ratio(text) < 0.35:
        return text or ""
    lines = []
    for line in text.split("\n"):
        if line.strip().startswith("#"):
            lines.append(line)
            continue
        out = line
        for en, bn in BANGLISH_FIXES:
            out = re.sub(r"(?<![A-Za-z#])\b" + re.escape(en) + r"\b(?![A-Za-z])", bn, out, flags=re.I)
        lines.append(out)
    return "\n".join(lines)


def gemini_rewrite(cfg, a):
    """ঐচ্ছিক: GEMINI_API_KEY সেট করা থাকলে আর্টিকেল পড়ে শিরোনাম ও ক্যাপশন নিজের ভাষায় রিরাইট করে।
    (card_headline, caption) রিটার্ন করে; না পারলে (None, None)।"""
    if not cfg.get("ai_caption", True):
        return None, None
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key:
        return None, None
    title = (a.get("title") or "").strip()
    desc = (a.get("description") or "").strip()
    body = (a.get("body") or "").strip()[:1200]
    source = (a.get("source") or "").strip()
    topic = a.get("_topic") or detect_topic(title, desc)
    tags = build_hashtags(cfg, topic, title) if cfg.get("smart_hashtags", True) else (cfg.get("hashtags") or "").strip()
    want_head = bool(cfg.get("ai_rewrite_headline", True))
    model = (os.environ.get("GEMINI_MODEL") or cfg.get("gemini_model") or "gemini-2.5-flash").strip()
    brand = (cfg.get("site_text") or "NewsCard Studio").strip()
    prompt = (
        "তুমি '" + brand + "' Facebook নিউজ পেজের অভিজ্ঞ বাংলা সম্পাদক।\n"
        "নিচের আসল খবরটি পড়ে হুবহু কপি না করে নিজের সহজ, স্বাভাবিক, আকর্ষণীয় বাংলায় রিরাইট করো।\n"
        "শুধুমাত্র একটি বৈধ JSON অবজেক্ট ফেরত দাও (কোনো বাড়তি কথা বা মার্কডাউন ছাড়া):\n"
        '{"card_headline": "...", "caption": "...", "hashtags": "..."}\n\n'
        "কঠোর নিয়ম:\n"
        "- তথ্য বিকৃত করবে না, বানিয়ে কিছু লিখবে না, মিথ্যা বা ক্লিকবেট লিখবে না।\n"
        "- card_headline: কার্ডে বসানোর মতো সংক্ষিপ্ত, পাঞ্চি বাংলা শিরোনাম (সর্বোচ্চ ১২ শব্দ, ইমোজি ছাড়া)।\n"
        "- caption: Facebook-এর জন্য মানুষের মতো ৫–৬ লাইনের ক্যাপশন:\n"
        "  • ১ম লাইন: শক্তিশালী সংক্ষিপ্ত হুক/শিরোনাম (কোনো ইমোজি/স্টিকার নয়)\n"
        "  • ২–৩য় লাইন: মূল তথ্যের সহজ বাংলা সারাংশ (নিজের ভাষায়)\n"
        "  • পরের লাইন: পাঠকদের কমেন্ট করার জন্য ১টি প্রাসঙ্গিক প্রশ্ন\n"
        "  • কোনো ইমোজি, স্টিকার, URL বা লিংক লিখবে না!\n"
        "  • খাঁটি বাংলা নিয়ম: বাংলা বাক্যের ভেতরে কোনো অপ্রয়োজনীয় ইংরেজি শব্দ (যেমন 'রেল crossings-গুলোতে') লিখবে না — সবসময় স্বাভাবিক বাংলা শব্দ (যেমন 'রেলক্রসিংগুলোতে') ব্যবহার করবে।\n"
        "  • Newsroom Safe-Language নিয়ম (খুব জরুরি): কোনো শব্দে '*' বা বিকৃত বানান (যেমন জ*ঙ্গি, সন্ত্রা*স) লিখবে না। "
        "তার বদলে পেশাদার, নিরপেক্ষ সাংবাদিকতার ভাষা ব্যবহার করবে — যেমন: জঙ্গি -> সশস্ত্র গোষ্ঠী, সন্ত্রাসী -> সশস্ত্র সদস্য, "
        "ধর্ষণ -> যৌন নিপীড়ন, আত্মহত্যা -> অস্বাভাবিক মৃত্যু, লাশ -> মরদেহ, রক্তাক্ত -> আহত। "
        "কখনোই সহিংসতার প্রশংসা, উসকানি বা গ্রাফিক বিবরণ দেবে না; সর্বদা সূত্রসহ নিরপেক্ষভাবে তথ্য লিখবে।\n"
        "  • শেষে 'সূত্র: " + source + "' এবং হ্যাশট্যাগ দেবে না (সেগুলো কোড আলাদা যোগ করবে)।\n"
        "- hashtags: সেরা ৪–৫টি প্রাসঙ্গিক হ্যাশট্যাগ স্পেস দিয়ে (যেমন: " + tags + ")।\n\n"
        "মূল শিরোনাম: " + title + "\n"
        "সংক্ষিপ্ত বিবরণ: " + desc + "\n"
        "খবরের বিস্তারিত অংশ: " + body + "\n"
        "টপিক: " + (TOPICS[topic]["label"] if topic in TOPICS else "সাধারণ")
    )
    try:
        r = requests.post(
            "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent?key=%s" % (model, key),
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.5, "maxOutputTokens": 600, "responseMimeType": "application/json"},
            },
            timeout=25,
        )
        if r.status_code != 200:
            print("Gemini API ত্রুটি: HTTP", r.status_code)
            return None, None
        raw = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw).strip()
        obj = json.loads(raw)
        new_head = re.sub(r"\s+", " ", str(obj.get("card_headline") or "")).strip()
        new_cap = _strip_urls(str(obj.get("caption") or "").strip())
        new_tags = str(obj.get("hashtags") or "").strip() or tags
        # নিরাপত্তার জন্য ক্যাপশনে সূত্র ও হ্যাশট্যাগ নিশ্চিত করা
        if new_cap and len(new_cap) >= 25:
            if "সূত্র:" not in new_cap:
                new_cap += "\n\nসূত্র: " + source
            if cfg.get("link_placement", "none") == "caption" and a.get("link"):
                new_cap += "\nবিস্তারিত: " + a["link"]
            if new_tags and "#" not in new_cap:
                new_cap += "\n\n" + new_tags
        else:
            new_cap = None
        if not want_head or not new_head or len(new_head) < 10 or len(new_head) > 120:
            new_head = None
        if new_head:
            new_head = clean_banglish_mix(sanitize_safe_language(new_head))
        if new_cap:
            new_cap = clean_banglish_mix(sanitize_safe_language(new_cap))
        return new_head, new_cap
    except Exception as ex:
        print("Gemini রিরাইট স্কিপ:", type(ex).__name__)
        return None, None


def build_caption(cfg, a):
    """ভাইরাল ও মানুষের মতো Facebook ক্যাপশন তৈরি করে।"""
    if a.get("_ai_caption"):
        return a["_ai_caption"]
    title = (a.get("title") or "").strip()
    desc = (a.get("description") or "").strip()
    source = (a.get("source") or "").strip()
    topic = a.get("_topic") or detect_topic(title, desc)
    is_breaking = bool(a.get("_breaking"))
    tags = build_hashtags(cfg, topic, title) if cfg.get("smart_hashtags", True) else (cfg.get("hashtags") or "").strip()

    if cfg.get("smart_caption", True):
        # বিল্ট-ইন পরিষ্কার নিউজরুম ফরম্যাট (কোনো ইমোজি/স্টিকার ছাড়া, নিরাপদ সাংবাদিকতার ভাষা)
        hook = ("ব্রেকিং: " if is_breaking else "") + sanitize_safe_language(title)
        lines = [hook]
        if cfg.get("include_description", True) and desc:
            lines += ["", sanitize_safe_language(desc)]
        if topic in TOPICS:
            cta = random.choice(TOPICS[topic]["ctas"])
        else:
            cta = "আপনার মতামত কী? কমেন্টে জানান।"
        lines += ["", cta]
        lines += ["", "সূত্র: " + source]
        if cfg.get("link_placement", "none") == "caption" and a.get("link"):
            lines.append("বিস্তারিত: " + a["link"])
        if tags:
            lines += ["", tags]
        return "\n".join(lines)

    # সাধারণ মোড
    lines = [title]
    if cfg.get("include_description", True) and desc:
        lines += ["", desc]
    lines += ["", "সূত্র: " + source]
    if cfg.get("link_placement", "none") == "caption" and a.get("link"):
        lines.append("বিস্তারিত: " + a["link"])
    if tags:
        lines += ["", tags]
    return "\n".join(lines)
