"""`socminttoys` command: starts the web UI, or checks the installation.

    ./socminttoys                       -> http://127.0.0.1:8000  (source checkout)
    ./socminttoys --port 9000 --no-browser
    ./socminttoys doctor                -> checks Python packages, Tor and the sources
"""
from __future__ import annotations

import argparse
import importlib
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

from socminttoys import __version__

PKG = Path(__file__).resolve().parent


def _find(sub: str, marker: str) -> Path | None:
    # wheel: socminttoys/<sub>;  source checkout: <repo>/<sub> (package lives in <repo>/src/socminttoys)
    for base in (PKG, PKG.parent, PKG.parent.parent):
        cand = base / sub
        if (cand / marker).exists():
            return cand
    return None


def _paths(data_dir: str | None) -> Path:
    backend = _find("backend", "app/main.py")
    frontend = _find("frontend", "index.html")
    if backend is None:
        sys.exit("SOCMINT Toys: backend files not found; the installation looks broken (clone the repository again).")
    if frontend is not None:
        os.environ.setdefault("SOCMINT_FRONTEND_DIR", str(frontend))
    if data_dir:
        os.environ["SOCMINT_DATA_DIR"] = str(Path(data_dir).expanduser().resolve())
    elif not (backend.parent / "server.py").exists():
        os.environ.setdefault("SOCMINT_DATA_DIR", str(Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "socminttoys"))
    sys.path.insert(0, str(backend))
    return backend


# ─── doctor ──────────────────────────────────────────────────────
OK, BAD, WARN = "\033[32m✔\033[0m", "\033[31m✘\033[0m", "\033[33m!\033[0m"
PACKAGES = ["fastapi", "uvicorn", "pydantic", "requests", "curl_cffi", "bs4", "lxml", "PIL", "imagehash", "matplotlib", "openpyxl", "socks", "hikerapi"]
SOURCES = [("GitHub", "https://api.github.com/"), ("Bluesky", "https://public.api.bsky.app/xrpc/_health"),
           ("Keybase", "https://keybase.io/_/api/1.0/user/lookup.json?usernames=chris"), ("Wayback Machine", "https://web.archive.org/"),
           ("Telegram", "https://t.me/s/telegram"), ("Mastodon", "https://mastodon.social/api/v1/instance"),
           ("Lichess", "https://lichess.org/api/user/lichess"), ("DEV", "https://dev.to/api/users/by_username?url=ben"),
           ("Discord", "https://discord.com/api/v10/invites/python"), ("Reddit", "https://www.reddit.com/user/spez/about.json"),
           ("TikTok", "https://www.tiktok.com/@tiktok")]


def doctor(backend: Path) -> int:
    print(f"\n  SOCMINT Toys {__version__} doctor\n")
    bad = 0
    print(f"  {OK if sys.version_info >= (3, 10) else BAD} Python {sys.version.split()[0]}")
    for p in PACKAGES:
        try:
            importlib.import_module(p)
            print(f"  {OK} {p}")
        except Exception as e:  # noqa: BLE001
            bad += 1
            print(f"  {BAD} {p}: {e}")
    tools = sorted((backend / "app" / "tools").glob("*_osint.py"))
    print(f"  {OK if len(tools) >= 29 else BAD} {len(tools)} source tools in backend/app/tools")
    try:
        with socket.create_connection(("127.0.0.1", 9050), timeout=0.6):
            print(f"  {OK} Tor is running on 127.0.0.1:9050 (blocked sources are retried through it)")
    except OSError:
        print(f"  {WARN} Tor is not running: optional, but some sites block whole countries (sudo apt install tor)")
    print("\n  Reachability from this network (no account is scanned):")
    try:
        import requests
    except ImportError:
        return 1
    for name, url in SOURCES:
        t0 = time.time()
        try:
            r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/131.0 Safari/537.36"})
            code = r.status_code
            mark = OK if code < 400 else WARN
            note = "" if code < 400 else " (blocked here: Tor or an API key helps)"
            print(f"  {mark} {name:<16} HTTP {code}  {int((time.time() - t0) * 1000)} ms{note}")
        except Exception as e:  # noqa: BLE001
            print(f"  {WARN} {name:<16} no connection ({type(e).__name__}): Tor retry will be used if Tor runs")
    print(f"\n  {'Ready. Start with: ./socminttoys' if not bad else 'Some packages are missing: run ./socminttoys again to reinstall.'}\n")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="socminttoys", description="SOCMINT Toys: social media intelligence in one search")
    ap.add_argument("command", nargs="?", default="serve", choices=["serve", "doctor"], help="serve (default) or doctor")
    ap.add_argument("--host", default=os.environ.get("SOCMINT_HOST", "127.0.0.1"),
                    help="bind address (default 127.0.0.1; 0.0.0.0 exposes the UI, which has no login, to your network)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("SOCMINT_PORT", "8000")), help="port (default 8000)")
    ap.add_argument("--data-dir", help="where cases and settings are stored")
    ap.add_argument("--no-browser", action="store_true", help="do not open the browser")
    ap.add_argument("--reload", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--version", action="version", version=f"SOCMINT Toys {__version__}")
    args = ap.parse_args(argv)

    backend = _paths(args.data_dir)
    if args.command == "doctor":
        sys.exit(doctor(backend))

    try:
        import uvicorn
    except ImportError:  # pragma: no cover
        sys.exit("SOCMINT Toys: uvicorn is missing; run ./socminttoys again to reinstall the requirements.")

    shown = "localhost" if args.host in ("0.0.0.0", "::", "127.0.0.1") else args.host
    url = f"http://{shown}:{args.port}/"
    print(f"\n  SOCMINT Toys {__version__}  ·  #OSINTforGood\n  UI   {url}\n  API  {url}docs\n"
          f"  Data {os.environ.get('SOCMINT_DATA_DIR') or backend.parent / 'data'}\n  Stop Ctrl+C\n", flush=True)
    gui = not sys.platform.startswith("linux") or os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    if not args.no_browser and gui and sys.stdout.isatty():
        threading.Timer(1.4, lambda: webbrowser.open(url)).start()
    uvicorn.run("app.main:app", host=args.host, port=args.port, log_level="info", reload=args.reload,
                app_dir=str(backend))


if __name__ == "__main__":
    main()
