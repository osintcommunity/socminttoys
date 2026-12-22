#!/usr/bin/env python3
"""
DEV (dev.to) OSINT: public profile, linked GitHub / X accounts, articles, tags, reactions.
No key needed.
  python devto_osint.py ben
  python devto_osint.py https://dev.to/ben
"""
from __future__ import annotations

import argparse
from collections import Counter

import _profile as pf
import _toolkit as tk

API = "https://dev.to/api"


def _joined(v):
    """DEV gives "Jan 1, 2016"."""
    from datetime import datetime, timezone
    try:
        return datetime.strptime(v, "%b %d, %Y").replace(tzinfo=timezone.utc).isoformat()
    except (TypeError, ValueError):
        return tk.iso(v)


def main() -> None:
    ap = argparse.ArgumentParser(description="DEV OSINT")
    ap.add_argument("target")
    a = ap.parse_args()
    user = pf.clean_handle(a.target, r"dev\.to", r"[A-Za-z0-9_]{1,40}")
    if not user:
        tk.fail("error", f"Invalid DEV name: {a.target}")
    try:
        u = tk.get_json(f"{API}/users/by_username", params={"url": user}, allow=(404,))
    except tk.HttpError as e:
        tk.fail("rate_limited" if e.status in (403, 429) else "error", f"DEV API: {e}")
    if not u or not u.get("username"):
        tk.fail("not_found", f"No DEV user {user}")
    out = pf.new("devto", u["username"])
    out.update(display_name=u.get("name"), bio=u.get("summary"), avatar=u.get("profile_image"),
               profile_url=f"https://dev.to/{u['username']}", location=u.get("location"),
               created_at=_joined(u.get("joined_at")))
    if u.get("github_username"):
        out["socials"].append({"platform": "github", "handle": u["github_username"], "url": f"https://github.com/{u['github_username']}"})
    if u.get("twitter_username"):
        out["socials"].append({"platform": "twitter", "handle": u["twitter_username"], "url": f"https://x.com/{u['twitter_username']}"})
    if u.get("website_url"):
        pf.add_url(out, u["website_url"], "Website")
    pf.add_text_signals(out, u.get("summary") or "")
    try:
        arts = tk.get_json(f"{API}/articles", params={"username": u["username"], "per_page": 60}) or []
    except tk.HttpError:
        arts = []
    rows, tags, dts, reacts = [], Counter(), [], 0
    for x in arts:
        tg = x.get("tag_list") or []
        tags.update(tg)
        reacts += int(x.get("public_reactions_count") or 0)
        rows.append({"title": x.get("title"), "url": x.get("url"), "date": x.get("published_at"),
                     "meta": f"{x.get('public_reactions_count', 0)} reactions · {x.get('comments_count', 0)} comments"})
        if x.get("published_at"):
            dts.append(x["published_at"])
            pf.event(out, x["published_at"], f"Article: {(x.get('title') or '')[:70]}", x.get("url"))
    out["items"] = {"title": "Articles", "cols": ["Article", "Published", "Engagement"], "rows": rows}
    pf.stat(out, "Articles", len(rows))
    pf.stat(out, "Reactions", reacts)
    pf.stat(out, "Joined", u.get("joined_at"))
    pf.stat(out, "Location", u.get("location"))
    pf.event(out, out["created_at"], "DEV account created", out["profile_url"])
    if dts:
        dist = tk.distributions(dts)
        out["hours"], out["days"] = dist["hour_distribution"], dist["day_distribution"]
        out["last_seen"] = dist["last"]
    out["chart"] = {"title": "Article tags", "type": "hbar", "data": [{"label": k, "value": v} for k, v in tags.most_common(12)]}
    tk.emit(out)


if __name__ == "__main__":
    main()
