"""অ্যাপের একই ডিজাইন (card/index.html) headless Chromium-এ চালিয়ে কার্ড বানায়।"""
import os, base64, json
from playwright.sync_api import sync_playwright
from common import ROOT


class SkipArticle(Exception):
    pass


class Renderer:
    def __init__(self, cfg):
        self.cfg = cfg

    def __enter__(self):
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch()
        return self

    def __exit__(self, *a):
        self.browser.close()
        self.pw.stop()

    def card(self, title, source, date_iso, image_path, card_tag=None, font_scale=None):
        c = self.cfg
        tag_val = (card_tag if card_tag is not None else c.get("card_tag", "")) or "সর্বশেষ"
        sc_key = (font_scale or c.get("headline_scale") or "md").strip().lower()
        sc_val = 0.85 if sc_key == "sm" else (1.14 if sc_key == "lg" else 1.0)
        page = self.browser.new_page(viewport={"width": 480, "height": 900})
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        try:
            page.goto("file://" + os.path.join(ROOT, "card", "index.html"))
            page.wait_for_function("typeof render==='function' && document.fonts.status!=='loading'")
            # অ্যাপের সেটিং বসানো
            page.evaluate("""([cat, font, size]) => {
                setCat(cat); H = size; cv.height = H; x = mainCtx;
                const f = document.getElementById('fontSel');
                if ([...f.options].some(o => o.value === font)) f.value = font;
            }""", [c["category"], c["font"], c["size"]])
            page.evaluate("""([t, s, d, site, tag, fr, ovVal]) => {
                const set = (id, v) => { const e = document.getElementById(id); if (e) e.value = v || ''; };
                set('head', t); set('credit', s); set('date', d); set('site', site); set('tag', tag);
                set('sub', ''); set('hl', '');
                FRI = fr; ov = ovVal;
            }""", [title, source, date_iso, c.get("site_text", ""), tag_val, c.get("frame", 0), c.get("colors")])
            # ছবি (না থাকলে ব্রেকিং রাডার ব্যাকড্রপ জেনারেট করে)
            if image_path and os.path.exists(image_path):
                page.set_input_files("#photo", image_path)
                page.wait_for_function("img !== null", timeout=20000)
                w = page.evaluate("img.width")
                if w < c.get("min_image_width", 500):
                    raise SkipArticle("ছবি ছোট (%dpx)" % w)
            else:
                page.evaluate("""async ([srcName]) => {
                    const bg = document.createElement('canvas');
                    bg.width = 2160; bg.height = 1620;
                    const g = bg.getContext('2d');
                    g.scale(2, 2);
                    const grad = g.createRadialGradient(540, 390, 40, 540, 390, 650);
                    grad.addColorStop(0, '#9e0000');
                    grad.addColorStop(0.55, '#4a0004');
                    grad.addColorStop(1, '#120304');
                    g.fillStyle = grad; g.fillRect(0, 0, 1080, 810);
                    // subtle radar rings
                    g.strokeStyle = 'rgba(255,228,92,0.14)'; g.lineWidth = 3;
                    for (const r of [140, 250, 360, 470]) {
                        g.beginPath(); g.arc(540, 405, r, 0, Math.PI * 2); g.stroke();
                    }
                    g.strokeStyle = 'rgba(255,255,255,0.06)'; g.lineWidth = 2;
                    for (let i = 0; i <= 1080; i += 90) { g.beginPath(); g.moveTo(i, 0); g.lineTo(i, 810); g.stroke(); }
                    for (let j = 0; j <= 810; j += 90) { g.beginPath(); g.moveTo(0, j); g.lineTo(1080, j); g.stroke(); }
                    g.fillStyle = '#ffe45c'; g.beginPath(); g.arc(540, 370, 24, 0, Math.PI * 2); g.fill();
                    g.fillStyle = 'rgba(255,228,92,0.22)'; g.beginPath(); g.arc(540, 370, 60, 0, Math.PI * 2); g.fill();
                    g.textAlign = 'center';
                    g.fillStyle = '#ffffff'; g.font = '800 54px "Hind Siliguri", sans-serif';
                    g.fillText('ব্রেকিং নিউজ', 540, 488);
                    g.fillStyle = 'rgba(255,228,92,0.92)'; g.font = '600 32px "Hind Siliguri", sans-serif';
                    g.fillText('সূত্র: ' + (srcName || 'NewsCard Studio'), 540, 545);
                    const im = new Image();
                    await new Promise((ok, no) => { im.onload = ok; im.onerror = no; im.src = bg.toDataURL('image/png'); });
                    img = im;
                }""", [source])
            # লোগো (ঐচ্ছিক)
            logo = os.path.join(ROOT, c.get("logo_file", "logo.png"))
            if c.get("logo_file") and os.path.exists(logo):
                page.set_input_files("#logoFile", logo)
                page.wait_for_function("logos.length>0", timeout=10000)
                page.evaluate("""async () => { const s = document.getElementById('logoSel');
                    s.length = 1; logos.forEach((l, i) => s.add(new Option(l.name, i))); s.value = '0'; await pickLogo(); }""")
                page.wait_for_function("!!logo && logo.complete && logo.naturalWidth > 0", timeout=10000)
            # ফন্ট (বাংলা ও ইংরেজি দুই সাবসেটই) লোড করা
            page.evaluate("""async ([t, f]) => {
                for (const w of [500, 600, 700, 800]) await document.fonts.load(w + ' 40px "' + f + '"', t + ' ABCabc০১২৩ খবর');
                await document.fonts.ready; }""", [title + " " + source, c["font"]])
            hd_scale = 2 if int(c.get("render_scale", 2) or 2) >= 2 else 1
            jpeg_q = float(c.get("jpeg_quality", 0.98) or 0.98)
            data_url = page.evaluate("""([i, sc, rscale, jq]) => {
                window._HL_SCALE = sc || 1;
                cv.width = 1080 * rscale;
                cv.height = H * rscale;
                x.setTransform(rscale, 0, 0, rscale, 0, 0);
                x.imageSmoothingEnabled = true;
                x.imageSmoothingQuality = 'high';
                render(i);
                return cv.toDataURL('image/jpeg', jq);
            }""", [c["layout"], sc_val, hd_scale, jpeg_q])
            if errs:
                raise RuntimeError("পেজ এরর: " + errs[0])
            return base64.b64decode(data_url.split(",", 1)[1])
        finally:
            page.close()
