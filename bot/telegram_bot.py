"""Telegram বট ইন্টিগ্রেশন: কার্ড ছবিসহ Approve/Reject বাটন পাঠানো ও রিপ্লাই পড়া।
টোকেন কখনোই লগে প্রিন্ট করা হয় না। TELEGRAM_BOT_TOKEN বা TELEGRAM_CHAT_ID না থাকলে নীরবে স্কিপ করে।"""
import os, json, requests


def _creds():
    tok = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    chat = (os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
    return tok, chat


def is_configured():
    tok, chat = _creds()
    return bool(tok and chat)


def _api(tok, method, data=None, files=None, timeout=30):
    url = "https://api.telegram.org/bot%s/%s" % (tok, method)
    if files:
        r = requests.post(url, data=data or {}, files=files, timeout=timeout)
    else:
        r = requests.post(url, json=data or {}, timeout=timeout)
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError("Telegram API ত্রুটি (%s): %s" % (method, j.get("description", "অজানা")))
    return j.get("result")


def send_text(text):
    tok, chat = _creds()
    if not tok or not chat:
        return False
    _api(tok, "sendMessage", {"chat_id": chat, "text": text[:4000]})
    return True


def notify_card(issue_num, jpeg_bytes, title, source, link="", score=0, reason="", safety_info=None, caption_preview=""):
    """নতুন কার্ড তৈরি হলে Telegram-এ ছবিসহ ✅ পোস্ট / ❌ বাদ বাটন পাঠায়।"""
    tok, chat = _creds()
    if not tok or not chat:
        return None
    header = "🆕 নতুন কার্ড #%s" % issue_num
    if safety_info:
        cat, kw = safety_info
        header = "⚠️ সেফটি রিভিউ #%s (%s — '%s')" % (issue_num, cat, kw)
    lines = [header, "", title]
    if score:
        lines.append("🔥 ভাইরাল স্কোর: %d/100 (%s)" % (score, reason or "সাধারণ"))
    lines.append("📰 সূত্র: " + source)
    if caption_preview:
        short = caption_preview.strip()
        if len(short) > 550:
            short = short[:547].rstrip() + "…"
        lines += ["", short]
    cap = "\n".join(lines)[:1020]
    row1 = [
        {"text": "✅ পোস্ট করুন", "callback_data": "approve:%s" % issue_num},
        {"text": "❌ বাদ দিন", "callback_data": "reject:%s" % issue_num},
    ]
    kb = [row1]
    if link:
        kb.append([{"text": "🔗 মূল খবর পড়ুন", "url": link}])
    res = _api(
        tok,
        "sendPhoto",
        data={
            "chat_id": chat,
            "caption": cap,
            "reply_markup": json.dumps({"inline_keyboard": kb}, ensure_ascii=False),
        },
        files={"photo": ("card.jpg", jpeg_bytes, "image/jpeg")},
        timeout=45,
    )
    return res.get("message_id") if isinstance(res, dict) else None


def poll_actions(state):
    """Telegram-এ চাপা Approve/Reject বাটনগুলো পড়ে [(action, issue_num, callback_id, message_id)] ফেরত দেয়।"""
    tok, chat = _creds()
    if not tok or not chat:
        return []
    offset = int(state.get("telegram_offset", 0))
    try:
        updates = _api(tok, "getUpdates", {"offset": offset, "timeout": 1, "allowed_updates": ["callback_query"]}, timeout=20)
    except Exception as ex:
        print("Telegram getUpdates ত্রুটি:", type(ex).__name__)
        return []
    actions = []
    max_id = offset - 1
    for u in updates or []:
        uid = int(u.get("update_id", 0))
        if uid > max_id:
            max_id = uid
        cb = u.get("callback_query") or {}
        from_chat = str((cb.get("message") or {}).get("chat", {}).get("id", ""))
        if from_chat != str(chat):
            continue
        data = str(cb.get("data") or "")
        if ":" not in data:
            continue
        act, num = data.split(":", 1)
        if act in ("approve", "reject") and num.isdigit():
            actions.append((act, num, cb.get("id"), (cb.get("message") or {}).get("message_id")))
    if max_id >= offset:
        state["telegram_offset"] = max_id + 1
    return actions


def ack_callback(cb_id, text):
    tok, _ = _creds()
    if not tok or not cb_id:
        return
    try:
        _api(tok, "answerCallbackQuery", {"callback_query_id": cb_id, "text": text[:190]})
    except Exception:
        pass


def mark_message(message_id, note):
    tok, chat = _creds()
    if not tok or not chat or not message_id:
        return
    try:
        _api(tok, "editMessageCaption", {"chat_id": chat, "message_id": message_id, "caption": note[:1000]})
    except Exception:
        pass


def test_connection():
    tok, chat = _creds()
    if not tok or not chat:
        return False, "TELEGRAM_BOT_TOKEN বা TELEGRAM_CHAT_ID সিক্রেট বসানো হয়নি"
    me = _api(tok, "getMe", {})
    uname = me.get("username", "bot")
    send_text("✅ NewsCard Studio Telegram বট সফলভাবে যুক্ত হয়েছে! (@%s)" % uname)
    return True, uname
