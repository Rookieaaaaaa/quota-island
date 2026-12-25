# -*- coding: utf-8 -*-
"""极简 HTTP 封装：统一 UA、超时和错误信息。"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

# 部分厂商(Cloudflare)会拒绝 python-urllib 默认 UA，这里固定一个浏览器 UA
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36")


class HttpError(RuntimeError):
    pass


def _pick_msg(raw: str) -> str:
    try:
        j = json.loads(raw)
    except Exception:
        return raw
    if isinstance(j, dict):
        err = j.get("error")
        if isinstance(err, dict) and err.get("message"):
            return str(err["message"])
        if isinstance(err, str) and err:
            return err
        for k in ("message", "detail", "error_msg"):
            if j.get(k):
                return str(j[k])
    return raw


def get_json(url: str, key: str | None = None, headers: dict | None = None,
             timeout: float = 12.0, use_proxy: bool = True):
    h = {"Accept": "application/json", "User-Agent": UA}
    if key:
        h["Authorization"] = "Bearer " + key
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    # 国内接口(如 api.stepfun.com)在部分机器上走系统代理会莫名卡 15s+，
    # 允许插件显式要求直连；默认仍跟随系统代理。
    opener = urllib.request.build_opener() if use_proxy else urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raw = ""
        try:
            raw = e.read()[:500].decode("utf-8", "replace")
        except Exception:
            pass
        msg = _pick_msg(raw).strip().replace("\n", " ")
        raise HttpError(f"HTTP {e.code} · {msg[:100]}") from None
    except Exception as e:
        raise HttpError(str(e)[:140]) from None
