# -*- coding: utf-8 -*-
"""opencode-go（OpenCode Go 订阅）

接口：GET https://opencode.ai/inference/go/v1/usage
文档：https://opencode.ai/docs/console/go#usage
返回三个窗口的已用百分比：rolling(5 小时) / weekly / monthly
"""
from datetime import datetime

ID = "opencode-go"
NAME = "opencode-go"
DESC = "OpenCode Go 订阅 · 5小时 / 每周 / 每月 三档限额"
BADGE = "OC"
COLOR = "#2dd4bf"
COLOR2 = "#38bdf8"
PALETTE = ("#2dd4bf", "#38bdf8", "#818cf8")   # 5 小时 / 每周 / 每月 三环配色

FIELDS = [
    {"key": "api_key", "label": "Go API Key", "secret": True, "required": True,
     "env": "OPENCODE_GO_API_KEY", "placeholder": "留空则读取环境变量 OPENCODE_GO_API_KEY"},
]

URL = "https://opencode.ai/inference/go/v1/usage"
WINDOWS = (("rolling", "5 小时"), ("weekly", "每周"), ("monthly", "每月"))


def _ms(iso):
    if not iso:
        return None
    try:
        return int(datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def fetch(inst, ctx):
    key = ctx.secret("api_key")
    if not key:
        raise RuntimeError("没有 API Key：请在编辑里填写，或确认环境变量 OPENCODE_GO_API_KEY 已设置")

    d = ctx.get(URL, key)
    usage = d.get("usage") or {}
    metrics = []
    for k, label in WINDOWS:
        w = usage.get(k) or {}
        used = float(w.get("percent") or 0)
        rem = max(0.0, 100.0 - used)
        limited = w.get("status") == "rate-limited" or used >= 100
        if limited or rem <= 0:
            status = "exhausted"
        elif rem <= 20:
            status = "low"
        else:
            status = "ok"
        metrics.append({
            "key": k, "label": label, "kind": "quota",
            "remaining_percent": rem,
            "reset_at": _ms(w.get("resetsAt")),
            "status": status,
        })
    return {"plan": "Go 套餐", "metrics": metrics, "footer": []}
