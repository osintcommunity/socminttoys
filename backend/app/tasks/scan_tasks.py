"""
Tarama gorevi - yerel thread pool'da calisir (Celery yok).

Akis (her hedef icin):
  1. adapter.scan()            -> modulun kendi dogrulanmis ciktisi
  2. ham tool ciktisi (cache)  -> Pydantic'in dusurdugu alanlari geri ekle
  3. adapter.to_graph()        -> modulun kendi graph donusturucusu
  4. enrich.enrich_graph()     -> iliski grafigi (yorumcular, mention, hashtag...)
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import math
import logging
import os
import re
import time
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any

from app.core import job_store
from app.core.cache import cache
from app.core.tool_runner import FORCE_PROXY
from app.core.enrich import build_graph, fill_missing
from app.schemas.common import TargetResult, TargetStatus

logger = logging.getLogger(__name__)


ADAPTERS = {
    "github": ("app.modules.github", "GithubAdapter"),
    "mastodon": ("app.modules.mastodon", "MastoAdapter"),
    "reddit": ("app.modules.reddit", "RedditAdapter"),
    "snapchat": ("app.modules.snapchat", "SnapAdapter"),
    "tiktok": ("app.modules.tiktok", "TikTokAdapter"),
    "youtube": ("app.modules.youtube", "YouTubeAdapter"),
    "telegram": ("app.modules.telegram", "TelegramAdapter"),
    "keybase": ("app.modules.keybase", "KeybaseAdapter"),
    "steam": ("app.modules.steam", "SteamAdapter"),
    "gravatar": ("app.modules.gravatar", "GravatarAdapter"),
    "gitlab": ("app.modules.gitlab", "GitLabAdapter"),
    "hackernews": ("app.modules.hackernews", "HackerNewsAdapter"),
    "stackexchange": ("app.modules.stackexchange", "StackExchangeAdapter"),
    "wayback": ("app.modules.wayback", "WaybackAdapter"),
    "x": ("app.modules.x", "XAdapter"),
    "linkedin": ("app.modules.linkedin", "LinkedInAdapter"),
    "instagram": ("app.modules.instagram", "InstagramAdapter"),
    "bluesky": ("app.modules.bluesky", "BlueskyAdapter"),
    "twitch": ("app.modules.twitch", "TwitchAdapter"),
    "discord": ("app.modules.discord", "DiscordAdapter"),
    "kick": ("app.modules.kick", "KickAdapter"),
    "hashtagmap": ("app.modules.hashtagmap", "HashtagMapAdapter"),
    "keyword": ("app.modules.keyword", "KeywordAdapter"),
    **{p: ("app.modules.profiles", p) for p in ("linktree", "medium", "devto", "lichess", "chesscom", "duolingo")},
}


# Sources that only work with an API key. Without it the scan stops with a clear
# "needs_key" status instead of returning sample data.
REQUIRED_KEYS: dict[str, tuple[str, ...]] = {
    "youtube": ("YOUTUBE_API_KEY",),
    "x": ("X_BEARER_TOKEN",),
    "instagram": ("HIKERAPI_TOKEN",),
    "twitch": ("TWITCH_CLIENT_ID", "TWITCH_CLIENT_SECRET"),
}


# Signs that a source refused this connection (block, WAF, reset), not that the account is missing.
_BLOCK_HINTS = ("http 0", "403", "blocked", "bot-block", "engelle", "captcha", "connection", "reset", "rate_limit", "429")


def _tor_retry_url(status: TargetStatus, msg: str) -> str | None:
    if status not in (TargetStatus.RATE_LIMITED, TargetStatus.ERROR):
        return None
    if not any(h in msg.lower() for h in _BLOCK_HINTS):
        return None
    try:
        from app.core.settings_store import auto_tor_url
        return auto_tor_url()
    except Exception:  # noqa: BLE001
        return None


def missing_keys(platform: str) -> list[str]:
    return [k for k in REQUIRED_KEYS.get(platform, ()) if not os.environ.get(k)]


def _get_adapter(platform: str):
    """Platform ismine gore adapter instance - lazy import."""
    if platform not in ADAPTERS:
        raise ValueError(f"Bilinmeyen platform: {platform}")
    import importlib
    mod, cls = ADAPTERS[platform]
    m = importlib.import_module(mod)
    if hasattr(m, "ADAPTER_CLASSES") and cls in m.ADAPTER_CLASSES:
        return m.ADAPTER_CLASSES[cls]()
    return getattr(m, cls)()


_JS_MAX_INT = 2 ** 53


def js_safe(o: Any) -> Any:
    """Tarayicidan gidip gelince degismeyecek bicim: 2^53 ustu tamsayilar metne, NaN/sonsuz null'a."""
    if isinstance(o, bool) or o is None:
        return o
    if isinstance(o, int):
        return str(o) if abs(o) > _JS_MAX_INT else o
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {str(k): js_safe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [js_safe(v) for v in o]
    return o


def _canon(o: Any) -> Any:
    # JSON.parse/stringify 5.0 -> 5 yapar; hash tarayicidan donen veriyle ayni cikmali.
    if isinstance(o, float) and math.isfinite(o) and o.is_integer() and abs(o) <= _JS_MAX_INT:
        return int(o)
    if isinstance(o, dict):
        return {str(k): _canon(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_canon(v) for v in o]
    return o


def canonical_json(data: Any) -> str:
    """Delil hash'i icin kanonik JSON (anahtar sirali, bosluksuz, UTF-8; tam sayi degerli ondaliklar tamsayi)."""
    return json.dumps(_canon(js_safe(data)), sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def sha256_of(data: Any) -> str:
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()


@lru_cache(maxsize=64)
def _file_sha256(path: str, mtime: float) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def tool_fingerprint(adapter) -> dict[str, Any]:
    from app.core.tool_runner import TOOLS_DIR
    override = os.environ.get(f"SOCMINT_SCRIPT_{adapter.platform.upper()}")
    path = TOOLS_DIR / (override or adapter.script)
    try:
        return {"tool": adapter.script, "tool_sha256": _file_sha256(str(path), path.stat().st_mtime)}
    except OSError:
        return {"tool": adapter.script, "tool_sha256": None}


def _clean_tool_msg(msg: str) -> str:
    """'Tool crashed exit=2: X not found ...\nERROR: ...' -> 'X not found ...'"""
    m = re.sub(r"^Tool crashed exit=\d+:\s*", "", msg.strip())
    return m.splitlines()[0].strip() if m else msg


def _classify_error(e: Exception) -> tuple[TargetStatus, str]:
    msg = str(e)
    low = msg.lower()
    if isinstance(e, LookupError):
        return TargetStatus.NOT_FOUND, msg
    if isinstance(e, PermissionError):
        return TargetStatus.PRIVATE, msg
    if isinstance(e, TimeoutError):
        return TargetStatus.ERROR, f"timeout: {msg}"
    if isinstance(e, RuntimeError):
        if "rate" in low or "429" in low:
            return TargetStatus.RATE_LIMITED, msg
        # Snapchat tool'u bulunamayan hesapta exit=2 + "not found" doner
        if "not found" in low or ("exit=2" in low and "usage:" not in low and "error: argument" not in low):
            return TargetStatus.NOT_FOUND, _clean_tool_msg(msg)
        return TargetStatus.ERROR, msg
    return TargetStatus.ERROR, f"{type(e).__name__}: {msg}"


async def _scan_one(adapter, target: dict[str, Any]) -> dict[str, Any]:
    raw_in = target["raw"]
    target_type = target["type"]
    value = target["value"]
    start = time.perf_counter()

    extra: dict[str, Any] = {}
    if target.get("compare_with"):
        extra["compare_with"] = target["compare_with"]
    if target.get("video_count"):
        try:
            extra["video_count"] = int(target["video_count"])
        except (TypeError, ValueError):
            pass

    def _done(status, data=None, error=None, graph=None):
        res = TargetResult(
            target=raw_in, type=target_type, value=value, status=status,
            data=data, error=error,
            duration_ms=int((time.perf_counter() - start) * 1000),
        ).model_dump(mode="json")
        res["graph"] = graph
        if res.get("data") is not None:
            res["data"] = js_safe(res["data"])
        if data is not None:
            # Delil butunlugu: saklanan verinin SHA-256'si + toplama zamani + aracin kendi hash'i
            res["evidence"] = {
                "sha256": sha256_of(res["data"]),
                "algorithm": "SHA-256 / kanonik JSON (sort_keys, ayırıcı ',' ':', UTF-8)",
                "collected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "platform": adapter.platform, "input": raw_in, "input_type": target_type, "value": value,
                **tool_fingerprint(adapter),
            }
        return res

    miss = missing_keys(adapter.platform)
    if miss:
        return _done(TargetStatus.NEEDS_KEY, error=f"API key needed: add {' and '.join(miss)} in Settings → API keys.")

    # Arac komut satirina "-" ile baslayan deger gitmesin (argparse secenegi gibi yorumlanir)
    if str(value).lstrip().startswith("-") or any(str(c).lstrip().startswith("-") for c in extra.get("compare_with") or []):
        return _done(TargetStatus.ERROR, error=f"Invalid input: {value}")

    async def _attempt():
        return await adapter.scan(target_type, value, **extra) if extra \
            else await adapter.scan(target_type, value)

    route = "direct"
    try:
        data = await _attempt()
    except Exception as e:  # noqa: BLE001
        status, msg = _classify_error(e)
        logger.warning(f"[{adapter.platform}] {value}: {status.value} - {msg[:200]}")
        tor = _tor_retry_url(status, msg)
        if not tor:
            return _done(status, error=msg)
        logger.info(f"[{adapter.platform}] {value}: blocked directly, retrying through Tor")
        token = FORCE_PROXY.set(tor)
        try:
            data = await _attempt()
            route = "tor"
        except Exception as e2:  # noqa: BLE001
            status2, msg2 = _classify_error(e2)
            return _done(status2, error=f"{msg2} (also tried through Tor)")
        finally:
            FORCE_PROXY.reset(token)

    # Modul semasi disinda kalan (Pydantic'in sessizce dusurdugu) ham alanlari geri ekle
    try:
        raw = await cache.get_tool_result(adapter.platform, target_type, value)
        if isinstance(raw, dict) and isinstance(data, dict):
            data = fill_missing(data, raw)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"raw merge atlandi: {e}")

    try:
        graph = build_graph(adapter, data)
    except Exception as e:  # noqa: BLE001
        logger.exception(f"[{adapter.platform}] graph olusturulamadi: {e}")
        graph = {"nodes": [], "edges": []}
    # Anahtarsiz ORNEK veri gercek varlik degildir: vaka grafigine / kimlik eslesmesine karismasin
    if isinstance(data, dict) and data.get("mock"):
        graph = {"nodes": [], "edges": []}

    res = _done(TargetStatus.OK, data=data, graph=graph)
    if route != "direct" and res.get("evidence"):
        res["evidence"]["route"] = route
    res["route"] = route
    return res


async def _scan_all(job_id: str, platform: str, targets: list[dict[str, Any]]) -> None:
    adapter = _get_adapter(platform)
    job_store.update(job_id, state="STARTED")
    for t in targets:
        res = await _scan_one(adapter, t)
        job_store.append_result(job_id, res)
    job_store.update(job_id, state="SUCCESS")


def run_scan_job(job_id: str, platform: str, targets: list[dict[str, Any]]) -> None:
    """Thread pool girisi - kendi event loop'unu acar."""
    try:
        asyncio.run(_scan_all(job_id, platform, targets))
    except Exception as e:  # noqa: BLE001
        logger.exception(f"Job {job_id} basarisiz: {e}")
        job_store.update(job_id, state="FAILURE", error=f"{type(e).__name__}: {e}")
