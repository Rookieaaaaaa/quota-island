# -*- coding: utf-8 -*-
"""阶跃星辰 StepFun

接口：
  GET https://api.stepfun.com/step_plan/v1/usage   Step Plan 套餐额度快照
  GET https://api.stepfun.com/v1/accounts          账户可用余额
文档：https://platform.stepfun.com/docs/zh/step-plan/usage
"""
from datetime import datetime

ID = "stepfun"
NAME = "阶跃星辰 StepFun"
DESC = "Step Plan 套餐额度 + 账户余额"
BADGE = "阶"
COLOR = "#4c7dff"
COLOR2 = "#8b5cf6"
PALETTE = ("#4c7dff",)

FIELDS = [
    {"key": "api_key", "label": "API Key", "secret": True, "required": True,
     "env": "STEPFUN_API_KEY", "placeholder": "留空则读取环境变量 STEPFUN_API_KEY"},
]


def _ms(v):
    try:
        return int(v) if v else None
    except (TypeError, ValueError):
        return None


def fetch(inst, ctx):
    key = ctx.secret("api_key")
    if not key:
        raise RuntimeError("没有 API Key：请在编辑里填写，或确认环境变量 STEPFUN_API_KEY 已设置")

    d = ctx.get("https://api.stepfun.com/step_plan/v1/usage", key)
    quota = d.get("quota") or {}
    buckets = quota.get("credit_buckets") or []
    total = sum(int(b.get("total") or 0) for b in buckets)
    remaining = sum(int(b.get("remaining") or 0) for b in buckets)
    b0 = buckets[0] if buckets else {}
    plan = d.get("plan") or {}
    sub = plan.get("subscription") or {}

    allowed = quota.get("allowed")
    reason = quota.get("reason")
    pct = (remaining / total * 100.0) if total else None
    if allowed is False:
        status = "exhausted"
    elif pct is not None and pct <= 20:
        status = "low"
    else:
        status = "ok"

    metrics = [{
        "key": "plan", "label": "套餐额度", "kind": "quota",
        "remaining": remaining, "total": total, "unit": "Credit",
        "remaining_percent": pct,
        "reset_at": _ms(b0.get("resets_at_ms")),
        "status": status,
    }]

    footer = []
    try:
        acct = ctx.get("https://api.stepfun.com/v1/accounts", key)
    except Exception:  # noqa: BLE001
        acct = {}
    bal = acct.get("balance")
    bal_txt = f"账户余额 {bal:+.2f} 元" if isinstance(bal, (int, float)) else ""
    if allowed is False:
        why = "套餐额度已用尽" if reason == "quota_exceeded" else f"当前不可调用（{reason}）"
        footer.append({"level": "warn", "text": why + (f" · {bal_txt}" if bal_txt else "")})
    elif bal_txt:
        footer.append({"level": "info", "text": bal_txt})

    expires = _ms(b0.get("expires_at_ms") or sub.get("expires_at_ms"))
    if expires and metrics[0]["reset_at"] is None:
        metrics[0]["detail"] = "到期 " + datetime.fromtimestamp(expires / 1000).strftime("%Y-%m-%d")

    return {"plan": plan.get("name") or "Step Plan", "metrics": metrics, "footer": footer}
