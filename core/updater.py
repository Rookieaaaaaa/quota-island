"""GitHub Release based online updater for QuotaIsland."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

LATEST_API = "https://api.github.com/repos/Rookieaaaaaa/quota-island/releases/latest"
USER_AGENT = "QuotaIsland-Online-Updater"
CREATE_NO_WINDOW = 0x08000000


class UpdateError(RuntimeError):
    pass


def version_tuple(value: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", str(value or ""))
    return tuple(int(x) for x in nums[:3]) or (0,)


def is_newer(latest: str, current: str) -> bool:
    return version_tuple(latest) > version_tuple(current)


def _curl_path() -> str:
    return shutil.which("curl") or shutil.which("curl.exe") or r"C:\Windows\System32\curl.exe"


def _proxy_for_curl() -> str:
    for key in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy", "HTTP_PROXY", "http_proxy"):
        value = os.environ.get(key)
        if value:
            return value
    try:
        proxies = urllib.request.getproxies()
        for key in ("https", "all", "http"):
            if proxies.get(key):
                return proxies[key]
    except Exception:
        pass
    for port in (10808, 7890, 1080):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.15):
                return f"socks5h://127.0.0.1:{port}"
        except OSError:
            continue
    return ""


def _run_curl(args: list[str], timeout: int = 60) -> str:
    cmd = [
        _curl_path(),
        "--fail",
        "--silent",
        "--show-error",
        "--location",
        "--proto",
        "=https",
        "--tlsv1.2",
        "--connect-timeout",
        "12",
        "--retry",
        "2",
    ]
    proxy = _proxy_for_curl()
    if proxy:
        cmd.extend(["--proxy", proxy])
    cmd.extend(args)
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise UpdateError(f"更新请求失败：{exc}") from exc
    if result.returncode != 0:
        message = (result.stderr or result.stdout or "curl 失败").strip()
        raise UpdateError(message[:500])
    return result.stdout


def _installed_mode() -> bool:
    if not getattr(sys, "frozen", False):
        return False
    return (Path(sys.executable).parent / "unins000.exe").exists()


def check_update(current_version: str, timeout: int = 20) -> dict:
    raw = _run_curl(
        ["--max-time", str(timeout), "-H", f"User-Agent: {USER_AGENT}", LATEST_API],
        timeout=timeout + 15,
    )
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise UpdateError("GitHub 返回了无法解析的数据") from exc
    tag = str(data.get("tag_name") or "").strip()
    latest = tag[1:] if tag.lower().startswith("v") else tag
    if not latest:
        raise UpdateError("GitHub Release 缺少版本号")
    assets = {a.get("name"): a for a in (data.get("assets") or []) if a.get("name")}
    installed = _installed_mode()
    asset_name = f"QuotaIsland-Setup-{latest}.exe" if installed else "QuotaIsland.exe"
    asset = assets.get(asset_name)
    if not asset:
        raise UpdateError(f"最新版本缺少更新包：{asset_name}")
    return {
        "ok": True,
        "current": current_version,
        "latest": latest,
        "update_available": is_newer(latest, current_version),
        "tag": tag,
        "name": data.get("name") or tag,
        "notes": str(data.get("body") or "")[:1200],
        "url": data.get("html_url") or "",
        "published_at": data.get("published_at") or "",
        "mode": "installed" if installed else "portable",
        "asset": {
            "name": asset.get("name"),
            "url": asset.get("browser_download_url") or "",
            "digest": asset.get("digest") or "",
            "size": int(asset.get("size") or 0),
        },
    }


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_update(info: dict, on_stage=None) -> str:
    asset = info.get("asset") or {}
    name = str(asset.get("name") or "")
    if not name or Path(name).name != name:
        raise UpdateError("更新包文件名无效")
    expected = str(asset.get("digest") or "").split(":", 1)[-1].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise UpdateError("更新包缺少 SHA-256 校验值")
    url = str(asset.get("url") or "")
    if not url.startswith("https://"):
        raise UpdateError("更新包下载地址无效")
    version = str(info.get("latest") or "update")
    target_dir = Path(tempfile.gettempdir()) / "QuotaIslandUpdate" / version
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / name
    if target.exists() and sha256_file(target) == expected:
        if on_stage:
            on_stage("verifying", 100)
        return str(target)
    if on_stage:
        on_stage("downloading", 0)
    _run_curl(["--max-time", "600", "--output", str(target), url], timeout=620)
    if on_stage:
        on_stage("verifying", 100)
    actual = sha256_file(target)
    if actual != expected:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        raise UpdateError("更新包 SHA-256 校验失败")
    return str(target)


def _ps_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def schedule_apply(package_path: str, info: dict) -> str:
    if sys.platform != "win32":
        raise UpdateError("自动更新仅支持 Windows")
    package = Path(package_path)
    if not package.exists():
        raise UpdateError("更新包不存在")
    exe = Path(sys.executable)
    script_dir = package.parent
    script = script_dir / "apply-update.ps1"
    installed = info.get("mode") == "installed" or _installed_mode()
    if installed:
        body = f"""$ErrorActionPreference = 'Stop'
$log = {_ps_quote(str(script_dir / 'apply-update.log'))}
try {{
    Start-Sleep -Seconds 2
    Get-Process -Name 'QuotaIsland' -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Process -FilePath {_ps_quote(str(package))} -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-' -Wait
    Start-Process -FilePath {_ps_quote(str(exe))} -WorkingDirectory {_ps_quote(str(exe.parent))}
}} catch {{
    $_ | Out-File -LiteralPath $log -Append -Encoding utf8
    Start-Process -FilePath {_ps_quote(str(exe))} -WorkingDirectory {_ps_quote(str(exe.parent))}
}}
"""
    else:
        body = f"""$ErrorActionPreference = 'Stop'
$log = {_ps_quote(str(script_dir / 'apply-update.log'))}
try {{
    Start-Sleep -Seconds 2
    Get-Process -Name 'QuotaIsland' -ErrorAction SilentlyContinue | Stop-Process -Force
    Copy-Item -LiteralPath {_ps_quote(str(exe))} -Destination {_ps_quote(str(exe) + '.bak')} -Force -ErrorAction SilentlyContinue
    Copy-Item -LiteralPath {_ps_quote(str(package))} -Destination {_ps_quote(str(exe))} -Force
    Start-Process -FilePath {_ps_quote(str(exe))} -WorkingDirectory {_ps_quote(str(exe.parent))}
}} catch {{
    $_ | Out-File -LiteralPath $log -Append -Encoding utf8
    Start-Process -FilePath {_ps_quote(str(exe))} -WorkingDirectory {_ps_quote(str(exe.parent))}
}}
"""
    script.write_text(body, encoding="utf-8-sig")
    try:
        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-WindowStyle",
                "Hidden",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
            ],
            close_fds=True,
            creationflags=CREATE_NO_WINDOW,
        )
    except OSError as exc:
        raise UpdateError(f"无法启动更新程序：{exc}") from exc
    return str(script)


def cleanup_old_downloads(keep_version: str = "") -> None:
    root = Path(tempfile.gettempdir()) / "QuotaIslandUpdate"
    if not root.exists():
        return
    for child in root.iterdir():
        if child.is_dir() and child.name != keep_version:
            shutil.rmtree(child, ignore_errors=True)
