# -*- coding: utf-8 -*-
"""插件发现：providers/ 目录下每个 .py 就是一个厂商适配器。

热插拔：
  - 新增 providers/xxx.py  → 下次扫描自动出现
  - 修改文件               → mtime 变化后自动重新加载
  - 删除文件               → 对应实例显示“找不到插件”
"""
from __future__ import annotations

import importlib.util
import os

from . import store

_cache: dict[str, tuple[int, object]] = {}


def scan() -> tuple[dict, list]:
    """返回 ({id: module}, [错误...])"""
    mods: dict[str, object] = {}
    errors: list = []
    pd = store.providers_dir()
    try:
        names = sorted(os.listdir(pd))
    except OSError:
        names = []

    for fn in names:
        if not fn.endswith(".py") or fn.startswith("_"):
            continue
        path = os.path.join(pd, fn)
        try:
            mtime = os.stat(path).st_mtime_ns
            hit = _cache.get(path)
            if hit and hit[0] == mtime:
                mod = hit[1]
            else:
                spec = importlib.util.spec_from_file_location("uw_provider_" + fn[:-3], path)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                _cache[path] = (mtime, mod)
            if not (hasattr(mod, "ID") and hasattr(mod, "NAME") and callable(getattr(mod, "fetch", None))):
                errors.append({"file": fn, "error": "插件缺少 ID / NAME / fetch()"})
                continue
            mods[str(mod.ID)] = mod
        except Exception as e:  # noqa: BLE001
            errors.append({"file": fn, "error": f"{type(e).__name__}: {e}"[:200]})

    for p in list(_cache):
        if not os.path.exists(p):
            _cache.pop(p, None)
    return mods, errors


def meta_of(mod) -> dict:
    fields = []
    for f in getattr(mod, "FIELDS", []) or []:
        if not isinstance(f, dict) or not f.get("key"):
            continue
        fields.append({
            "key": str(f["key"]),
            "label": str(f.get("label") or f["key"]),
            "secret": bool(f.get("secret")),
            "required": bool(f.get("required")),
            "env": str(f.get("env") or ""),
            "placeholder": str(f.get("placeholder") or ""),
            "default": str(f.get("default") or ""),
        })
    return {
        "id": str(mod.ID),
        "name": str(mod.NAME),
        "desc": str(getattr(mod, "DESC", "") or ""),
        "badge": str(getattr(mod, "BADGE", "") or str(mod.NAME)[:1]),
        "color": str(getattr(mod, "COLOR", "#6b8afd")),
        "color2": str(getattr(mod, "COLOR2", "#8b5cf6")),
        "palette": [str(c) for c in (getattr(mod, "PALETTE", ()) or ())],
        "fields": fields,
    }


def scan_meta() -> tuple[list, list]:
    mods, errors = scan()
    return [meta_of(m) for m in mods.values()], errors
