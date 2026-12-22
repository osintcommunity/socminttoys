"""
Tool runner - OSINT scriptlerini subprocess + asyncio ile calistirir.

Ozellikler:
  - Async subprocess (non-blocking)
  - Timeout + graceful kill (SIGTERM sonra SIGKILL)
  - stdout JSON parse
  - Hata tipi ayristirma (not_found, rate_limit, private, error)
  - Process izolasyonu (her tool crash'i backend'i etkilemez)

Kullanim:
    result = await run_tool(
        script="github_osint.py",
        args=["torvalds", "--json"],
        timeout=45,
        env={"GITHUB_TOKEN": "ghp_xxx"}
    )
"""
from __future__ import annotations

import asyncio
import contextvars
import json
import logging
import os
import sys
import signal
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Script'lerin bulundugu dizin - Dockerfile'da /app/app/tools/'a kopyalaniyor
TOOLS_DIR = Path(__file__).parent.parent / "tools"


# Set by the scan task to route one retry through Tor (see scan_tasks.TOR_RETRY).
FORCE_PROXY: contextvars.ContextVar[str | None] = contextvars.ContextVar("FORCE_PROXY", default=None)


def apply_forced_proxy(full_env: dict[str, str]) -> None:
    """Route this subprocess through FORCE_PROXY (automatic Tor retry), if set."""
    forced = FORCE_PROXY.get()
    if forced:
        for var in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
            full_env[var] = forced
        full_env["NO_PROXY"] = full_env["no_proxy"] = "localhost,127.0.0.1"


def _work_dir() -> str:
    """Araclarin calisma dizini. Kurulu pakette TOOLS_DIR salt-okunur olabilir; araclarin
    yazdigi yan dosyalar (ornek: github <kullanici>.json) icin yazilabilir bir dizin kullanilir."""
    d = Path(os.environ.get("SOCMINT_DATA_DIR") or (Path.home() / ".local" / "share" / "socminttoys")) / "work"
    try:
        d.mkdir(parents=True, exist_ok=True)
        return str(d)
    except OSError:
        import tempfile
        return tempfile.gettempdir()


class ToolError(Exception):
    """Tool runner base exception."""
    pass


class ToolNotFound(ToolError):
    """Tool dosyasi yok."""
    pass


class ToolTimeout(ToolError):
    """Tool timeout suresi did not finish in time."""
    pass


class ToolCrashed(ToolError):
    """Tool non-zero exit code ile bitti."""
    def __init__(self, code: int, stderr: str, stdout: str = ""):
        self.code = code
        self.stderr = stderr
        self.stdout = stdout
        super().__init__(f"Exit {code}: {stderr.strip()[-200:]}")


class ToolBadJson(ToolError):
    """Tool stdout JSON parse edilemedi."""
    def __init__(self, stdout: str, parse_error: str):
        self.stdout = stdout
        self.parse_error = parse_error
        super().__init__(f"JSON parse error: {parse_error}")


async def run_tool(
    script: str,
    args: list[str],
    timeout: int = 60,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> dict[str, Any]:
    """
    OSINT script'ini async subprocess olarak calistir, JSON parse et, don.

    Args:
        script: tools/ altindaki dosya ismi, orn. "github_osint.py"
        args: script'e gidecek argumanlar, orn. ["torvalds", "--json"]
        timeout: saniye - bu sureyi asarsa SIGTERM -> SIGKILL
        env: ek env var'lar (GITHUB_TOKEN gibi) - mevcut env'e merge edilir
        cwd: calisma dizini (default: TOOLS_DIR)

    Returns:
        Tool'un stdout'unda bastigi JSON dict.

    Raises:
        ToolNotFound: script yok
        ToolTimeout: timeout dolmadi bitmedi
        ToolCrashed: non-zero exit
        ToolBadJson: stdout JSON degil
    """
    script_path = TOOLS_DIR / script
    if not script_path.exists():
        raise ToolNotFound(f"Tool not found: {script_path}")

    # Env - mevcut env + tool'a ozel env
    full_env = os.environ.copy()
    if env:
        full_env.update(env)
    try:
        from app.core import settings_store
        full_env.update(settings_store.rotate_proxy_env())
    except Exception:
        pass
    apply_forced_proxy(full_env)

    logger.info(f"[tool] {script} {args}  (timeout={timeout}s)")

    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-u",  # unbuffered - stdout hemen aksin
        str(script_path),
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=full_env,
        cwd=str(cwd) if cwd else _work_dir(),
        # Yeni oturum/process grubu - kill yapinca child'lar da olsun (thread-safe; preexec_fn degil)
        start_new_session=True,
    )

    try:
        stdout_bytes, stderr_bytes = await asyncio.wait_for(
            proc.communicate(), timeout=timeout
        )
    except asyncio.TimeoutError:
        logger.warning(f"[tool] {script} timeout ({timeout}s) - SIGTERM gonderiliyor")
        _kill_process_group(proc)
        try:
            await asyncio.wait_for(proc.wait(), timeout=5)
        except asyncio.TimeoutError:
            logger.warning(f"[tool] {script} SIGTERM'e yanit vermedi - SIGKILL")
            _kill_process_group(proc, sig=signal.SIGKILL)
            await proc.wait()
        raise ToolTimeout(f"{script} {timeout}s did not finish in time")

    stdout = stdout_bytes.decode("utf-8", errors="replace")
    stderr = stderr_bytes.decode("utf-8", errors="replace")

    if proc.returncode != 0:
        logger.error(f"[tool] {script} exit {proc.returncode}: {stderr.strip()[-300:]}")
        raise ToolCrashed(proc.returncode, stderr, stdout)

    # stdout'u JSON parse et - bazi tool'lar loglarla mix edebilir
    # o yuzden once son "{" ile baslayan satiri dene, olmazsa tamamini dene
    stdout_stripped = stdout.strip()
    if not stdout_stripped:
        raise ToolBadJson("", "stdout bos")

    try:
        return json.loads(stdout_stripped)
    except json.JSONDecodeError as e:
        # Belki tool stdout'una log + sonunda JSON yazmis. Son JSON blogunu bul.
        last_json = _extract_last_json(stdout_stripped)
        if last_json is not None:
            return last_json
        logger.error(f"[tool] {script} JSON parse hatasi: {e}\nstdout: {stdout[:500]}")
        raise ToolBadJson(stdout, str(e))


def _kill_process_group(proc: asyncio.subprocess.Process, sig: int = signal.SIGTERM) -> None:
    """Process grubunu oldur - child process'ler de dahil."""
    if proc.returncode is not None:
        return  # zaten bitti
    try:
        if hasattr(os, "killpg"):
            os.killpg(os.getpgid(proc.pid), sig)
        else:
            proc.send_signal(sig)
    except (ProcessLookupError, PermissionError):
        pass


def _extract_last_json(text: str) -> dict | None:
    """
    Stdout'ta log + JSON karismis olabilir. Son '{' ile baslayan ve
    dengeli '}'  ile biten blogu bul ve parse et.
    """
    idx = text.rfind("\n{")
    if idx < 0:
        idx = text.rfind("{") if text.startswith("{") else -1
    if idx < 0:
        return None
    candidate = text[idx:].strip()
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        return None
