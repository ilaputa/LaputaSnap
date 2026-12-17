"""系统截图引擎：基于 mss 捕获真实 Windows 桌面（含其他程序窗口）。

返回 PNG base64 给前端画布作为底图。处理多显示器负坐标与不同 DPI。
"""
from __future__ import annotations

import base64
import ctypes
import io
from ctypes import wintypes
from typing import Any

import mss
from PIL import Image, ImageDraw

from . import i18n, paths


def list_monitors() -> list[dict[str, Any]]:
    with mss.mss() as sct:
        out = []
        for i, m in enumerate(sct.monitors):
            if i == 0:
                continue  # monitor[0] 是虚拟屏幕（所有显示器拼合）
            out.append({
                "handle": i,
                "index": i,
                "x": m["left"],
                "y": m["top"],
                "width": m["width"],
                "height": m["height"],
                "name": i18n.t("显示器 {i}", i=i),
                "primary": i == 1,
            })
        return out


def _to_result(img: Image.Image, region: dict[str, Any], include_cursor: bool) -> dict[str, Any]:
    if include_cursor:
        try:
            pt = wintypes.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            x = pt.x - int(region["left"])
            y = pt.y - int(region["top"])
            if 0 <= x < img.width and 0 <= y < img.height:
                d = ImageDraw.Draw(img)
                # 简易白色箭头指针（保证可见，非精确系统光标形状）
                pts = [(x, y), (x, y + 16), (x + 4, y + 12),
                       (x + 7, y + 18), (x + 10, y + 16), (x + 7, y + 10), (x + 13, y + 9)]
                d.polygon(pts, fill=(255, 255, 255), outline=(0, 0, 0))
        except Exception:
            pass

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return {
        "png_base64": b64,
        "pngBase64": b64,
        "width": img.width,
        "height": img.height,
        "offset_x": int(region["left"]),
        "offset_y": int(region["top"]),
    }


def capture_region(left: int, top: int, width: int, height: int,
                   include_cursor: bool = True) -> dict[str, Any]:
    """截取真实桌面上的任意矩形（物理像素坐标，支持多显示器负坐标）。"""
    left, top = int(left), int(top)
    width, height = max(1, int(width)), max(1, int(height))
    region = {"left": left, "top": top, "width": width, "height": height}
    with mss.mss() as sct:
        raw = sct.grab(region)
        img = Image.frombytes("RGB", (raw.width, raw.height), raw.rgb)
    return _to_result(img, region, include_cursor)


def capture_screen(monitor_handle: int | None, include_cursor: bool) -> dict[str, Any]:
    """捕获指定显示器（或全部）的桌面帧。"""
    with mss.mss() as sct:
        if monitor_handle is None or int(monitor_handle) <= 0:
            region = sct.monitors[0]  # 虚拟屏幕（含负坐标多显示器）
        else:
            idx = int(monitor_handle)
            region = sct.monitors[idx] if idx < len(sct.monitors) else sct.monitors[0]
        region = dict(region)
    return capture_region(region["left"], region["top"],
                          region["width"], region["height"], include_cursor)


def capture_active_window(include_cursor: bool = True) -> dict[str, Any]:
    """捕获触发快捷键时处于前台的窗口矩形。"""
    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long), ("top", ctypes.c_long),
            ("right", ctypes.c_long), ("bottom", ctypes.c_long),
        ]

    u = ctypes.windll.user32
    hwnd = u.GetForegroundWindow()
    if not hwnd:
        return capture_screen(None, include_cursor)
    r = RECT()
    if not u.GetWindowRect(hwnd, ctypes.byref(r)):
        return capture_screen(None, include_cursor)
    # DWM 阴影会让 GetWindowRect 略大于可见窗口；用 DWMWA_EXTENDED_FRAME_BOUNDS 更准
    try:
        class DWM_RECT(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long),
            ]
        bounds = DWM_RECT()
        ctypes.windll.dwmapi.DwmGetWindowAttribute(
            hwnd, 9, ctypes.byref(bounds), ctypes.sizeof(bounds)
        )
        if bounds.right > bounds.left and bounds.bottom > bounds.top:
            r = bounds
    except Exception:
        pass
    return capture_region(r.left, r.top, r.right - r.left, r.bottom - r.top,
                          include_cursor)
