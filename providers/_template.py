# -*- coding: utf-8 -*-
"""
插件模板（下划线开头不会被加载）。

新增一个厂商：复制本文件为 providers/你的厂商.py，改掉 ID / NAME / fetch 即可；
保存后界面里点“重新扫描插件”或下一次刷新就会自动出现，无需重启。
删除文件即卸载插件，已添加的实例会提示“找不到插件”。

约定：
  ID     唯一标识（英文小写，实例会引用它）
  NAME   显示名
  DESC   一句话说明
  BADGE  卡片角标 1-2 个字符
  COLOR / COLOR2  卡片主题色（渐变）
  FIELDS 需要用户填写的字段；secret=True 的字段保存到 secrets.json，
         没填时回退到 env 指定的环境变量
  fetch(inst, ctx) 返回：
    {
      "plan": "套餐名",
      "metrics": [
        {"key": "m1", "label": "每月", "kind": "quota",
         "remaining": 80.0, "total": 100.0, "unit": "次",   # 可省略，用 remaining_percent
         "remaining_percent": 80.0,                          # 0-100，剩余百分比
         "reset_at": 1798646636000,                          # 毫秒时间戳，可省略
         "status": "ok",                                     # ok / low / exhausted
         "detail": "补充说明"}                                # 可省略
      ],
      "footer": [{"level": "info", "text": "账户余额 12.00 元"}]   # info / warn / bad
    }
    ctx.secret("api_key") 取密钥；ctx.opt("xxx") 取普通字段；ctx.get(url, key) 发 GET 请求
    （ctx.get 默认跟随系统代理；国内厂商可传 use_proxy=False 直连）
"""
ID = "template"
NAME = "模板厂商"
DESC = "复制 providers/_template.py 改成自己的插件"
BADGE = "T"
COLOR = "#64748b"
COLOR2 = "#94a3b8"

FIELDS = [
    {"key": "api_key", "label": "API Key", "secret": True, "required": True,
     "env": "", "placeholder": "粘贴 API Key"},
]


def fetch(inst, ctx):
    key = ctx.secret("api_key")
    # d = ctx.get("https://example.com/api/usage", key)
    # used = d["used"]; total = d["total"]
    used, total = 0, 1
    pct = (total - used) / total * 100
    return {
        "plan": "示例套餐",
        "metrics": [{
            "key": "plan", "label": "套餐额度", "kind": "quota",
            "remaining": total - used, "total": total, "unit": "次",
            "remaining_percent": pct,
            "reset_at": None,
            "status": "ok" if pct > 20 else ("exhausted" if pct <= 0 else "low"),
        }],
        "footer": [{"level": "info", "text": "示例页脚"}],
    }
