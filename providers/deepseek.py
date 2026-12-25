# -*- coding: utf-8 -*-
"""DeepSeek · API 账户余额（示例：余额型插件，默认不启用，在界面里“添加额度源”即可）"""
ID = "deepseek"
NAME = "DeepSeek"
DESC = "API 账户余额"
BADGE = "DS"
COLOR = "#4d6bfe"
COLOR2 = "#7c9cff"
PALETTE = ("#4d6bfe",)

FIELDS = [
    {"key": "api_key", "label": "API Key", "secret": True, "required": True,
     "env": "DEEPSEEK_API_KEY", "placeholder": "留空则读取环境变量 DEEPSEEK_API_KEY"},
]


def fetch(inst, ctx):
    key = ctx.secret("api_key")
    if not key:
        raise RuntimeError("没有 API Key：请填写，或确认环境变量 DEEPSEEK_API_KEY 已设置")
    d = ctx.get("https://api.deepseek.com/user/balance", key, use_proxy=False)
    infos = d.get("balance_infos") or []
    info = infos[0] if infos else {}
    cur = {"CNY": "元", "USD": "美元"}.get(info.get("currency", "CNY"), info.get("currency", ""))
    total = float(info.get("total_balance") or 0)
    available = bool(d.get("is_available"))
    footer = []
    if not available:
        footer.append({"level": "warn", "text": "余额不足，API 当前不可用"})
    detail = f"充值 {info.get('topped_up_balance', '0')} · 赠送 {info.get('granted_balance', '0')}"
    return {
        "plan": "API 余额",
        "metrics": [{
            "key": "balance", "label": "可用余额", "kind": "balance",
            "remaining": total, "unit": cur,
            "status": "exhausted" if not available else ("low" if total <= 1 else "ok"),
            "detail": detail,
        }],
        "footer": footer,
    }
