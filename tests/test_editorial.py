import os, sys, json, unittest
from unittest.mock import patch, MagicMock
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "bot"))
import editorial as ED
import telegram_bot as TG
import main as M


class TestEditorialFeatures(unittest.TestCase):
    def test_language_filter_bn_en(self):
        bn_title = "ঢাকায় মেট্রোরেল চলাচল স্বাভাবিক হয়েছে"
        en_title = "HSC supplementary exam results schedule changed"
        self.assertTrue(ED.matches_language(bn_title, "", "bn"))
        self.assertFalse(ED.matches_language(en_title, "", "bn"))
        self.assertTrue(ED.matches_language(en_title, "", "en"))
        self.assertFalse(ED.matches_language(bn_title, "", "en"))
        self.assertTrue(ED.matches_language(en_title, "", "all"))
        self.assertTrue(ED.matches_language(bn_title, "", "all"))

    def test_safety_guard_detects_sensitive_and_passes_safe(self):
        flag1, cat1, kw1 = ED.check_sensitivity("রাজধানীতে ধর্ম অবমাননা নিয়ে উত্তেজনা")
        self.assertTrue(flag1)
        self.assertEqual(cat1, "ধর্মীয় স্পর্শকাতর")

        flag2, cat2, _ = ED.check_sensitivity("নদীপাড়ে অজ্ঞাত মরদেহ উদ্ধার")
        self.assertTrue(flag2)
        self.assertEqual(cat2, "সহিংসতা ও গ্রাফিক")

        flag3, _, _ = ED.check_sensitivity("গুজব ছড়ানোর অভিযোগে গ্রেপ্তার")
        self.assertTrue(flag3)

        safe_flag, _, _ = ED.check_sensitivity("বিশ্বকাপের ফাইনাল নিয়ে স্পেন-মরক্কোর লড়াই")
        self.assertFalse(safe_flag)

    def test_blocked_words(self):
        cfg = {"blocked_words": ["রাশিফল", "টেন্ডার"]}
        self.assertTrue(ED.is_blocked(cfg, "আজকের রাশিফল জেনে নিন")[0])
        self.assertFalse(ED.is_blocked(cfg, "ঢাকায় শীতের তীব্রতা বেড়েছে")[0])

    def test_brand_hashtag_strips_facebook_prefix(self):
        cfg = {"site_text": "https://facebook.com/MyNewsBD", "hashtags": ""}
        tags = ED.build_hashtags(cfg, "sports")
        self.assertTrue(tags.startswith("#MyNewsBD "))
        self.assertNotIn("facebook", tags.lower())
        self.assertIn("#BangladeshNews", tags)

    def test_low_value_filter_and_scoring(self):
        now = datetime.now(timezone.utc)
        job_ad = {"title": "অভিজ্ঞতা ছাড়াও সিটি ব্যাংকে চাকরি পেতে দ্রুত আবেদন করুন", "published": now, "source": "ঢাকা পোস্ট"}
        sc, topic, _, _ = ED.score_article(job_ad)
        self.assertEqual(sc, 0)
        self.assertEqual(topic, "low_value")

        brk = {"title": "জরুরি ঘোষণা: HSC পরীক্ষার সময়সূচি স্থগিত", "published": now, "source": "প্রথম আলো"}
        sc2, topic2, is_brk, _ = ED.score_article(brk, last_source="ঢাকা পোস্ট")
        self.assertTrue(is_brk)
        self.assertGreaterEqual(sc2, 75)
        self.assertEqual(topic2, "education")

    def test_gemini_rewrite_parses_json_and_strips_urls(self):
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": '```json\n{"card_headline": "বদলে গেল এইচএসসি পরীক্ষার সময়সূচি", "caption": "🎓 বড় আপডেট! এইচএসসি পরীক্ষার সময়সূচিতে পরিবর্তন এনেছে শিক্ষা বোর্ড। https://evil.example/x আপনার মতামত কী?", "hashtags": "#MyNewsBD #HSC"}\n```'
                    }]
                }
            }]
        }
        cfg = {"ai_caption": True, "ai_rewrite_headline": True, "site_text": "facebook.com/mynewsbd", "link_placement": "none"}
        art = {"title": "HSC schedule changed", "description": "Notice issued", "body": "Details here", "source": "প্রথম আলো", "link": "https://example.com/news"}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake-test-key"}), patch("editorial.requests.post", return_value=fake_resp):
            head, cap = ED.gemini_rewrite(cfg, art)
        self.assertEqual(head, "বদলে গেল এইচএসসি পরীক্ষার সময়সূচি")
        self.assertIsNotNone(cap)
        self.assertNotIn("https://", cap)
        self.assertIn("সূত্র: প্রথম আলো", cap)
        self.assertIn("#MyNewsBD", cap)

    def test_gemini_rewrite_skips_without_key(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            head, cap = ED.gemini_rewrite({"ai_caption": True}, {"title": "টেস্ট", "source": "প্রথম আলো"})
        self.assertIsNone(head)
        self.assertIsNone(cap)

    def test_telegram_poll_and_notify_mocked(self):
        state = {"telegram_offset": 10}
        fake_updates = [{
            "update_id": 15,
            "callback_query": {
                "id": "cb1",
                "data": "approve:42",
                "message": {"message_id": 99, "chat": {"id": 12345}},
            }
        }]
        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "tok", "TELEGRAM_CHAT_ID": "12345"}), patch("telegram_bot._api", return_value=fake_updates):
            acts = TG.poll_actions(state)
        self.assertEqual(acts, [("approve", "42", "cb1", 99)])
        self.assertEqual(state["telegram_offset"], 16)

        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": ""}):
            self.assertFalse(TG.is_configured())
            self.assertEqual(TG.poll_actions(state), [])

    def test_issue_body_safety_and_ai_badges(self):
        cfg = {"site_text": "MyNews BD", "link_placement": "none"}
        art = {"title": "টেস্ট খবর", "source": "প্রথম আলো", "link": "https://ex.com", "_score": 80, "_reason": "ব্রেকিং", "_ai_used": True}
        with patch.dict(os.environ, {"GITHUB_REPOSITORY": "demo-user/my-news-bot"}):
            body = M.issue_body(cfg, art, "test.jpg", safety_info=("ধর্মীয় স্পর্শকাতর", "ধর্ম অবমাননা"))
        self.assertIn("সেফটি রিভিউ", body)
        self.assertIn("AI রিরাইট", body)
        self.assertIn("80/100", body)

    def test_caption_no_link_by_default(self):
        cfg = {"site_text": "facebook.com/mynewsbd", "link_placement": "none", "include_description": True, "smart_caption": True, "smart_hashtags": True}
        art = {"title": "ঢাকায় শীতের দাপট বাড়ছে", "description": "তাপমাত্রা আরও কমতে পারে।", "source": "প্রথম আলো", "link": "https://ex.com/a"}
        cap = ED.build_caption(cfg, art)
        self.assertNotIn("https://", cap)
        self.assertNotIn("📰", cap)
        self.assertNotIn("👉", cap)
        self.assertNotIn("🌦", cap)
        self.assertIn("সূত্র: প্রথম আলো", cap)
        self.assertIn("#mynewsbd", cap)

    def test_triple_layer_deduplication(self):
        import common as C
        # ১. URL নরমালাইজেশন (http/https, www, utm query বাদ)
        self.assertEqual(
            C.norm_url("https://www.samakal.com/news/123?utm_source=fb#top"),
            C.norm_url("http://samakal.com/news/123/"),
        )
        # ২. ভিন্ন সাইটের প্রায় একই/সাবসেট শিরোনাম ধরা
        self.assertTrue(C.similar(
            "ঢাকায় শীতের তীব্রতা বাড়ছে",
            "রাজধানী ঢাকায় হঠাৎ শীতের তীব্রতা বাড়ছে, কমছে তাপমাত্রা",
            0.48,
        ))
        self.assertFalse(C.similar(
            "ঢাকায় শীতের তীব্রতা বাড়ছে",
            "বিশ্বকাপের ফাইনাল নিয়ে স্পেন ও মরক্কোর লড়াই",
            0.48,
        ))
        # ৩. pending ও posted তালিকা থেকেও ডুপ্লিকেট ধরা
        state = {
            "seen_urls": {},
            "seen_titles": [],
            "pending": {"1": {"link": "https://prothomalo.com/a", "title": "এইচএসসি সাপ্লিমেন্টারি পরীক্ষার ফল প্রকাশ"}},
            "posted": [{"link": "https://dhakapost.com/b", "title": "মেট্রোরেল চলাচল স্বাভাবিক হয়েছে"}],
        }
        self.assertTrue(C.is_seen(state, "https://www.prothomalo.com/a?ref=rss", "ভিন্ন শিরোনাম", 0.48))
        self.assertTrue(C.is_seen(state, "https://samakal.com/other", "এইচএসসি সাপ্লিমেন্টারি পরীক্ষার ফল প্রকাশ আজ", 0.48))
        self.assertTrue(C.is_seen(state, "https://jugantor.com/c", "রাজধানীতে মেট্রোরেল চলাচল স্বাভাবিক হয়েছে", 0.48))
        self.assertFalse(C.is_seen(state, "https://jugantor.com/d", "ক্রিকেট দলের নতুন কোচ ঘোষণা করল বিসিবি", 0.48))

    def test_safe_newsroom_language_without_asterisks(self):
        raw = "অভিযানে ৩৩ সন্ত্রাসী ও জঙ্গি নিহত, রক্তাক্ত সংঘর্ষে গণধর্ষণ ও আত্মহত্যা প্রতিরোধের দাবি"
        clean = ED.sanitize_safe_language(raw)
        self.assertNotIn("*", clean)
        self.assertNotIn("সন্ত্রাসী", clean)
        self.assertNotIn("জঙ্গি", clean)
        self.assertNotIn("গণধর্ষণ", clean)
        self.assertNotIn("আত্মহত্যা", clean)
        self.assertIn("সশস্ত্র সদস্য", clean)
        self.assertIn("সশস্ত্র গোষ্ঠী", clean)
        self.assertIn("দলবদ্ধ যৌন নিপীড়ন", clean)
        self.assertIn("অস্বাভাবিক মৃত্যু", clean)
        normal = "ঢাকায় শীতের তীব্রতা বেড়েছে"
        self.assertEqual(ED.sanitize_safe_language(normal), normal)

    def test_auto_card_tag_accuracy_and_safe_fallback(self):
        cfg = {"card_tag": "সর্বশেষ", "auto_card_tag": True}
        self.assertEqual(ED.resolve_card_tag(cfg, {"link": "https://www.prothomalo.com/sports/cricket/abc", "title": "খবর"}), "ক্রিকেট")
        self.assertEqual(ED.resolve_card_tag(cfg, {"link": "https://www.dhakapost.com/sports/509378", "title": "খবর"}), "খেলাধুলা")
        self.assertEqual(ED.resolve_card_tag(cfg, {"link": "https://www.dhakapost.com/law-courts/509380", "title": "খবর"}), "আইন-আদালত")
        self.assertEqual(ED.resolve_card_tag(cfg, {"link": "https://www.dhakapost.com/education/509387", "title": "খবর"}), "শিক্ষা")
        self.assertEqual(ED.resolve_card_tag(cfg, {"link": "https://www.prothomalo.com/politics/abc", "title": "খবর"}), "রাজনীতি")
        self.assertEqual(ED.resolve_card_tag(cfg, {"link": "https://www.prothomalo.com/technology/abc", "title": "খবর"}), "প্রযুক্তি")
        self.assertEqual(ED.resolve_card_tag(cfg, {"link": "https://www.dhakapost.com/national/509384", "title": "খবর"}), "জাতীয়")
        self.assertEqual(ED.resolve_card_tag(cfg, {"link": "https://www.bd-pratidin.com/city-news/2026/12/31/123", "title": "খবর"}), "দেশজুড়ে")
        # অস্পষ্ট Google News লিংক ও দুর্বল শিরোনাম -> ভুল ট্যাগ না দিয়ে নিরাপদে "সর্বশেষ"
        self.assertEqual(ED.resolve_card_tag(cfg, {"link": "https://news.google.com/rss/articles/xyz", "title": "নতুন একটি উদ্যোগ শুরু"}), "সর্বশেষ")
        # শক্তিশালী ২+ কীওয়ার্ড থাকলে সঠিক ট্যাগ
        self.assertEqual(ED.resolve_card_tag(cfg, {"link": "https://news.google.com/rss/articles/xyz", "title": "বিসিবির সিদ্ধান্তে ক্রিকেট দলের নতুন ম্যাচ ঘোষণা"}), "খেলাধুলা")

    def test_clean_image_url_strips_og_banner(self):
        import sources as S
        dirty = "https://images.prothomalo.com/prothomalo-bangla/2026-12/abc/photo.jpg?rect=0,0,1200,675&w=1200&auto=format%2Ccompress&ogImage=true&overlay=logo"
        clean = S.clean_image_url(dirty)
        self.assertNotIn("ogImage", clean)
        self.assertNotIn("overlay", clean)
        self.assertIn("w=1200", clean)

    def test_universal_clean_article_image_beats_branded_og(self):
        from bs4 import BeautifulSoup
        import sources as S
        html = '''
        <html><head><meta property="og:image" content="https://cdn.example.com/og/branded-banner.jpg"></head>
        <body><article>
          <img src="https://cdn.example.com/static/site-logo.png" width="120">
          <figure><img srcset="https://cdn.example.com/photos/clean-400.jpg 400w, https://cdn.example.com/photos/clean-1200.jpg 1200w" src="https://cdn.example.com/photos/clean-400.jpg"></figure>
        </article></body></html>
        '''
        soup = BeautifulSoup(html, "html.parser")
        picked = S._pick_clean_article_image(soup, "https://example.com/news/1", "https://cdn.example.com/og/branded-banner.jpg")
        self.assertEqual(picked, "https://cdn.example.com/photos/clean-1200.jpg")


    def test_recard_overrides_and_version(self):
        import main as M
        p = {"title": "পুরোনো শিরোনাম", "card_tag": "সর্বশেষ"}
        ch = M.apply_recard_overrides(p, " নতুন ব্রেকিং শিরোনাম ", " খেলাধুলা ")
        self.assertEqual(p["title"], "নতুন ব্রেকিং শিরোনাম")
        self.assertEqual(p["card_tag"], "খেলাধুলা")
        self.assertEqual(ch, ["শিরোনাম", "ট্যাগ"])
        ver_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bot", "VERSION")
        self.assertTrue(os.path.exists(ver_path))
        self.assertRegex(open(ver_path, encoding="utf-8").read().strip(), r"^\d+\.\d+\.\d+$")


    def test_highlight_markers_and_due_scheduler(self):
        from datetime import datetime, timezone
        import main as M
        self.assertEqual(M.strip_hl_markers("বাংলাদেশের [[বড় জয়]] এসেছে"), "বাংলাদেশের বড় জয় এসেছে")
        now = datetime(2026, 12, 31, 15, 0, tzinfo=timezone.utc)
        st = {"pending": {
            "1": {"scheduled_at": "2026-12-31T14:30:00+00:00"},
            "2": {"scheduled_at": "2026-12-31T18:00:00+00:00"},
            "3": {},
        }}
        self.assertEqual(M.due_scheduled_issues(st, now), ["1"])


    def test_accident_and_crime_tags_separated(self):
        cfg = {"card_tag": "সর্বশেষ", "auto_card_tag": True}
        self.assertEqual(ED.resolve_card_tag(cfg, {
            "link": "https://www.channelionline.com/train-hits-5-vehicles-1-killed/",
            "title": "ব্রাহ্মণবাড়িয়ায় ট্রেনের ধাক্কায় ৫ যানবাহন দুমড়ে-মুচড়ে নিহত ১",
        }), "দুর্ঘটনা")
        self.assertEqual(ED.resolve_card_tag(cfg, {
            "link": "https://www.channelionline.com/student-killed-loud-motorcycle-sound/",
            "title": "মোটরসাইকেলের বিকট শব্দ নিয়ে তর্কের জেরে স্কুলশিক্ষার্থীকে কুপিয়ে হত্যা",
        }), "অপরাধ")
        self.assertEqual(ED.resolve_card_tag(cfg, {
            "link": "https://example.com/accident/123",
            "title": "একটি খবর",
        }), "দুর্ঘটনা")


    def test_banglish_cleanup_priority_boost_and_font_scale(self):
        import main as M
        self.assertEqual(ED.clean_banglish_mix("রেল crossings-গুলোতে নিরাপত্তা দরকার\n#RailSafety"), "রেল ক্রসিং-গুলোতে নিরাপত্তা দরকার\n#RailSafety")
        # ইংরেজি শিরোনাম অপরিবর্তিত থাকে
        self.assertEqual(ED.clean_banglish_mix("Latest market price update today"), "Latest market price update today")
        # প্রায়োরিটি টপিক বুস্ট (+18)
        art = {"title": "বিসিবির সিদ্ধান্তে বাংলাদেশ ক্রিকেট দলের নতুন ম্যাচ ঘোষণা", "description": ""}
        s_norm, top, _, _ = ED.score_article(art, priority_topics=[])
        s_pri, _, _, r_pri = ED.score_article(art, priority_topics=[top])
        self.assertGreaterEqual(s_pri, s_norm)
        if s_norm < 100:
            self.assertGreater(s_pri, s_norm)
        self.assertIn("প্রায়োরিটি", r_pri)
        # recard font_scale override
        p = {"title": "শিরোনাম", "card_tag": "সর্বশেষ"}
        ch = M.apply_recard_overrides(p, font_scale="lg")
        self.assertEqual(p["font_scale"], "lg")
        self.assertIn("ফন্ট সাইজ", ch)


if __name__ == "__main__":
    unittest.main()
