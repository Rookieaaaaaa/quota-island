# -*- coding: utf-8 -*-
"""读取编排：并发调用各插件 fetch()，输出前端统一结构。"""
from __future__ import annotations

import threading
import time

from . import loader, net, store

TIMEOUT_S = 25.0


class Ctx:
    """传给插件 fetch(inst, ctx) 的上下文。"""

    def __init__(self, values: dict):
        self._v = values

    def secret(self, key: str) -> str:
        return (self._v.get(key) or "").strip()

    def opt(self, key: str, default: str = "") -> str:
        return (self._v.get(key) or default).strip()

    def get(self, url: str, key: str | None = None, headers: dict | None = None,
            timeout: float = 12.0, use_proxy: bool = True):
        return net.get_json(url, key, headers, timeout, use_proxy)


def resolve_values(inst: dict, meta: dict, secrets: dict, env: dict) -> dict:
    """按字段定义合并：secrets.json > 实例 options > 环境变量 > 默认值。"""
    sv = secrets.get(inst["id"], {}) or {}
    ov = inst.get("options") or {}
    out = {}
    for f in meta["fields"]:
        k = f["key"]
        if f["secret"]:
            v = (sv.get(k) or "").strip()
        else:
            v = (ov.get(k) or "").strip()
        if not v and f.get("env"):
            v = (env.get(f["env"]) or "").strip()
        if not v:
            v = f.get("default") or ""
        out[k] = v
    return out


def _num(x):
    try:
        return float(x) if x is not None else None
    except (TypeError, ValueError):
        return None


def _normalize(raw: dict) -> dict:
    out = {"plan": str(raw.get("plan") or ""), "metrics": [], "footer": []}
    for m in raw.get("metrics") or []:
        if not isinstance(m, dict):
            continue
        rem, tot = _num(m.get("remaining")), _num(m.get("total"))
        pct = _num(m.get("remaining_percent"))
        if pct is None and rem is not None and tot:
            pct = rem / tot * 100.0
        if pct is not None:
            pct = max(0.0, min(100.0, pct))
        reset_at = m.get("reset_at")
        try:
            reset_at = int(reset_at) if reset_at else None
        except (TypeError, ValueError):
            reset_at = None
        out["metrics"].append({
            "key": str(m.get("key") or ""),
            "label": str(m.get("label") or ""),
            "kind": str(m.get("kind") or ("quota" if pct is not None else "balance")),
            "remaining": rem,
            "total": tot,
            "unit": str(m.get("unit") or ""),
            "remaining_percent": pct,
            "reset_at": reset_at,
            "status": str(m.get("status") or ""),
            "detail": str(m.get("detail") or ""),
        })
    for f in raw.get("footer") or []:
        if isinstance(f, dict) and f.get("text"):
            out["footer"].append({"level": str(f.get("level") or "info"),
                                  "text": str(f.get("text"))})
    return out


def refresh_all() -> dict:
    metas, perr = loader.scan()
    insts = [i for i in store.load_instances().get("instances", []) if i.get("enabled", True)]
    secrets = store.load_secrets()
    env = store.read_env()

    results: dict[str, dict] = {}
    threads: list[threading.Thread] = []

    def work(inst: dict) -> None:
        t0 = time.time()
        r = {"id": inst["id"], "type": inst.get("type", ""), "ok": False}
        mod = metas.get(inst.get("type", ""))
        if mod is None:
            r["error"] = f"找不到插件 providers/{inst.get('type')}.py"
        else:
            try:
                meta = loader.meta_of(mod)
                ctx = Ctx(resolve_values(inst, meta, secrets, env))
                raw = mod.fetch(inst, ctx) or {}
                r.update(_normalize(raw if isinstance(raw, dict) else {}))
                r["ok"] = True
            except Exception as e:  # noqa: BLE001
                r["error"] = (str(e) or type(e).__name__)[:200]
        r["updated_at"] = int(time.time() * 1000)
        r["elapsed_ms"] = int((time.time() - t0) * 1000)
        results[inst["id"]] = r

    for inst in insts:
        t = threading.Thread(target=work, args=(inst,), daemon=True)
        t.start()
        threads.append(t)

    deadline = time.time() + TIMEOUT_S
    for t in threads:
        t.join(max(0.05, deadline - time.time()))

    for inst in insts:
        if inst["id"] not in results:
            results[inst["id"]] = {
                "id": inst["id"], "type": inst.get("type", ""), "ok": False,
                "error": f"读取超时（{int(TIMEOUT_S)} 秒）",
                "updated_at": int(time.time() * 1000), "elapsed_ms": int(TIMEOUT_S * 1000),
            }

    return {
        "results": results,
        "providers": [loader.meta_of(m) for m in metas.values()],
        "plugin_errors": perr,
        "ts": int(time.time() * 1000),
    }
