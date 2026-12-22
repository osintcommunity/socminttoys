#!/usr/bin/env python3
"""
Duolingo OSINT: public profile: display name, languages being learned, account creation,
streak, XP, whether Facebook / Google are linked. Users can be looked up by username or
e-mail (Duolingo's own public search). No key needed.
  python duolingo_osint.py luis
  python duolingo_osint.py name@example.com
"""
from __future__ import annotations

import argparse
import re

import _profile as pf
import _toolkit as tk

API = "https://www.duolingo.com/2017-06-30/users"


def main() -> None:
    ap = argparse.ArgumentParser(description="Duolingo OSINT")
    ap.add_argument("target")
    a = ap.parse_args()
    t = (a.target or "").strip()
    m = re.search(r"duolingo\.com/profile/([A-Za-z0-9_.\-]+)", t, re.I)
    if m:
        t = m.group(1)
    by = "email" if "@" in t.lstrip("@") and "." in t else "username"
    t = t.lstrip("@") if by == "username" else t
    if not t:
        tk.fail("error", "Empty Duolingo target")
    try:
        d = tk.get_json(API, params={by: t}, allow=(404,))
    except tk.HttpError as e:
        tk.fail("rate_limited" if e.status in (403, 429) else "error", f"Duolingo: {e}")
    users = (d or {}).get("users") or []
    if not users:
        tk.fail("not_found", f"No Duolingo user for {by} {t}")
    u = users[0]
    out = pf.new("duolingo", u.get("username") or t)
    pic = u.get("picture") or ""
    if pic.startswith("//"):
        pic = "https:" + pic
    out.update(display_name=u.get("name") or u.get("username"), bio=u.get("bio") or None,
               avatar=(pic + "/xlarge") if pic and "ssr-avatars" in pic else (pic or None),
               profile_url=f"https://www.duolingo.com/profile/{u.get('username')}",
               created_at=tk.iso(u.get("creationDate")), verified=bool(u.get("hasPlus")))
    if by == "email":
        out["emails"].append(t.lower())
    pf.add_text_signals(out, u.get("bio") or "")
    courses = u.get("courses") or []
    rows = [{"title": f"{c.get('title')} (from {c.get('fromLanguage')})", "url": None, "date": None,
             "meta": f"{c.get('xp', 0)} XP"} for c in courses]
    out["items"] = {"title": "Courses", "cols": ["Course", "", "Progress"], "rows": rows}
    out["chart"] = {"title": "XP by course", "type": "hbar", "data": [{"label": c.get("title"), "value": c.get("xp") or 0} for c in courses][:12]}
    pf.stat(out, "Courses", len(courses))
    pf.stat(out, "Total XP", u.get("totalXp"))
    pf.stat(out, "Streak", u.get("streak"))
    pf.stat(out, "Learning", u.get("learningLanguage"))
    pf.stat(out, "UI language", u.get("fromLanguage"))
    pf.stat(out, "Facebook linked", "yes" if u.get("hasFacebookId") else "no")
    pf.stat(out, "Google linked", "yes" if u.get("hasGoogleId") else "no")
    pf.stat(out, "Phone verified", "yes" if u.get("hasPhoneNumber") else None)
    pf.stat(out, "Super / Plus", "yes" if u.get("hasPlus") else "no")
    pf.event(out, out["created_at"], "Duolingo account created", out["profile_url"])
    st = u.get("streakData") or {}
    cur = st.get("currentStreak") or {}
    if cur.get("startDate"):
        pf.event(out, cur["startDate"], f"Current streak started ({cur.get('length', '')} days)")
    out["lookup"] = {"by": by, "value": t}
    tk.emit(out)


if __name__ == "__main__":
    main()
