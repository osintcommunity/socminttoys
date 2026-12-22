#!/usr/bin/env python3
"""
Linktree OSINT: a public link-in-bio page lists the person's own accounts and sites.
No key needed.
  python linktree_osint.py selenagomez
  python linktree_osint.py https://linktr.ee/selenagomez
"""
from __future__ import annotations

import argparse
import json
import re

import _profile as pf
import _toolkit as tk

SOCIAL_TYPES = {"INSTAGRAM": "instagram", "TIKTOK": "tiktok", "YOUTUBE": "youtube", "X": "twitter", "TWITTER": "twitter",
                "FACEBOOK": "facebook", "LINKEDIN": "linkedin", "GITHUB": "github", "SNAPCHAT": "snapchat", "TWITCH": "twitch",
                "TELEGRAM": "telegram", "REDDIT": "reddit", "THREADS": "threads", "DISCORD": "discord", "PINTEREST": "pinterest",
                "SPOTIFY": "spotify", "SOUNDCLOUD": "soundcloud", "APPLE_MUSIC": "applemusic", "WHATSAPP": "whatsapp", "KICK": "kick",
                "MASTODON": "mastodon", "BLUESKY": "bluesky", "EMAIL_ADDRESS": "email", "PATREON": "patreon"}


def main() -> None:
    ap = argparse.ArgumentParser(description="Linktree OSINT")
    ap.add_argument("target")
    a = ap.parse_args()
    user = pf.clean_handle(a.target, r"linktr\.ee", r"[A-Za-z0-9_.]{1,40}")
    if not user:
        tk.fail("error", f"Invalid Linktree name: {a.target}")
    url = f"https://linktr.ee/{user}"
    try:
        r = pf.browser_get(url)
    except Exception as e:  # noqa: BLE001
        tk.fail("error", f"Linktree: connection failed ({e})")
    if r.status_code == 404:
        tk.fail("not_found", f"No Linktree page named {user}")
    if r.status_code in (403, 429):
        tk.fail("rate_limited", f"Linktree blocked the request (HTTP {r.status_code})")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', r.text, re.S)
    if not m:
        tk.fail("not_found", f"No public Linktree page for {user}")
    pp = (json.loads(m.group(1)).get("props") or {}).get("pageProps") or {}
    acc = pp.get("account") or {}
    if not acc:
        tk.fail("not_found", f"No Linktree page named {user}")

    out = pf.new("linktree", acc.get("username") or user)
    out.update(display_name=(pp.get("pageTitle") or acc.get("pageTitle") or "").lstrip("@") or None,
               bio=pp.get("description") or acc.get("description"), avatar=acc.get("profilePictureUrl") or pp.get("customAvatar"),
               profile_url=url, created_at=tk.iso(int(acc["createdAt"]) // 1000) if acc.get("createdAt") else None,
               last_seen=tk.iso(int(acc["updatedAt"]) // 1000) if acc.get("updatedAt") else None,
               country=acc.get("country"), location=acc.get("timezone"), verified=bool(pp.get("isProfileVerified")))
    pf.add_text_signals(out, out["bio"] or "")
    for s in pp.get("socialLinks") or acc.get("socialLinks") or []:
        typ, link = str(s.get("type") or "").upper(), s.get("url") or ""
        if typ == "EMAIL_ADDRESS":
            e = link.replace("mailto:", "")
            if e and e not in out["emails"]:
                out["emails"].append(e)
            continue
        found = tk.find_socials(link)
        if found:
            for f in found:
                if (f["platform"], f["handle"].lower()) not in {(x["platform"], x["handle"].lower()) for x in out["socials"]}:
                    out["socials"].append(f)
        else:
            out["links"].append({"title": typ.replace("_", " ").title(), "url": link})
            d = tk.domain_of(link)
            if d and d not in out["domains"]:
                out["domains"].append(d)
    rows = []
    for l in pp.get("links") or []:
        lu = l.get("url") or ""
        if not lu:
            continue
        rows.append({"title": l.get("title") or lu, "url": lu, "date": None, "meta": tk.domain_of(lu) or ""})
        pf.add_url(out, lu, l.get("title"))
    out["items"] = {"title": "Links on the page", "cols": ["Link", "Site"], "rows": rows}
    pf.stat(out, "Links", len(rows))
    pf.stat(out, "Social icons", len(pp.get("socialLinks") or []))
    pf.stat(out, "Country", out["country"])
    pf.stat(out, "Time zone", acc.get("timezone"))
    pf.stat(out, "Verified", "yes" if out["verified"] else "no")
    pf.event(out, out["created_at"], "Linktree page created", url)
    pf.event(out, out["last_seen"], "Linktree page last updated", url)
    dom = {}
    for rw in rows:
        dom[rw["meta"]] = dom.get(rw["meta"], 0) + 1
    out["chart"] = {"title": "Linked sites", "type": "hbar", "data": [{"label": k, "value": v} for k, v in sorted(dom.items(), key=lambda x: -x[1])[:12] if k]}
    tk.emit(out)


if __name__ == "__main__":
    main()
