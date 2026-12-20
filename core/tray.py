# -*- coding: utf-8 -*-
"""系统托盘图标（pystray）+ 右键菜单。

图标画成小圆环：弧长 = 剩余最少的那个额度源的剩余百分比，颜色随状态变。
菜单项的状态都通过回调实时向 Api 查询，所以任何地方改了配置，托盘菜单重开即同步。
"""
from __future__ import annotations

import math
import threading

import pystray
from PIL import Image, ImageDraw

TRAY_COLOR_OK = (46, 140, 255)
TRAY_COLOR_LOW = (240, 150, 20)
TRAY_COLOR_BAD = (232, 76, 84)


def ring_icon(percent=None, color=TRAY_COLOR_OK) -> Image.Image:
    """托盘图标：透明底 + 白色圆环轨道 + 彩色进度弧（深/浅色任务栏都清晰）。

    弧长 = 剩余最少的百分比；0% 时环心画一个红点；未知（None）画蓝点。
    4x 超采样后缩到 64px，16px 托盘尺寸下边缘依然干净。
    """
    S = 4
    n = 64 * S
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = int(n * 0.15)
    pad = int(n * 0.14)
    box = (pad, pad, n - pad, n - pad)
    cx = cy = n / 2.0
    r = (n - 2 * pad) / 2.0
    # 外圈深色描边：亮色任务栏上也看得清
    d.arc(box, 0, 360, fill=(8, 20, 40, 110), width=w + S * 3)
    d.arc(box, 0, 360, fill=(255, 255, 255, 240), width=w)
    dot = int(n * 0.115)
    if percent is None:
        d.ellipse((cx - dot, cy - dot, cx + dot, cy + dot), fill=color + (255,))
        return img.resize((64, 64), Image.LANCZOS)
    frac = max(0.0, min(1.0, float(percent) / 100.0))
    if frac > 0.02:
        end = -90 + 360 * frac
        d.arc(box, -90, end, fill=color + (255,), width=w)
        for ang in (-90, end):  # 圆头端点
            a = math.radians(ang)
            px, py = cx + r * math.cos(a), cy + r * math.sin(a)
            d.ellipse((px - w / 2, py - w / 2, px + w / 2, py + w / 2), fill=color + (255,))
    else:
        d.ellipse((cx - dot, cy - dot, cx + dot, cy + dot), fill=color + (255,))
    return img.resize((64, 64), Image.LANCZOS)


class TrayIcon:
    def __init__(self, api):
        self.api = api
        self.icon = None
        self.alive = False
        self._thread: threading.Thread | None = None

    # ── 生命周期 ──
    def start(self) -> None:
        try:
            self._start()
        except Exception as e:  # noqa: BLE001
            self.alive = False
            import traceback
            self._log_error(traceback.format_exc())

    def _start(self) -> None:
        self.icon = pystray.Icon(
            "QuotaIsland",
            ring_icon(None),
            "额度岛",
            pystray.Menu(
                pystray.MenuItem(
                    lambda item: "隐藏悬浮窗" if self.api.tray_state()["visible"] else "显示悬浮窗",
                    lambda: self.api.tray_action("toggle_show"),
                    default=True,
                ),
                pystray.MenuItem(
                    "灵动胶囊",
                    lambda: self.api.tray_action("toggle_compact"),
                    checked=lambda item: bool(self.api.tray_state()["compact"]),
                ),
                pystray.MenuItem(
                    "主题",
                    pystray.Menu(
                        pystray.MenuItem(
                            "浅色 · 冰蓝",
                            lambda: self.api.tray_action("theme_light"),
                            checked=lambda item: self.api.tray_state()["theme"] != "dark",
                            radio=True,
                        ),
                        pystray.MenuItem(
                            "深色",
                            lambda: self.api.tray_action("theme_dark"),
                            checked=lambda item: self.api.tray_state()["theme"] == "dark",
                            radio=True,
                        ),
                    ),
                ),
                pystray.MenuItem("立即刷新", lambda: self.api.tray_action("refresh")),
                pystray.MenuItem("检查更新", lambda: self.api.tray_action("check_update")),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(
                    "窗口置顶",
                    lambda: self.api.tray_action("toggle_topmost"),
                    checked=lambda item: bool(self.api.tray_state()["topmost"]),
                ),
                pystray.MenuItem(
                    "开机自启",
                    lambda: self.api.tray_action("toggle_autostart"),
                    checked=lambda item: bool(self.api.tray_state()["autostart"]),
                ),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("退出", lambda: self.api.tray_action("quit")),
            ),
        )
        self._thread = threading.Thread(target=self._run, name="tray", daemon=True)
        self._thread.start()

    def _log_error(self, text: str) -> None:
        try:
            import os
            from . import store
            with open(os.path.join(store.ROOT, "tray_error.log"), "a", encoding="utf-8") as f:
                f.write(text + "\n")
        except Exception:  # noqa: BLE001
            pass

    def _run(self) -> None:
        try:
            self.alive = True
            self.icon.run()
        except Exception:  # noqa: BLE001
            self.alive = False
            import traceback
            self._log_error(traceback.format_exc())

    # ── 刷新后更新图标 / 提示 ──
    def update(self, tip: str, percent, color) -> None:
        if not self.icon:
            return
        try:
            self.icon.icon = ring_icon(percent, color)
            self.icon.title = tip[:120]
        except Exception:  # noqa: BLE001
            pass

    def stop(self) -> None:
        self.alive = False
        try:
            if self.icon:
                self.icon.stop()
        except Exception:  # noqa: BLE001
            pass
