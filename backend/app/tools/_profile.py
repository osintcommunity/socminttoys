"""
Shared output shape for the profile sources of SOCMINT Toys
(Linktree, Medium, DEV, Lichess, Chess.com, Duolingo).

Every tool prints one JSON object:
  platform, username, display_name, bio, avatar, profile_url, created_at, last_seen,
  location, country, verified, stats[{k,v}], socials[{platform,handle,url}],
  links[{title,url}], emails[], domains[], items{title,cols,rows[{title,url,date,meta}]},
  events[{date,label,url}], chart{title,type,data[{label,value}]}
The UI, graph, timeline and identity matching read this shape for all of them.
"""
from __future__ import annotations

import re

import _toolkit as tk


def browser_get(url: str, **kw):
    """GET with a real browser TLS fingerprint (curl_cffi), falling back to requests."""
    import os
    try:
        from curl_cffi import requests as creq
        proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("ALL_PROXY")
        return creq.get(url, impersonate="chrome", timeout=25,
                        proxies={"http": proxy, "https": proxy} if proxy else None, **kw)
    except ImportError:
        return tk.S.get(url, timeout=25, **kw)


def new(platform: str, username: str) -> dict:
    return {"platform": platform, "username": username, "display_name": None, "bio": None, "avatar": None,
            "profile_url": None, "created_at": None, "last_seen": None, "location": None, "country": None,
            "verified": False, "stats": [], "socials": [], "links": [], "emails": [], "domains": [],
            "items": None, "events": [], "chart": None}


def stat(out: dict, k: str, v) -> None:
    if v not in (None, "", [], {}):
        out["stats"].append({"k": k, "v": v})


def add_text_signals(out: dict, *texts: str) -> None:
    """Pull e-mails, social accounts and domains out of free text (bio, links)."""
    blob = "\n".join(t for t in texts if t)
    for e in tk.find_emails(blob):
        if e not in out["emails"]:
            out["emails"].append(e)
    have = {(s["platform"], s["handle"].lower()) for s in out["socials"]}
    for s in tk.find_socials(blob):
        key = (s["platform"], s["handle"].lower())
        if key not in have:
            have.add(key)
            out["socials"].append(s)
    for u in tk.find_urls(blob):
        d = tk.domain_of(u)
        if d and d not in out["domains"]:
            out["domains"].append(d)


def add_url(out: dict, url: str, title: str | None = None) -> None:
    if not url:
        return
    out["links"].append({"title": title or url, "url": url})
    add_text_signals(out, url)


def event(out: dict, date, label: str, url: str | None = None) -> None:
    iso = tk.iso(date)
    if iso:
        out["events"].append({"date": iso, "label": label, "url": url})


def clean_handle(raw: str, host_pattern: str, allowed: str = r"[A-Za-z0-9_.\-]{1,40}") -> str | None:
    t = (raw or "").strip().rstrip("/")
    m = re.search(host_pattern + r"/@?(" + allowed + ")", t, re.I)
    if m:
        return m.group(1)
    t = t.lstrip("@")
    return t if re.fullmatch(allowed, t) else None
