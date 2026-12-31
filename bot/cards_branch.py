"""অনুমোদনের অপেক্ষায় থাকা কার্ডের ছবি `cards` ব্র্যাঞ্চে রাখা হয় (main ব্র্যাঞ্চ ভারী হয় না)।
প্রতিবার ব্র্যাঞ্চটি নতুন করে এক কমিটে সাজানো হয়, তাই পুরোনো ছবি জমে না।"""
import os, shutil, subprocess
from common import ROOT

CARDS = os.path.join(ROOT, "cards")


def _git(*a, check=True):
    return subprocess.run(["git", *a], cwd=ROOT, check=check, capture_output=True, text=True)


def pull():
    os.makedirs(CARDS, exist_ok=True)
    r = _git("fetch", "origin", "cards", check=False)
    if r.returncode == 0:
        _git("checkout", "FETCH_HEAD", "--", "cards", check=False)
        _git("reset", "-q", "HEAD", "--", "cards", check=False)


def push(keep_files):
    """keep_files: যে ফাইলগুলো থাকবে (cards/ এর ভেতরের নাম)।"""
    for f in os.listdir(CARDS):
        if f not in keep_files:
            os.remove(os.path.join(CARDS, f))
    tmp = os.path.join(ROOT, ".cards_tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(tmp, "cards"))
    for f in keep_files:
        src = os.path.join(CARDS, f)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(tmp, "cards", f))
    if not keep_files:
        open(os.path.join(tmp, "cards", ".keep"), "w").close()
    env = dict(os.environ, GIT_DIR=os.path.join(tmp, ".git"), GIT_WORK_TREE=tmp)
    tok = os.environ.get("GITHUB_TOKEN", "")
    def g(*a):
        subprocess.run(["git", *a], cwd=tmp, env=env, check=True, capture_output=True, text=True)
    g("init", "-q", "-b", "cards")
    g("config", "user.name", "news-card-bot")
    g("config", "user.email", "bot@users.noreply.github.com")
    remote = subprocess.run(["git", "remote", "get-url", "origin"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if tok and remote.startswith("https://github.com/"):
        import base64
        b64 = base64.b64encode(("x-access-token:" + tok).encode()).decode()
        env["GIT_CONFIG_COUNT"] = "1"
        env["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"
        env["GIT_CONFIG_VALUE_0"] = "AUTHORIZATION: basic " + b64
    g("add", "-A")
    g("commit", "-q", "-m", "pending cards")
    g("push", "-q", "-f", remote, "cards:cards")
    shutil.rmtree(tmp, ignore_errors=True)
