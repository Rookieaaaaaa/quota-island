# -*- coding: utf-8 -*-
"""本地 JSON 存储：配置、额度源实例、密钥、环境变量。

数据目录选择：
  - 可执行文件旁边的目录可写 → 数据就放旁边（绿色版 / 源码运行）
  - 不可写（例如装在 Program Files）→ 退到 %APPDATA%/QuotaIsland
打包后只读的 ui 资源从 PyInstaller 解包目录（sys._MEIPASS）读取。
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import uuid

APP_NAME_CN = "额度岛"
APP_NAME_EN = "QuotaIsland"
VERSION = "1.2.1"


def _pick_root() -> str:
    if not getattr(sys, "frozen", False):
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    base = os.path.dirname(os.path.abspath(sys.executable))
    try:
        probe = os.path.join(base, ".write_test")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
        return base
    except OSError:
        pass
    fallback = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), APP_NAME_EN)
    try:
        os.makedirs(fallback, exist_ok=True)
    except OSError:
        pass
    return fallback


ROOT = _pick_root()
BUNDLE = getattr(sys, "_MEIPASS", ROOT) if getattr(sys, "frozen", False) else ROOT

UI_DIR = os.path.join(BUNDLE, "ui")
PROVIDERS_DIR = os.path.join(ROOT, "providers")  # 默认插件目录
CONFIG_PATH = os.path.join(ROOT, "config.json")
INSTANCES_PATH = os.path.join(ROOT, "instances.json")
SECRETS_PATH = os.path.join(ROOT, "secrets.json")

_lock = threading.Lock()

DEFAULT_CONFIG = {
    "refresh_seconds": 300,
    "topmost": True,
    "x": None,
    "y": None,
    "width": 432,
    "theme": "light",      # light（冰蓝浅色）| dark
    "compact": False,      # 极简显示
    "hover_expand": False, # 悬停展开：移入胶囊展开、移出面板收起
    "opacity": 0.97,       # 窗口整体不透明度 0.5 ~ 1
    "providers_dir": "",   # 空 = 默认（程序目录下 providers/）
}


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(path: str, data) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


# ── config ──────────────────────────────────────────────────────────────
def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(_load(CONFIG_PATH, {}) or {})
    return cfg


def save_config(patch: dict) -> dict:
    with _lock:
        cfg = load_config()
        cfg.update(patch or {})
        _save(CONFIG_PATH, cfg)
    return cfg


# ── 插件目录 ────────────────────────────────────────────────────────────
def providers_dir() -> str:
    """当前生效的插件目录：config.providers_dir 优先，否则默认 ROOT/providers。"""
    p = str(load_config().get("providers_dir") or "").strip()
    if p:
        return os.path.abspath(os.path.expanduser(os.path.expandvars(p)))
    return PROVIDERS_DIR


def ensure_layout() -> None:
    """启动时保证插件目录存在；空目录则复制内置插件（含 _template.py）。"""
    try:
        pd = providers_dir()
        os.makedirs(pd, exist_ok=True)
        if os.listdir(pd):
            return
        src = os.path.join(BUNDLE, "providers")
        if os.path.isdir(src):
            shutil.copytree(src, pd, dirs_exist_ok=True)
    except OSError:
        pass


# ── instances ───────────────────────────────────────────────────────────
def load_instances() -> dict:
    data = _load(INSTANCES_PATH, None)
    if not isinstance(data, dict) or "instances" not in data:
        data = {"instances": []}
        _save(INSTANCES_PATH, data)
    return data


def save_instances(data: dict) -> None:
    with _lock:
        _save(INSTANCES_PATH, data)


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:6]}"


# ── secrets ─────────────────────────────────────────────────────────────
def load_secrets() -> dict:
    d = _load(SECRETS_PATH, {})
    return d if isinstance(d, dict) else {}


def save_secrets(d: dict) -> None:
    with _lock:
        _save(SECRETS_PATH, d)


# ── 环境变量回退：系统环境 + 程序目录/.env + 用户目录/.env ────────────────
def read_env() -> dict:
    out = {str(k): str(v) for k, v in os.environ.items()}
    for path in (os.path.join(ROOT, ".env"), os.path.join(os.path.expanduser("~"), ".env")):
        try:
            with open(path, encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    out.setdefault(k.strip(), v.strip().strip('"').strip("'"))
        except OSError:
            pass
    return out
