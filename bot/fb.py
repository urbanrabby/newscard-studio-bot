"""Facebook Graph API: পেজে ছবি পোস্ট ও যাচাই। টোকেন কখনও লগে ছাপা হয় না।"""
import os, requests


class FBError(Exception):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.code = code


def _base(cfg):
    root = os.environ.get("FB_API_BASE", "https://graph.facebook.com")
    v = cfg.get("graph_version", "")
    return root + ("/" + v if v else "")


def _creds():
    pid, tok = os.environ.get("FB_PAGE_ID", "").strip(), os.environ.get("FB_PAGE_TOKEN", "").strip()
    if not pid or not tok:
        raise FBError("FB_PAGE_ID বা FB_PAGE_TOKEN সিক্রেট বসানো হয়নি")
    return pid, tok


def _check(r):
    try:
        j = r.json()
    except ValueError:
        raise FBError("Facebook থেকে অদ্ভুত উত্তর (HTTP %d)" % r.status_code)
    if "error" in j:
        e = j["error"]
        raise FBError("%s (কোড %s)" % (e.get("message", "অজানা ত্রুটি"), e.get("code")), e.get("code"))
    return j


def post_photo(cfg, jpeg_bytes, caption, published=True):
    pid, tok = _creds()
    r = requests.post("%s/%s/photos" % (_base(cfg), pid),
                      data={"message": caption, "published": "true" if published else "false", "access_token": tok},
                      files={"source": ("card.jpg", jpeg_bytes, "image/jpeg")}, timeout=90)
    j = _check(r)
    return j.get("post_id") or j.get("id"), j.get("id")


def delete_object(cfg, obj_id):
    _, tok = _creds()
    _check(requests.delete("%s/%s" % (_base(cfg), obj_id), params={"access_token": tok}, timeout=30))


def page_info(cfg):
    pid, tok = _creds()
    r = requests.get("%s/%s" % (_base(cfg), pid), params={"fields": "id,name,link", "access_token": tok}, timeout=30)
    return _check(r)


def post_comment(cfg, post_id, message):
    _, tok = _creds()
    r = requests.post("%s/%s/comments" % (_base(cfg), post_id),
                      data={"message": message, "access_token": tok}, timeout=30)
    return _check(r)


def post_url(post_id):
    return "https://www.facebook.com/" + str(post_id)
