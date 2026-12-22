"""
Profile sources of SOCMINT Toys: Linktree, Medium, DEV, Lichess, Chess.com, Duolingo.

All six tools print the shared shape from tools/_profile.py, so one adapter class and one
graph converter serve them. Each source still has its own router (/api/socmint/<id>/scan),
its own tool script (hashed into the evidence record) and its own page in the UI.
"""
from __future__ import annotations

import re
from typing import Any

from app.core.adapter import PlatformAdapter
from app.modules._common import G, make_router, raise_tool_error, slug

LABEL = {"linktree": "Linktree", "medium": "Medium", "devto": "DEV", "lichess": "Lichess", "chesscom": "Chess.com", "duolingo": "Duolingo"}
PATTERN = {
    "linktree": (r"linktr\.ee/([A-Za-z0-9_.]{1,40})", r"^[A-Za-z0-9_.]{1,40}$"),
    "medium": (r"medium\.com/@?([A-Za-z0-9_.\-]{1,60})", r"^[A-Za-z0-9_.\-]{1,60}$"),
    "devto": (r"dev\.to/([A-Za-z0-9_]{1,40})", r"^[A-Za-z0-9_]{1,40}$"),
    "lichess": (r"lichess\.org/(?:@/)?([A-Za-z0-9_\-]{2,30})", r"^[A-Za-z0-9_\-]{2,30}$"),
    "chesscom": (r"chess\.com/(?:member/)?([A-Za-z0-9_\-]{2,30})", r"^[A-Za-z0-9_\-]{2,30}$"),
    "duolingo": (r"duolingo\.com/profile/([A-Za-z0-9_.\-]{1,40})", r"^[A-Za-z0-9_.\-]{1,40}$"),
}
EXAMPLES = {
    "linktree": ["selenagomez", "https://linktr.ee/selenagomez"],
    "medium": ["ev", "https://medium.com/@ev"],
    "devto": ["ben", "https://dev.to/ben"],
    "lichess": ["DrNykterstein", "https://lichess.org/@/DrNykterstein"],
    "chesscom": ["hikaru", "https://www.chess.com/member/hikaru"],
    "duolingo": ["luis", "name@example.com"],
}


class ProfileAdapter(PlatformAdapter):
    capabilities = ["scan"]
    cache_ttl = 900

    def classify(self, raw: str) -> tuple[str, str]:
        t = (raw or "").strip().rstrip("/")
        if not t:
            raise ValueError("Empty input")
        url_re, plain_re = PATTERN[self.platform]
        m = re.search(url_re, t, re.I)
        if m:
            return ("username", m.group(1))
        if self.platform == "duolingo" and re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", t):
            return ("email", t.lower())
        t = t.lstrip("@")
        if not re.match(plain_re, t):
            raise ValueError(f"Invalid {LABEL[self.platform]} name: {raw}")
        return ("username", t)

    async def scan(self, target_type: str, value: str) -> dict[str, Any]:
        result = await self._run_tool(target_type, value, [value], timeout=90)
        raise_tool_error(result, LABEL[self.platform])
        return result

    def to_graph(self, data: dict[str, Any]) -> dict[str, list]:
        return convert(data)


def convert(d: dict[str, Any]) -> dict[str, list]:
    g = G()
    plat, user = d.get("platform"), d.get("username")
    if not plat or not user:
        return g.export()
    label = LABEL.get(plat, plat)
    meta = {"Platform": label, "Username": user, "Bio": (d.get("bio") or "")[:160], "Location": d.get("location"),
            "Country": d.get("country"), "Created": (d.get("created_at") or "")[:10], "Last seen": (d.get("last_seen") or "")[:10],
            "Profile": d.get("profile_url")}
    for s in d.get("stats") or []:
        meta.setdefault(s["k"], s["v"])
    pid = g.node(f"p_{plat}_{slug(user)}", "person", d.get("display_name") or user, meta)
    uid = g.node(f"u_{plat}_{slug(user)}", "username", f"@{user}", {"Platforms": label, "Profile": d.get("profile_url")})
    g.edge(pid, uid, "owns")
    for s in d.get("socials") or []:
        g.social(pid, s.get("platform"), s.get("handle"), s.get("url"), source=f"{label} profile")
    for e in d.get("emails") or []:
        g.email(pid, e, f"{label} profile")
    for dm in (d.get("domains") or [])[:25]:
        g.domain(pid, dm, f"{label} profile")
    for o in (d.get("opponents") or [])[:20]:
        oid = g.node(f"u_{plat}_{slug(o['username'])}", "username", f"@{o['username']}", {"Platforms": label, "Games together": o.get("count")})
        g.edge(uid, oid, "played", o.get("count"))
    return g.export()


def _factory(platform: str, script: str):
    return type(f"{LABEL[platform].replace('.', '')}Adapter", (ProfileAdapter,), {"platform": platform, "script": script})


ADAPTER_CLASSES = {p: _factory(p, f"{p}_osint.py") for p in LABEL}
routers = [make_router(p, ADAPTER_CLASSES[p], EXAMPLES[p], max_targets=10,
                       input_types=["username", "email"] if p == "duolingo" else ["username"]) for p in LABEL]
