#!/usr/bin/env python3
"""
Chess.com OSINT: public player profile (name, country, location, join date, last online,
streaming links), ratings and recent opponents. No key needed.
  python chesscom_osint.py hikaru
  python chesscom_osint.py https://www.chess.com/member/hikaru
"""
from __future__ import annotations

import argparse
from collections import Counter

import _profile as pf
import _toolkit as tk

API = "https://api.chess.com/pub/player"


def jget(url: str):
    r = pf.browser_get(url)
    if r.status_code == 404:
        return None
    if r.status_code in (403, 429):
        tk.fail("rate_limited", f"Chess.com blocked the request (HTTP {r.status_code})")
    if r.status_code >= 400:
        tk.fail("error", f"Chess.com HTTP {r.status_code}")
    try:
        return r.json()
    except ValueError:
        return None


def main() -> None:
    ap = argparse.ArgumentParser(description="Chess.com OSINT")
    ap.add_argument("target")
    a = ap.parse_args()
    user = pf.clean_handle(a.target.replace("/member/", "/"), r"chess\.com", r"[A-Za-z0-9_\-]{2,30}")
    if not user:
        tk.fail("error", f"Invalid Chess.com name: {a.target}")
    user = user.lower()
    u = jget(f"{API}/{user}")
    if not u or not u.get("username"):
        tk.fail("not_found", f"No Chess.com player {user}")
    out = pf.new("chesscom", u["username"])
    cc = (u.get("country") or "").rsplit("/", 1)[-1] or None
    out.update(display_name=u.get("name") or u["username"], avatar=u.get("avatar"), profile_url=u.get("url"),
               created_at=tk.iso(u.get("joined")), last_seen=tk.iso(u.get("last_online")), location=u.get("location"),
               country=cc, verified=bool(u.get("verified")))
    for s in u.get("streaming_platforms") or []:
        pf.add_url(out, s.get("channel_url"), s.get("type"))
    if u.get("twitch_url"):
        pf.add_url(out, u["twitch_url"], "Twitch")
    pf.stat(out, "Title", u.get("title"))
    pf.stat(out, "Status", u.get("status"))
    pf.stat(out, "Followers", u.get("followers"))
    pf.stat(out, "Country", cc)
    pf.stat(out, "League", u.get("league"))
    pf.event(out, out["created_at"], "Chess.com account created", out["profile_url"])
    pf.event(out, out["last_seen"], "Last online on Chess.com", out["profile_url"])
    st = jget(f"{API}/{user}/stats") or {}
    data = []
    for k, v in st.items():
        if isinstance(v, dict) and (v.get("last") or {}).get("rating"):
            data.append({"label": k.replace("chess_", ""), "value": v["last"]["rating"]})
    out["chart"] = {"title": "Current rating by time control", "type": "hbar", "data": data}
    rows, opp, dts = [], Counter(), []
    arch = (jget(f"{API}/{user}/games/archives") or {}).get("archives") or []
    if arch:
        games = (jget(arch[-1]) or {}).get("games") or []
        for g in games[-30:][::-1]:
            me_white = (g.get("white") or {}).get("username", "").lower() == user
            me, other = (g.get("white"), g.get("black")) if me_white else (g.get("black"), g.get("white"))
            on = (other or {}).get("username")
            if on:
                opp[on] += 1
            dt = g.get("end_time")
            if dt:
                dts.append(dt)
            rows.append({"title": f"vs {on} ({g.get('time_class', '')})", "url": g.get("url"), "date": tk.iso(dt),
                         "meta": (me or {}).get("result", "")})
        pf.stat(out, "Months with games", len(arch))
        pf.event(out, arch[0].rsplit("/", 2)[-2] + "-" + arch[0].rsplit("/", 1)[-1] + "-01", "First month with games")
    out["items"] = {"title": "Recent games", "cols": ["Game", "Played", "Result"], "rows": rows}
    out["opponents"] = [{"username": k, "count": v} for k, v in opp.most_common(20)]
    if dts:
        dist = tk.distributions(dts)
        out["hours"], out["days"] = dist["hour_distribution"], dist["day_distribution"]
    tk.emit(out)


if __name__ == "__main__":
    main()
