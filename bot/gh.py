"""GitHub Issue ও লেবেল: অনুমোদনের জন্য।"""
import os, requests

API = lambda: os.environ.get("GITHUB_API", "https://api.github.com")


def _h():
    return {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Accept": "application/vnd.github+json"}


def repo():
    return os.environ["GITHUB_REPOSITORY"]


def ensure_labels():
    for name, color, desc in [("approve", "2da44e", "এটি দিলে কার্ড Facebook পেজে পোস্ট হবে"),
                              ("reject", "cf222e", "এটি দিলে কার্ড বাদ যাবে"),
                              ("posted", "8250df", "পোস্ট হয়ে গেছে"),
                              ("safety-review", "d97706", "সংবেদনশীল খবর — মানুষের যাচাই প্রয়োজন"),
                              ("scheduled", "1d4ed8", "নির্দিষ্ট সময়ে পোস্টের জন্য শিডিউল করা")]:
        requests.post("%s/repos/%s/labels" % (API(), repo()), headers=_h(),
                      json={"name": name, "color": color, "description": desc}, timeout=30)  # আগে থেকে থাকলে 422, সমস্যা নেই


def add_label(num, name):
    requests.post("%s/repos/%s/issues/%s/labels" % (API(), repo(), num), headers=_h(), json={"labels": [name]}, timeout=30)


def create_issue(title, body, labels=None):
    payload = {"title": title, "body": body}
    if labels:
        payload["labels"] = labels
    r = requests.post("%s/repos/%s/issues" % (API(), repo()), headers=_h(), json=payload, timeout=30)
    r.raise_for_status()
    return r.json()["number"]


def comment(num, text):
    requests.post("%s/repos/%s/issues/%s/comments" % (API(), repo(), num), headers=_h(), json={"body": text}, timeout=30)


def close(num, add_label=None):
    if add_label:
        requests.post("%s/repos/%s/issues/%s/labels" % (API(), repo(), num), headers=_h(), json={"labels": [add_label]}, timeout=30)
    requests.patch("%s/repos/%s/issues/%s" % (API(), repo(), num), headers=_h(), json={"state": "closed"}, timeout=30)


def remove_label(num, name):
    requests.delete("%s/repos/%s/issues/%s/labels/%s" % (API(), repo(), num, name), headers=_h(), timeout=30)


def get_issue(num):
    r = requests.get("%s/repos/%s/issues/%s" % (API(), repo(), num), headers=_h(), timeout=30)
    r.raise_for_status()
    return r.json()


def update_issue_body(num, body):
    r = requests.patch("%s/repos/%s/issues/%s" % (API(), repo(), num), headers=_h(), json={"body": body}, timeout=30)
    r.raise_for_status()


def delete_issue(node_id):
    """GitHub GraphQL দিয়ে Issue স্থায়ীভাবে মুছে ফেলে (শুধু repo admin টোকেনে কাজ করে)।"""
    if not node_id:
        return False
    tok = (os.environ.get("GH_ADMIN_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()
    if not tok:
        return False
    r = requests.post(
        "https://api.github.com/graphql",
        headers={"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json"},
        json={"query": "mutation($id:ID!){deleteIssue(input:{issueId:$id}){clientMutationId}}", "variables": {"id": node_id}},
        timeout=30,
    )
    if r.status_code != 200:
        return False
    j = r.json()
    return "errors" not in j
