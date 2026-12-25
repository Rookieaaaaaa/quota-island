# -*- coding: utf-8 -*-
"""阶跃星辰 StepFun

接口：
  GET https://api.stepfun.com/step_plan/v1/usage   Step Plan 套餐额度快照
  GET https://api.stepfun.com/v1/accounts          账户可用余额
文档：https://platform.stepfun.com/docs/zh/step-plan/usage

DeepSeek V4.1 Flash 在 Step Plan 里有专属月度上限（套餐月度总额度的 10%，
用户中心显示「DeepSeek 额度剩余」）。官方 usage 接口只返回总套餐额度、不含
按模型的用量，所以这里用可选字段 deepseek_pct（照抄用户中心显示的剩余 %）
画第二个环；留空时只在页脚提示上限，不虚报进度。
"""
from datetime import datetime

ID = "stepfun"
NAME = "阶跃星辰 StepFun"
DESC = "Step Plan 套餐额度 + DeepSeek 专属额度"
BADGE = "阶"
COLOR = "#4c7dff"
COLOR2 = "#8b5cf6"
PALETTE = ("#4c7dff", "#06b6d4")

DEEPSEEK_LABEL = "DeepSeek V4.1 Flash"
DEEPSEEK_SHARE = 0.10

FIELDS = [
    {"key": "api_key", "label": "API Key", "secret": True, "required": True,
     "env": "STEPFUN_API_KEY", "placeholder": "留空则读取环境变量 STEPFUN_API_KEY"},
    {"key": "deepseek_pct", "label": "DeepSeek 剩余%（可选）", "secret": False, "required": False,
     "placeholder": "填用户中心「DeepSeek 额度剩余」的 %，如 96；留空则不显示这个环"},
]


def _ms(v):
    try:
        return int(v) if v else None
    except (TypeError, ValueError):
        return None


def _pct(v):
    try:
        s = str(v or "").strip().rstrip("%").strip()
        if not s:
            return None
        f = float(s)
    except (TypeError, ValueError):
        return None
    return max(0.0, min(100.0, f))


def _credit(v):
    """把 Credit 数写成 800M / 1.5M 这种好读的形式。"""
    if v >= 1000000:
        x = v / 1000000.0
        return f"{x:.0f}M" if abs(x - round(x)) < 0.05 else f"{x:.1f}M"
    if v >= 1000:
        return f"{v / 1000.0:.1f}k"
    return str(int(v))


def fetch(inst, ctx):
    key = ctx.secret("api_key")
    if not key:
        raise RuntimeError("没有 API Key：请在编辑里填写，或确认环境变量 STEPFUN_API_KEY 已设置")

    # 境内接口走直连：部分机器开了系统代理后，frozen exe 走代理会每次卡 15s+
    d = ctx.get("https://api.stepfun.com/step_plan/v1/usage", key, use_proxy=False)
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

    reset_at = _ms(b0.get("resets_at_ms"))
    metrics = [{
        "key": "plan", "label": "套餐额度", "kind": "quota",
        "remaining": remaining, "total": total, "unit": "Credit",
        "remaining_percent": pct,
        "reset_at": reset_at,
        "status": status,
    }]

    footer = []
    # DeepSeek V4.1 Flash 专属额度：上限 = 月度套餐总额度 × 10%
    ds_cap = int(round(total * DEEPSEEK_SHARE)) if total else 0
    raw_ds = ctx.opt("deepseek_pct")
    ds_pct = _pct(raw_ds)
    if ds_cap > 0:
        if ds_pct is not None:
            if ds_pct <= 0.05:
                ds_status = "exhausted"
            elif ds_pct <= 20:
                ds_status = "low"
            else:
                ds_status = "ok"
            metrics.append({
                "key": "deepseek", "label": DEEPSEEK_LABEL, "kind": "quota",
                "remaining": int(round(ds_cap * ds_pct / 100.0)), "total": ds_cap,
                "unit": "Credit", "remaining_percent": ds_pct,
                "reset_at": reset_at, "status": ds_status,
                "detail": "专属额度 10% · 官网校准",
            })
        elif raw_ds:
            footer.append({"level": "warn",
                           "text": f"DeepSeek 剩余% 要填 0–100 的数字，现在是「{raw_ds}」"})
        else:
            footer.append({"level": "info",
                           "text": f"{DEEPSEEK_LABEL} 专属额度上限 {_credit(ds_cap)} Credit（月度 10%）· "
                                   f"在编辑里填用户中心「DeepSeek 额度剩余」% 可显示进度"})

    try:
        acct = ctx.get("https://api.stepfun.com/v1/accounts", key, use_proxy=False)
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
