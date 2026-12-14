"""Update lifetime.json: signed list of (hashed) logins with a lifetime unlock.

Runs in GitHub Actions. Reads your sponsors with SPONSORS_TOKEN (your classic PAT, scope
read:user), adds every one-time sponsorship >= LIFETIME_USD plus MANUAL_LIFETIME logins,
never removes anyone, signs the result with LICENSE_PRIVATE_KEY (Ed25519 PEM) and writes
lifetime.json. GitHub only lists one-time sponsors for 30 days, so this must run at least
every few days — the workflow runs every 6 hours.

Logins are stored as sha256("eg4l:" + login.lower()) so the public file doesn't list sponsors.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request

from cryptography.hazmat.primitives import serialization

LIFETIME_USD = int(os.environ.get("LIFETIME_USD", "100"))
FILE = os.environ.get("LIFETIME_FILE", "lifetime.json")


def b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def h(login: str) -> str:
    return hashlib.sha256(f"eg4l:{login.strip().lower()}".encode()).hexdigest()


def gql(token: str, query: str, variables: dict) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {token}", "User-Agent": "eg4-lifetime-action",
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        hint = " SPONSORS_TOKEN is wrong or expired; make a new classic token with read:user." if e.code == 401 else ""
        raise SystemExit(f"GitHub API returned HTTP {e.code}.{hint}")
    if d.get("errors"):
        raise SystemExit("GraphQL error: " + "; ".join(e.get("message", "") for e in d["errors"]))
    return d["data"]


def one_time_sponsors(token: str) -> set[str]:
    q = """query($after: String) { viewer { sponsorshipsAsMaintainer(first: 100, after: $after, includePrivate: true) {
             pageInfo { hasNextPage endCursor }
             nodes { isOneTimePayment tier { monthlyPriceInDollars isOneTime }
                     sponsorEntity { ... on User { login } ... on Organization { login } } } } } }"""
    out, after = set(), None
    while True:
        page = gql(token, q, {"after": after})["viewer"]["sponsorshipsAsMaintainer"]
        for n in page["nodes"]:
            t = n.get("tier") or {}
            login = (n.get("sponsorEntity") or {}).get("login")
            if login and (n.get("isOneTimePayment") or t.get("isOneTime")) and int(t.get("monthlyPriceInDollars") or 0) >= LIFETIME_USD:
                out.add(login)
        if not page["pageInfo"]["hasNextPage"]:
            return out
        after = page["pageInfo"]["endCursor"]


def main() -> int:
    token = os.environ.get("SPONSORS_TOKEN", "")
    pem = os.environ.get("LICENSE_PRIVATE_KEY", "")
    if not token or not pem:
        raise SystemExit("SPONSORS_TOKEN and LICENSE_PRIVATE_KEY secrets are required")
    pem = pem.replace("\\n", "\n").strip() + "\n"
    try:
        key = serialization.load_pem_private_key(pem.encode(), password=None)
    except Exception as e:
        raise SystemExit(f"LICENSE_PRIVATE_KEY is not a valid PEM private key ({e}). Paste the whole "
                         "private_key.pem including the BEGIN/END lines.")
    old: set[str] = set()
    last_update = 0
    if os.path.exists(FILE):
        doc = json.load(open(FILE))
        try:  # refuse to build on a tampered file
            key.public_key().verify(b64d(doc["sig"]), doc["payload"].encode())
        except Exception:
            prev = json.loads(b64d(doc["payload"]))
            if not prev.get("hashes"):  # empty starter list signed with another key: safe to replace
                print("Existing lifetime.json was signed with a different key and is empty; replacing it.")
                doc = None
            else:
                raise SystemExit("lifetime.json is not signed by LICENSE_PRIVATE_KEY. Use the same private_key.pem "
                                 "whose public key is in the app (licensing.py PUBLIC_KEY).")
    if os.path.exists(FILE) and doc is not None:
        prev = json.loads(b64d(doc["payload"]))
        old, last_update = set(prev["hashes"]), prev.get("updated", 0)
    logins = one_time_sponsors(token)
    logins |= {x.strip() for x in os.environ.get("MANUAL_LIFETIME", "").split(",") if x.strip()}
    hashes = old | {h(x) for x in logins}
    # GitHub disables scheduled workflows in repos with no activity for 60 days, so refresh
    # the file (a commit) at least every 30 days even when nothing changed.
    if hashes == old and os.path.exists(FILE) and time.time() - last_update < 30 * 86400:
        print(f"No change ({len(hashes)} lifetime supporters).")
        return 0
    payload = b64e(json.dumps({"v": 1, "updated": int(time.time()), "hashes": sorted(hashes)},
                              separators=(",", ":")).encode())
    sig = b64e(key.sign(payload.encode()))
    with open(FILE, "w") as f:
        json.dump({"payload": payload, "sig": sig}, f, indent=1)
        f.write("\n")
    print(f"lifetime.json updated: {len(hashes)} lifetime supporters ({len(hashes - old)} new).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
