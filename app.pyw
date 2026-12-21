#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模型额度 · 桌面悬浮窗（pywebview 版）

  pythonw app.pyw            启动
  pythonw app.pyw --debug    启动并打开 DevTools

结构：
  app.pyw         窗口 + 托盘 + JS 桥（Api）
  core/           存储 / 插件扫描 / 抓取编排 / 托盘
  providers/      厂商插件（热插拔，一个 .py 一个厂商）
  ui/             界面（HTML/CSS/JS，纯静态）
  instances.json  已添加的额度源
  secrets.json    界面里填写的密钥（本地明文，注意保管）
  config.json     窗口位置 / 主题 / 透明度 / 极简模式 / 刷新频率
"""
from __future__ import annotations

import ctypes
import json
import math
import os
import pathlib
import sys
import threading
import time
from ctypes import wintypes

import webview

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from core import engine, loader, store, updater  # noqa: E402
from core.tray import TRAY_COLOR_BAD, TRAY_COLOR_LOW, TRAY_COLOR_OK, TrayIcon  # noqa: E402

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = store.APP_NAME_EN
TITLE = store.APP_NAME_CN
CLEAR = "__CLEAR__"
GWLP_EXSTYLE = -20


# ── 单实例 ──────────────────────────────────────────────────────────────
_mutex = None


def single_instance() -> bool:
    global _mutex
    if sys.platform != "win32":
        return True
    k32 = ctypes.windll.kernel32
    _mutex = k32.CreateMutexW(None, False, "Local\\" + APP_NAME)
    return k32.GetLastError() != 183


# ── 开机自启 ────────────────────────────────────────────────────────────
def autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    return f'"{sys.executable}" "{os.path.abspath(__file__)}"'


def autostart_get() -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            v, _ = winreg.QueryValueEx(k, APP_NAME)
            return bool(v)
    except OSError:
        return False


def autostart_set(enable: bool) -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        if enable:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass
    return autostart_get()


# ── 窗口样式（Win32） ───────────────────────────────────────────────────
def find_hwnd():
    """优先取当前进程自己的窗口，避免 --debug 多实例时误操作另一个额度岛。"""
    try:
        user32 = ctypes.windll.user32
        found = []
        pid = os.getpid()

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def callback(hwnd, _):
            buf = ctypes.create_unicode_buffer(256)
            if not user32.GetWindowTextW(hwnd, buf, 256) or buf.value != TITLE:
                return True
            owner = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid:
                found.append(hwnd)
                return False
            return True

        user32.EnumWindows(callback, 0)
        if found:
            return found[0]
        return user32.FindWindowW(None, TITLE) or None
    except Exception:  # noqa: BLE001
        return None


def round_corners() -> None:
    """透明窗口交给 CSS 画圆角；禁用 DWM 圆角/边框，避免它按整个窗口矩形描边。"""
    hwnd = find_hwnd()
    if not hwnd:
        return
    try:
        dwm = ctypes.windll.dwmapi
        pref = ctypes.c_int(1)  # DWMWCP_DONOTROUND
        dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
        none = ctypes.c_int(-2)  # DWMWA_COLOR_NONE（0xFFFFFFFE）：不画边框
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(none), ctypes.sizeof(none))
    except Exception:  # noqa: BLE001
        pass


def hide_from_taskbar() -> None:
    """WS_EX_TOOLWINDOW：不进任务栏 / Alt-Tab，只留托盘图标。

    窗口创建时是隐藏的（等首屏就绪才 show），所以这里只改扩展样式、不碰 ShowWindow。
    """
    if sys.platform != "win32":
        return
    hwnd = find_hwnd()
    if not hwnd:
        return
    user32 = ctypes.windll.user32
    WS_EX_TOOLWINDOW, WS_EX_APPWINDOW = 0x80, 0x40000
    style = user32.GetWindowLongW(hwnd, GWLP_EXSTYLE)
    user32.SetWindowLongW(hwnd, GWLP_EXSTYLE, (style & ~WS_EX_APPWINDOW) | WS_EX_TOOLWINDOW)


def see_through(form) -> None:
    """在 WinForms UI 线程上启用逐像素透明，避免 pywebview 的 Mica 主题回调把透明区画成灰白底。"""
    try:
        from System.Drawing import Color

        class _MARGINS(ctypes.Structure):
            _fields_ = [("cxLeftWidth", ctypes.c_int), ("cxRightWidth", ctypes.c_int),
                        ("cyTopHeight", ctypes.c_int), ("cyBottomHeight", ctypes.c_int)]

        form.BackColor = Color.Black
        hwnd = wintypes.HWND(form.Handle.ToInt64())
        dwm = ctypes.windll.dwmapi
        dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        dwm.DwmExtendFrameIntoClientArea.argtypes = [wintypes.HWND, ctypes.c_void_p]
        none = ctypes.c_int(1)  # DWMSBT_NONE
        dwm.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(none), ctypes.sizeof(none))
        margins = _MARGINS(-1, -1, -1, -1)
        dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
    except Exception:  # noqa: BLE001
        pass


# ── 窗口形变动画（灵动岛） ────────────────────────────────────────────────
class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def monitor_work(hwnd):
    """窗口所在显示器的工作区（物理像素）(l, t, r, b)。"""
    try:
        user32 = ctypes.windll.user32
        hmon = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        if not hmon:
            return None
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return None
        wr = mi.rcWork
        return wr.left, wr.top, wr.right, wr.bottom
    except Exception:  # noqa: BLE001
        return None


class WinAnimator:
    """灵动岛形变：窗口矩形不动，逐帧 SetWindowRgn 改动画期间的可见形状。

    region 只负责裁剪/鼠标穿透；它的硬边被推到 CSS 形状外的透明留白里，
    真正可见的圆角由透明 WebView2 按 CSS border-radius 抗锯齿合成。
    形变使用轻微欠阻尼弹簧，并保留中断前的速度，快速反复切换也不会重新顿一下。
    """

    def __init__(self):
        self._cv = threading.Condition()
        self._target = None
        self._thread = None
        self._rect = None  # 当前 region，(x, y, w, h, r) 单位 CSS px（窗口坐标）
        self._vel = (0.0, 0.0, 0.0, 0.0, 0.0)

    def set_target(self, x, y, w, h, r, k, ms=520):
        with self._cv:
            self._target = (float(x), float(y), float(w), float(h), float(r), float(k), max(0, int(ms)))
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._loop, name="winanim", daemon=True)
                self._thread.start()
            self._cv.notify_all()

    @staticmethod
    def _spring_state(t, x0, v0, target, stiffness, damping, mass=1.0):
        """欠阻尼弹簧在 t 秒时的位置与速度（解析解，避免积分累积误差）。"""
        wn = math.sqrt(stiffness / mass)
        zeta = damping / (2.0 * math.sqrt(stiffness * mass))
        if zeta < 1.0:
            wd = wn * math.sqrt(max(1e-6, 1.0 - zeta * zeta))
            decay = math.exp(-zeta * wn * t)
            c, s = math.cos(wd * t), math.sin(wd * t)
            a = x0 - target
            b = (v0 + zeta * wn * a) / wd
            disp = decay * (a * c + b * s)
            vel = decay * ((-zeta * wn) * (a * c + b * s) + wd * (-a * s + b * c))
            return target + disp, vel
        # 正常参数不会到这里；临界/过阻尼时用单调衰减兜底。
        decay = math.exp(-wn * t)
        return target + (x0 - target) * decay, -wn * (x0 - target) * decay

    def _loop(self):
        if sys.platform != "win32":
            return
        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        while True:
            with self._cv:
                while self._target is None:
                    if not self._cv.wait(1.2):
                        if self._target is None:
                            self._thread = None
                            return
                x1, y1, w1, h1, r1, k, ms = self._target
                self._target = None
            hwnd = find_hwnd()
            if not hwnd:
                continue
            rc = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rc))
            cw, ch = (rc.right - rc.left) / k, (rc.bottom - rc.top) / k  # 画布尺寸（CSS px）
            if self._rect is None:
                self._rect = (0.0, 0.0, cw, ch, 16.0)
            x0, y0, w0, h0, r0 = self._rect
            start = (x0, y0, w0, h0, r0)
            v0 = self._vel
            target = (x1, y1, w1, h1, r1)
            t_start = time.perf_counter()
            # 以 520ms 为基准缩放弹簧频率；阻尼比保持不变，所以快慢不同但手感一致。
            scale = (520.0 / max(120.0, float(ms))) ** 2 if ms > 0 else 1.0
            stiffness, damping = 240.0 * scale, 24.2 * math.sqrt(scale)
            while True:
                with self._cv:
                    if self._target is not None:  # 新目标：从当前姿态与速度重新出发
                        break
                t = time.perf_counter() - t_start
                if ms <= 0:
                    vals, vels = target, (0.0, 0.0, 0.0, 0.0, 0.0)
                else:
                    state = [self._spring_state(t, start[i], v0[i], target[i], stiffness, damping)
                             for i in range(5)]
                    vals = tuple(s[0] for s in state)
                    vels = tuple(s[1] for s in state)
                    err = max(abs(vals[i] - target[i]) for i in range(5))
                    speed = max(abs(v) for v in vels)
                    if (err < 0.04 and speed < 0.08) or t > 1.4:
                        vals, vels = target, (0.0, 0.0, 0.0, 0.0, 0.0)
                x, y, w, h, r = vals
                # 夹在画布内，避免弹簧回弹越界。
                x = max(0.0, x)
                y = max(0.0, y)
                w = min(max(1.0, w), max(1.0, cw - x))
                h = min(max(1.0, h), max(1.0, ch - y))
                r = max(0.0, r)
                try:
                    # 透明留白随高度连续变化，避免胶囊/面板交界处 region 突然跳一截。
                    panelness = min(1.0, max(0.0, (h - 46.0) / 120.0))
                    pad = 28.0 - 26.0 * panelness
                    px = int(round((x - pad) * k))
                    py = int(round((y - pad) * k))
                    pw = max(1, int(round((w + pad * 2) * k)))
                    ph = max(1, int(round((h + pad * 2) * k)))
                    rr = max(0, min(int(round((r + pad) * k)), min(pw, ph) // 2))
                    hrgn = gdi32.CreateRoundRectRgn(px, py, px + pw + 1, py + ph + 1, rr * 2, rr * 2)
                    if hrgn:
                        user32.SetWindowRgn(hwnd, hrgn, True)  # region 归系统所有，勿删
                    self._rect = (x, y, w, h, r)
                    self._vel = vels
                except Exception:  # noqa: BLE001
                    pass
                if ms <= 0 or vals == target:
                    break
                time.sleep(0.008)


# ── JS 桥 ───────────────────────────────────────────────────────────────
class Api:
    def __init__(self):
        self._window = None
        self._tray = None
        self._visible = True
        self._ready = False   # 页面首屏（首轮数据+尺寸/定位）就绪后由 JS 置 True，之后才显示窗口
        self._opacity = 1.0
        self._anim = WinAnimator()
        self._dbg_fit = []
        self._update_lock = threading.Lock()
        self._updating = False
        self._update_info = None

    # ---- 基础数据 ----
    def _inst_public(self):
        """给前端的实例视图：附带插件是否存在、哪些密钥已保存（不返回密钥本身）。"""
        metas = {m["id"]: m for m in loader.scan_meta()[0]}
        sec = store.load_secrets()
        out = []
        for i in store.load_instances().get("instances", []):
            out.append({
                "id": i["id"],
                "type": i.get("type", ""),
                "name": i.get("name") or i.get("type", ""),
                "enabled": i.get("enabled", True),
                "has_plugin": i.get("type", "") in metas,
                "secret_keys": list((sec.get(i["id"]) or {}).keys()),
                "options": i.get("options") or {},
            })
        return out

    def bootstrap(self):
        providers, perr = loader.scan_meta()
        return {
            "instances": self._inst_public(),
            "config": store.load_config(),
            "providers": providers,
            "plugin_errors": perr,
            "providers_dir": store.providers_dir(),
            "autostart": autostart_get(),
            "version": store.VERSION,
            "app_name": store.APP_NAME_CN,
        }

    def refresh(self):
        res = engine.refresh_all()
        self._sync_tray(res)
        return res

    def _sync_tray(self, res: dict) -> None:
        if not self._tray:
            return
        results = res.get("results") or {}
        insts = {i["id"]: i for i in store.load_instances().get("instances", [])}
        worst = None
        parts = []
        for iid, r in results.items():
            name = (insts.get(iid) or {}).get("name") or iid
            if not r.get("ok"):
                parts.append(f"{name} 读取失败")
                continue
            pcts = [m.get("remaining_percent") for m in r.get("metrics", [])
                    if m.get("remaining_percent") is not None]
            if pcts:
                pmin = min(pcts)
                parts.append(f"{name} {round(pmin)}%")
                worst = pmin if worst is None else min(worst, pmin)
            else:
                parts.append(f"{name} —")
        tip = store.APP_NAME_CN + " · " + " · ".join(parts)
        if worst is None:
            self._tray.update(tip, None, TRAY_COLOR_OK)
        else:
            color = TRAY_COLOR_BAD if worst <= 0.5 else (TRAY_COLOR_LOW if worst <= 20 else TRAY_COLOR_OK)
            self._tray.update(tip, worst, color)

    def rescan_plugins(self):
        providers, perr = loader.scan_meta()
        return {"providers": providers, "plugin_errors": perr}

    # ---- 实例增删改 ----
    def add_instance(self, payload):
        metas = {m["id"]: m for m in loader.scan_meta()[0]}
        typ = (payload or {}).get("type", "")
        meta = metas.get(typ)
        if not meta:
            return {"ok": False, "error": f"插件不存在：{typ}"}
        data = store.load_instances()
        inst = {
            "id": store.new_id(typ),
            "type": typ,
            "name": (payload.get("name") or meta["name"]).strip(),
            "enabled": True,
        }
        self._save_values(inst["id"], meta, payload.get("values") or {}, data, is_new=True)
        data.setdefault("instances", []).append(inst)
        store.save_instances(data)
        return {"ok": True, "instances": self._inst_public(), "id": inst["id"]}

    def update_instance(self, iid, payload):
        metas = {m["id"]: m for m in loader.scan_meta()[0]}
        data = store.load_instances()
        inst = next((i for i in data.get("instances", []) if i["id"] == iid), None)
        if not inst:
            return {"ok": False, "error": "实例不存在"}
        meta = metas.get(inst["type"])
        if payload.get("name") is not None:
            inst["name"] = payload["name"].strip() or inst.get("name") or inst["type"]
        if meta and payload.get("values"):
            self._save_values(iid, meta, payload["values"], data, is_new=False)
        store.save_instances(data)
        return {"ok": True, "instances": self._inst_public()}

    def delete_instance(self, iid):
        data = store.load_instances()
        data["instances"] = [i for i in data.get("instances", []) if i["id"] != iid]
        store.save_instances(data)
        sec = store.load_secrets()
        if sec.pop(iid, None) is not None:
            store.save_secrets(sec)
        return {"ok": True, "instances": self._inst_public()}

    def secret_state(self, iid):
        """返回该实例已保存的密钥字段名（不含值）。"""
        return list((store.load_secrets().get(iid) or {}).keys())

    def _save_values(self, iid, meta, values, data, is_new: bool):
        secrets = store.load_secrets()
        box = secrets.setdefault(iid, {})
        opts = {}
        inst = next((i for i in data.get("instances", []) if i["id"] == iid), None)
        if inst is not None and inst.get("options"):
            opts.update(inst["options"])
        for f in meta["fields"]:
            k = f["key"]
            if k not in values:
                continue
            v = values.get(k)
            v = "" if v is None else str(v).strip()
            if f["secret"]:
                if v == CLEAR:
                    box.pop(k, None)
                elif v:
                    box[k] = v
            else:
                if v:
                    opts[k] = v
                else:
                    opts.pop(k, None)
        secrets[iid] = box
        store.save_secrets(secrets)
        if inst is not None:
            inst["options"] = opts

    # ---- 配置 ----
    def apply_opacity(self, alpha: float) -> None:
        """透明度走 CSS 合成层，避免 WS_EX_LAYERED 把透明像素变成整窗灰底。"""
        try:
            self._opacity = max(0.0, min(1.0, float(alpha)))
        except (TypeError, ValueError):
            self._opacity = 0.97
        self._push(f"window.__setOpacity && window.__setOpacity({self._opacity:.4f})")

    def set_config(self, patch):
        patch = patch or {}
        cfg = store.save_config(patch)
        if "opacity" in patch:
            self.apply_opacity(cfg.get("opacity", 0.97))
        return cfg

    def set_opacity(self, value):
        try:
            v = max(0.4, min(1.0, float(value)))
        except (TypeError, ValueError):
            v = 0.97
        store.save_config({"opacity": v})
        self.apply_opacity(v)
        return v

    def set_topmost(self, flag):
        ok = bool(flag)
        try:
            self._window.on_top = ok
        except Exception:  # noqa: BLE001
            pass
        store.save_config({"topmost": ok})
        return ok

    def autostart_get(self):
        return autostart_get()

    def autostart_set(self, flag):
        try:
            return autostart_set(bool(flag))
        except Exception as e:  # noqa: BLE001
            return {"error": str(e)}

    # ---- 在线更新 ----
    def _push_update(self, payload):
        self._push("window.__updateState && window.__updateState(" + json.dumps(payload, ensure_ascii=False) + ")")

    def check_update(self, notify=False):
        with self._update_lock:
            try:
                info = updater.check_update(store.VERSION)
            except Exception as e:  # noqa: BLE001
                info = {"ok": False, "error": str(e), "update_available": False}
        self._update_info = info
        try:
            store.save_config({"last_update_check": int(time.time())})
        except Exception:
            pass
        if notify:
            self._push_update(info)
        return info

    def apply_update(self):
        if self._updating:
            return {"ok": False, "error": "正在更新，请勿重复操作"}
        self._updating = True
        try:
            info = updater.check_update(store.VERSION)
            if not info.get("update_available"):
                self._updating = False
                return {"ok": False, "error": "当前已经是最新版本"}
            self._push_update({"ok": True, "updating": True, "message": "正在下载更新…", "latest": info["latest"]})
            package = updater.download_update(
                info,
                lambda stage, percent: self._push_update({
                    "ok": True,
                    "updating": True,
                    "stage": stage,
                    "percent": percent,
                    "message": "正在下载更新…" if stage == "downloading" else "正在校验更新包…",
                    "latest": info["latest"],
                }),
            )
            updater.schedule_apply(package, info)
            result = {"ok": True, "updating": True, "message": "更新包已校验，应用即将重启", "latest": info["latest"]}
            self._push_update(result)
            threading.Thread(target=self._restart_after_update, daemon=True).start()
            return result
        except Exception as e:  # noqa: BLE001
            self._updating = False
            result = {"ok": False, "updating": False, "error": str(e)}
            self._push_update(result)
            return result

    def _restart_after_update(self):
        time.sleep(1.2)
        self.quit()

    def open_release(self, url):
        url = str(url or "")
        if not url.startswith("https://"):
            return "无效的发布页地址"
        try:
            os.startfile(url)  # noqa: S606
        except Exception as e:  # noqa: BLE001
            return str(e)
        return ""

    def open_providers_dir(self):
        try:
            os.startfile(store.providers_dir())  # noqa: S606
        except Exception as e:  # noqa: BLE001
            return str(e)
        return ""

    def open_plugin_template(self):
        try:
            os.startfile(os.path.join(store.providers_dir(), "_template.py"))  # noqa: S606
        except Exception as e:  # noqa: BLE001
            return str(e)
        return ""

    def set_providers_dir(self, path):
        """切换插件目录（空字符串 = 恢复默认：程序旁的 providers/）。"""
        try:
            raw = ("" if path is None else str(path)).strip()
            if raw:
                p = os.path.abspath(os.path.expanduser(os.path.expandvars(raw)))
                try:
                    os.makedirs(p, exist_ok=True)
                except OSError as e:
                    return {"ok": False, "error": f"无法创建目录：{e}"}
                if not os.access(p, os.W_OK):
                    return {"ok": False, "error": "目录不可写"}
                if os.path.normcase(p) == os.path.normcase(os.path.abspath(store.PROVIDERS_DIR)):
                    p = ""
                store.save_config({"providers_dir": p})
            else:
                store.save_config({"providers_dir": ""})
            store.ensure_layout()
            providers, perr = loader.scan_meta()
            return {"ok": True, "providers_dir": store.providers_dir(),
                    "providers": providers, "plugin_errors": perr}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def pick_providers_dir(self):
        """弹系统文件夹选择框，选好后立即生效。"""
        try:
            import webview as _wv
            res = self._window.create_file_dialog(_wv.FOLDER_DIALOG)
            if not res:
                return {"ok": False, "cancelled": True}
            path = res[0] if isinstance(res, (list, tuple)) else res
            return self.set_providers_dir(path)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    # ---- 托盘 ----
    def tray_state(self):
        cfg = store.load_config()
        return {
            "visible": bool(self._visible),
            "compact": bool(cfg.get("compact")),
            "theme": cfg.get("theme") or "light",
            "topmost": bool(cfg.get("topmost", True)),
            "autostart": bool(autostart_get()),
        }

    def _push(self, js: str) -> None:
        try:
            if self._window and self._visible:
                self._window.evaluate_js(js)
        except Exception:  # noqa: BLE001
            pass

    def tray_action(self, name):
        try:
            if name == "toggle_show":
                if self._visible:
                    self._window.hide()
                    self._visible = False
                else:
                    self._window.show()
                    self._visible = True
                    self._push("window.__reload && window.__reload()")
            elif name == "toggle_compact":
                cfg = store.load_config()
                store.save_config({"compact": not cfg.get("compact")})
                self._push("window.__reload && window.__reload()")
            elif name == "theme_light":
                store.save_config({"theme": "light"})
                self._push("window.__reload && window.__reload()")
            elif name == "theme_dark":
                store.save_config({"theme": "dark"})
                self._push("window.__reload && window.__reload()")
            elif name == "refresh":
                if self._visible:
                    self._push("window.__refreshNow && window.__refreshNow()")
                else:
                    threading.Thread(target=self.refresh, daemon=True).start()
            elif name == "check_update":
                threading.Thread(target=lambda: self.check_update(True), daemon=True).start()
            elif name == "toggle_topmost":
                v = not bool(store.load_config().get("topmost", True))
                store.save_config({"topmost": v})
                self._window.on_top = v
            elif name == "toggle_autostart":
                autostart_set(not autostart_get())
            elif name == "quit":
                self.quit()
        except Exception:  # noqa: BLE001
            pass
        return None

    def window_ready(self):
        """页面首屏（数据+尺寸+位置）就绪后由 JS 调用 → 允许显示窗口。"""
        self._ready = True
        return None

    def status(self):
        """调试用状态。"""
        cfg = store.load_config()
        return {
            "tray": bool(self._tray and self._tray.alive),
            "tray_obj": self._tray is not None,
            "visible": self._visible,
            "theme": cfg.get("theme"),
            "compact": cfg.get("compact"),
            "hover_expand": cfg.get("hover_expand"),
            "opacity": cfg.get("opacity"),
            "fit": list(self._dbg_fit),
        }

    # ---- 窗口 ----
    def fit_window(self, rx, ry, rw, rh, radius=None, ms=None, inner_w=None):
        """按页面 #app 的视口坐标矩形裁剪窗口可见区域（region 形变）。

        - 窗口画布只在内容超出时向右下瞬时扩容（不参与动画）
        - 可见形状 = region：逐帧弹簧插值（胶囊 ↔ 面板），ms<=0 立即到位
        """
        try:
            rx, ry, rw, rh = float(rx), float(ry), float(rw), float(rh)
            if rw <= 0 or rh <= 0 or not self._window:
                return None
            hwnd = find_hwnd()
            if not hwnd:
                return None
            user32 = ctypes.windll.user32
            rc = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rc))
            pw, ph = rc.right - rc.left, rc.bottom - rc.top
            k = 1.0
            if inner_w:
                try:
                    iw = float(inner_w)
                    if iw > 0 and pw > 0:
                        k = pw / iw
                except (TypeError, ValueError):
                    k = 1.0
            if not (0.4 < k < 6.0):
                k = 1.0
            need_w = int(math.ceil((rx + rw) * k))
            need_h = int(math.ceil((ry + rh) * k))
            if need_w > pw or need_h > ph:
                nw, nh = max(pw, need_w), max(ph, need_h)
                # SWP_NOMOVE|SWP_NOZORDER|SWP_NOACTIVATE：向右下长大，坐标原点不变
                user32.SetWindowPos(hwnd, 0, 0, 0, nw, nh, 0x0002 | 0x0004 | 0x0010)
                try:
                    user32.RedrawWindow(hwnd, None, None, 0x0001 | 0x0004 | 0x0080 | 0x0100)
                except Exception:  # noqa: BLE001
                    pass
            r = 16.0 if radius is None else max(0.0, float(radius))
            dur = int(ms) if ms is not None else 320
            self._dbg_fit.append([round(rx, 1), round(ry, 1), round(rw, 1), round(rh, 1), round(r, 1), dur, round(k, 3)])
            del self._dbg_fit[:-8]
            self._anim.set_target(rx, ry, rw, rh, r, k, max(0, dur))
        except Exception:  # noqa: BLE001
            pass
        return None

    def move_window(self, x, y):
        """把窗口移到逻辑坐标 (x, y)。"""
        try:
            self._window.move(int(x), int(y))
        except Exception:  # noqa: BLE001
            pass
        return None

    def _save_pos(self) -> None:
        """按灵动岛形变后的真实窗口位置，记录逻辑坐标（供下次启动/托盘重载用）。"""
        try:
            hwnd = find_hwnd()
            if not hwnd:
                return
            rc = wintypes.RECT()
            ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rc))
            s = 1.0
            try:
                dpi = ctypes.windll.user32.GetDpiForWindow(hwnd) or 96
                s = dpi / 96.0
            except Exception:  # noqa: BLE001
                pass
            store.save_config({"x": int(round(rc.left / s)), "y": int(round(rc.top / s))})
        except Exception:  # noqa: BLE001
            pass

    def quit(self):
        self._save_pos()
        try:
            if self._tray:
                self._tray.stop()
        except Exception:  # noqa: BLE001
            pass
        try:
            self._window.destroy()
        except Exception:  # noqa: BLE001
            pass
        return None


# ── 启动 ────────────────────────────────────────────────────────────────
def main() -> None:
    debug = "--debug" in sys.argv
    if not debug and not single_instance():
        return

    store.ensure_layout()
    cfg = store.load_config()
    if os.environ.get("UW_CDP_PORT"):
        webview.settings["REMOTE_DEBUGGING_PORT"] = int(os.environ["UW_CDP_PORT"])
    api = Api()
    index = pathlib.Path(store.UI_DIR, "index.html").as_uri()
    light = (cfg.get("theme") or "light") != "dark"
    win = webview.create_window(
        TITLE,
        url=index,
        js_api=api,
        width=int(cfg.get("width", 432)),
        height=300,
        hidden=True,                    # 先隐藏建窗，首屏就绪后再 show（避免露出空白框再挪位置）
        x=cfg.get("x"), y=cfg.get("y"),  # 初始位置直接用上次保存的逻辑坐标
        frameless=True,
        transparent=True,
        on_top=bool(cfg.get("topmost", True)),
        resizable=False,
        easy_drag=False,
        shadow=False,
        min_size=(1, 1),   # 默认 (200,100) 会顶住灵动岛胶囊形变，置极小
        background_color="#e9f3ff" if light else "#0d0f14",
        text_select=False,
        zoomable=False,
        confirm_close=False,
    )
    api._window = win

    def before_show():
        see_through(win.native)

    win.events.before_show += before_show

    def on_closed():
        api._save_pos()

    win.events.closed += on_closed

    def after_start():
        # 0) 等窗口句柄真的建出来（after_start 线程可能跑在窗口创建之前）
        for _ in range(250):
            if find_hwnd():
                break
            time.sleep(0.02)
        # 1) 透明外壳已在 before_show 的 UI 线程上设置；这里再修复一次并移除 Mica 主题回调
        try:
            hide_from_taskbar()
            try:
                from Microsoft.Win32 import SystemEvents
                SystemEvents.UserPreferenceChanged -= win.native.on_system_theme_changed
            except Exception:  # noqa: BLE001
                pass
            try:
                from System import Action
                win.native.Invoke(Action(lambda: see_through(win.native)))
            except Exception:  # noqa: BLE001
                pass
            round_corners()
            win.show()
        except Exception:  # noqa: BLE001
            pass
        api._visible = True
        target = max(0.4, min(1.0, float(cfg.get("opacity", 0.97) or 0.97)))
        # 2) 等页面首屏（数据 / region 尺寸 / 位置）就绪
        t0 = time.time()
        while time.time() - t0 < 8.0 and not api._ready:
            time.sleep(0.04)
        time.sleep(0.05)
        # 3) 淡入（约 200ms）——此时内容已经画好，不会闪空白
        steps = 12
        for i in range(1, steps + 1):
            e = 1.0 - (1.0 - i / steps) ** 3
            api.apply_opacity(target * e)
            time.sleep(0.016)
        api.apply_opacity(target)
        api._push("window.__enter && window.__enter()")   # 提示前端：露面了，开播额度使用动画
        try:
            api._tray = TrayIcon(api)
            api._tray.start()
        except Exception:  # noqa: BLE001
            import traceback
            try:
                with open(os.path.join(store.ROOT, "tray_error.log"), "a", encoding="utf-8") as f:
                    f.write(traceback.format_exc())
            except OSError:
                pass
        try:
            last_check = float(store.load_config().get("last_update_check", 0) or 0)
        except (TypeError, ValueError):
            last_check = 0
        if time.time() - last_check > 86400:
            threading.Thread(target=lambda: api.check_update(True), daemon=True).start()

    threading.Thread(target=after_start, daemon=True).start()
    webview.start(debug=debug)


if __name__ == "__main__":
    main()
