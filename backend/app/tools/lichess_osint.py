#!/usr/bin/env python3
"""
Lichess OSINT: public chess profile: real name / bio / links the player wrote, country flag,
account age, play time, ratings, recent opponents. No key needed.
  python lichess_osint.py DrNykterstein
  python lichess_osint.py https://lichess.org/@/DrNykterstein
"""
from __future__ import annotations

import argparse
import json
from collections import Counter

import _profile as pf
import _toolkit as tk

API = "https://lichess.org/api"


def main() -> None:
    ap = argparse.ArgumentParser(description="Lichess OSINT")
    ap.add_argument("target")
    a = ap.parse_args()
    user = pf.clean_handle(a.target.replace("/@/", "/"), r"lichess\.org", r"[A-Za-z0-9_\-]{2,30}")
    if not user:
        tk.fail("error", f"Invalid Lichess name: {a.target}")
    try:
        u = tk.get_json(f"{API}/user/{user}", allow=(404,))
    except tk.HttpError as e:
        tk.fail("rate_limited" if e.status == 429 else "error", f"Lichess API: {e}")
    if not u or not u.get("id") or u.get("disabled") and not u.get("createdAt"):
        tk.fail("not_found", f"No Lichess player {user}")
    p = u.get("profile") or {}
    name = " ".join(x for x in (p.get("realName"), p.get("firstName"), p.get("lastName")) if x) or None
    out = pf.new("lichess", u.get("username") or user)
    out.update(display_name=name or u.get("username"), bio=p.get("bio"), profile_url=u.get("url") or f"https://lichess.org/@/{user}",
               created_at=tk.iso(u["createdAt"] // 1000) if u.get("createdAt") else None,
               last_seen=tk.iso(u["seenAt"] // 1000) if u.get("seenAt") else None,
               location=p.get("location"), country=p.get("flag") or p.get("country"), verified=bool(u.get("verified")))
    pf.add_text_signals(out, p.get("bio") or "", p.get("links") or "")
    for line in (p.get("links") or "").split():
        if line.startswith("http"):
            pf.add_url(out, line)
    if u.get("title"):
        pf.stat(out, "Title", u["title"])
    pf.stat(out, "Games", (u.get("count") or {}).get("all"))
    pt = (u.get("playTime") or {}).get("total")
    if pt:
        pf.stat(out, "Play time", f"{pt // 3600} h")
    pf.stat(out, "Country / flag", out["country"])
    pf.stat(out, "FIDE rating (self-declared)", p.get("fideRating"))
    perfs = [(k, v) for k, v in (u.get("perfs") or {}).items() if isinstance(v, dict) and v.get("games")]
    out["chart"] = {"title": "Rating by time control", "type": "hbar",
                    "data": [{"label": k, "value": v.get("rating")} for k, v in sorted(perfs, key=lambda x: -(x[1].get("games") or 0))[:10]]}
    pf.event(out, out["created_at"], "Lichess account created", out["profile_url"])
    pf.event(out, out["last_seen"], "Last seen on Lichess", out["profile_url"])
    rows, opp, dts = [], Counter(), []
    try:
        r = tk.get(f"{API}/games/user/{user}", params={"max": 30, "moves": "false", "pgnInJson": "false"},
                   headers={"Accept": "application/x-ndjson"})
        for line in r.text.splitlines():
            try:
                g = json.loads(line)
            except ValueError:
                continue
            pl = g.get("players") or {}
            me_white = ((pl.get("white") or {}).get("user") or {}).get("id") == u.get("id")
            other = (pl.get("black" if me_white else "white") or {}).get("user") or {}
            on = other.get("name")
            if on:
                opp[on] += 1
            res = "draw" if not g.get("winner") else ("won" if (g["winner"] == "white") == me_white else "lost")
            dt = g.get("createdAt") // 1000 if g.get("createdAt") else None
            if dt:
                dts.append(dt)
            rows.append({"title": f"vs {on or 'anonymous'} ({g.get('speed', '')})", "url": f"https://lichess.org/{g.get('id')}",
                         "date": tk.iso(dt), "meta": res})
    except tk.HttpError:
        pass
    out["items"] = {"title": "Recent games", "cols": ["Game", "Played", "Result"], "rows": rows}
    out["opponents"] = [{"username": k, "count": v} for k, v in opp.most_common(20)]
    if dts:
        dist = tk.distributions(dts)
        out["hours"], out["days"] = dist["hour_distribution"], dist["day_distribution"]
    tk.emit(out)


if __name__ == "__main__":
    main()
