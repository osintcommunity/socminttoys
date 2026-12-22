#!/usr/bin/env python3
"""
Medium OSINT: public RSS feed of an author: name, articles, tags, publishing hours.
No key needed.
  python medium_osint.py ev
  python medium_osint.py https://medium.com/@ev
"""
from __future__ import annotations

import argparse
import re
from collections import Counter
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET

import _profile as pf
import _toolkit as tk

NS = {"dc": "http://purl.org/dc/elements/1.1/", "content": "http://purl.org/rss/1.0/modules/content/"}


def main() -> None:
    ap = argparse.ArgumentParser(description="Medium OSINT")
    ap.add_argument("target")
    a = ap.parse_args()
    user = pf.clean_handle(a.target, r"medium\.com", r"[A-Za-z0-9_.\-]{1,60}")
    if not user:
        tk.fail("error", f"Invalid Medium name: {a.target}")
    url = f"https://medium.com/@{user}"
    try:
        r = tk.get(f"https://medium.com/feed/@{user}", allow=(404, 410))
    except tk.HttpError as e:
        tk.fail("rate_limited" if e.status in (403, 429) else "error", f"Medium: {e}")
    if r.status_code in (404, 410) or "<rss" not in r.text[:400]:
        tk.fail("not_found", f"No Medium author @{user}")
    root = ET.fromstring(r.content)
    ch = root.find("channel")
    out = pf.new("medium", user)
    title = (ch.findtext("title") or "").strip()
    out.update(display_name=re.sub(r"^Stories by\s+|\s+on Medium$", "", title) or user, profile_url=url,
               bio=(ch.findtext("description") or "").strip() or None)
    img = ch.find("image")
    if img is not None:
        out["avatar"] = img.findtext("url")
    rows, tags, dts = [], Counter(), []
    for it in ch.findall("item"):
        link = (it.findtext("link") or "").split("?")[0]
        try:
            dt = parsedate_to_datetime(it.findtext("pubDate") or "")
        except (TypeError, ValueError):
            dt = None
        cats = [c.text for c in it.findall("category") if c.text]
        tags.update(cats)
        body = it.findtext("content:encoded", namespaces=NS) or ""
        pf.add_text_signals(out, tk.html_to_text(body)[:4000])
        rows.append({"title": it.findtext("title") or link, "url": link, "date": dt.isoformat() if dt else None, "meta": ", ".join(cats[:4])})
        if dt:
            dts.append(dt)
            pf.event(out, dt, f"Article: {(it.findtext('title') or '')[:70]}", link)
    if not rows and not out["display_name"]:
        tk.fail("not_found", f"No Medium author @{user}")
    out["items"] = {"title": "Latest articles", "cols": ["Article", "Published", "Tags"], "rows": rows}
    pf.stat(out, "Articles in feed", len(rows))
    pf.stat(out, "Distinct tags", len(tags))
    if dts:
        pf.stat(out, "Latest article", max(dts).date().isoformat())
        out["last_seen"] = max(dts).isoformat()
        dist = tk.distributions(dts)
        out["hours"] = dist["hour_distribution"]
        out["days"] = dist["day_distribution"]
    out["chart"] = {"title": "Most used tags", "type": "hbar", "data": [{"label": k, "value": v} for k, v in tags.most_common(12)]}
    out["domains"] = [d for d in out["domains"] if d not in ("medium.com", "cdn-images-1.medium.com", "miro.medium.com")]
    tk.emit(out)


if __name__ == "__main__":
    main()
