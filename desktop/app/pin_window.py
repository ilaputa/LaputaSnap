"""原生 Win32 贴图窗口（GDI 分层窗口，不依赖 WebView2）。

贴图本身只是一张静态图片。之前用 pywebview/WebView2 窗口承载：
拖动时 WebView2 的合成画面跟不上窗口位置，表现为刚起步时内容“滚”一下、
停顿时又闪一下。这里改为纯 Win32 分层窗口：
  - 整张图片用 UpdateLayeredWindow 一次性提交（含边框/阴影/悬停按钮）；
  - 拖动直接走系统原生移动循环（WM_NCLBUTTONDOWN + HTCAPTION），
    窗口与其像素是同一张合成表面，由 DWM 整体移动，不会漂移/闪烁；
  - 滚轮缩放、双击 1:1、右键关闭、悬停关闭按钮都由窗口过程直接处理。
"""
from __future__ import annotations

import ctypes
import threading
import uuid
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from . import paths

# 关键：三个 DLL 都用私有实例。ctypes.windll.* 返回的是进程级共享对象，
# 任何模块给它设置 argtypes 都会覆盖其它模块的设置（例如 region_overlay 把
# CreateDIBSection 的第二个参数声明成 POINTER(BITMAPINFO)，贴图这边需要的是
# POINTER(BITMAPINFOHEADER)），调用时就会抛 TypeError 导致贴图窗口空白/创建失败。
user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# ---------- Win32 常量 ----------
WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

CS_DBLCLKS = 0x0008
WM_DESTROY = 0x0002
WM_PAINT = 0x000F
WM_CLOSE = 0x0010
WM_ERASEBKGND = 0x0014
WM_SETCURSOR = 0x0020
WM_MOUSEACTIVATE = 0x0021
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_MOUSEWHEEL = 0x020A
WM_MOUSELEAVE = 0x02A3
WM_NCLBUTTONDOWN = 0x00A1
HTCAPTION = 2
HTCLIENT = 1
MA_NOACTIVATE = 3
IDC_ARROW = 32512
IDC_HAND = 32649
IDC_SIZEALL = 32646
SW_SHOWNOACTIVATE = 4
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
HWND_TOPMOST = -1
ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0
AC_SRC_ALPHA = 1
DIB_RGB_COLORS = 0
LOGPIXELSX = 88
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79
TME_LEAVE = 0x00000002
ERROR_CLASS_ALREADY_EXISTS = 1410
CLASS_NAME = "LaputaSnapPinWindow"

WNDPROC = ctypes.WINFUNCTYPE(
    wintypes.LPARAM, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", ctypes.c_void_p),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class TRACKMOUSEEVENT(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("hwndTrack", wintypes.HWND),
        ("dwHoverTime", wintypes.DWORD),
    ]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [
        ("hdc", wintypes.HDC),
        ("fErase", wintypes.BOOL),
        ("rcPaint", wintypes.RECT),
        ("fRestore", wintypes.BOOL),
        ("fIncUpdate", wintypes.BOOL),
        ("rgbReserved", ctypes.c_byte * 32),
    ]


# ---------- 函数签名 ----------
user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.BeginPaint.restype = wintypes.HDC
user32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.EndPaint.restype = wintypes.BOOL
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageW.restype = wintypes.LPARAM
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = wintypes.LPARAM
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = wintypes.LPARAM
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.PostQuitMessage.restype = None
user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
user32.LoadCursorW.restype = ctypes.c_void_p
user32.SetCursor.argtypes = [ctypes.c_void_p]
user32.SetCursor.restype = ctypes.c_void_p
user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(POINT)]
user32.ScreenToClient.restype = wintypes.BOOL
user32.ReleaseCapture.argtypes = []
user32.ReleaseCapture.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.ReleaseDC.restype = ctypes.c_int
user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, wintypes.HDC, ctypes.POINTER(POINT), ctypes.POINTER(SIZE),
    wintypes.HDC, ctypes.POINTER(POINT), wintypes.COLORREF,
    ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
]
user32.UpdateLayeredWindow.restype = wintypes.BOOL
user32.TrackMouseEvent.argtypes = [ctypes.POINTER(TRACKMOUSEEVENT)]
user32.TrackMouseEvent.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t

gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.CreateDIBSection.argtypes = [
    wintypes.HDC, ctypes.POINTER(BITMAPINFOHEADER), wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.GetDeviceCaps.argtypes = [wintypes.HDC, ctypes.c_int]
gdi32.GetDeviceCaps.restype = ctypes.c_int

kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE

# ---------- 窗口类与窗口过程分发 ----------
_CLASS_LOCK = threading.Lock()
_CLASS_READY = False
_CLASS_PROC = None
_PINS: dict = {}
_PINS_LOCK = threading.Lock()


def _lo_word(v: int) -> int:
    return ctypes.c_short(v & 0xFFFF).value


def _xy(lparam: int) -> tuple[int, int]:
    return _lo_word(lparam), _lo_word(lparam >> 16)


def _dpi_scale() -> float:
    try:
        hdc = user32.GetDC(None)
        dpi = gdi32.GetDeviceCaps(hdc, LOGPIXELSX)
        user32.ReleaseDC(None, hdc)
        if dpi and dpi > 0:
            return dpi / 96.0
    except Exception:
        pass
    return 1.0


def _parse_hex(color: str | None, fallback: tuple[int, int, int] = (37, 99, 235)):
    s = str(color or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) >= 6:
        try:
            return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
        except Exception:
            pass
    return fallback


def _class_wnd_proc(hwnd, msg, wparam, lparam):
    with _PINS_LOCK:
        inst = _PINS.get(hwnd)
    if inst is not None:
        try:
            return inst._wnd_proc(hwnd, msg, wparam, lparam)
        except Exception as e:
            try:
                paths.log(f"贴图窗口过程异常: {e}")
            except Exception:
                pass
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def _ensure_class() -> None:
    global _CLASS_READY, _CLASS_PROC
    with _CLASS_LOCK:
        if _CLASS_READY:
            return
        _CLASS_PROC = WNDPROC(_class_wnd_proc)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = CS_DBLCLKS
        wc.lpfnWndProc = _CLASS_PROC
        wc.cbClsExtra = 0
        wc.cbWndExtra = 0
        wc.hInstance = kernel32.GetModuleHandleW(None)
        wc.hIcon = None
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(IDC_ARROW))
        wc.hbrBackground = None
        wc.lpszMenuName = None
        wc.lpszClassName = CLASS_NAME
        wc.hIconSm = None
        atom = user32.RegisterClassExW(ctypes.byref(wc))
        if not atom and ctypes.get_last_error() != ERROR_CLASS_ALREADY_EXISTS:
            raise ctypes.WinError(ctypes.get_last_error())
        _CLASS_READY = True


def _load_font(size: int):
    for name in ("msyh.ttc", "segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(f"C:/Windows/Fonts/{name}", size)
        except Exception:
            continue
    try:
        return ImageFont.load_default()
    except Exception:
        return None


class NativePin:
    """一个独立的原生置顶贴图窗口。所有窗口操作都在自己的线程里完成。"""

    def __init__(self, image_path: str | Path, args: dict, on_close):
        self.image_path = str(image_path)
        self.args = dict(args or {})
        self._on_close = on_close
        self.title = f"LaputaSnapPin-{uuid.uuid4().hex[:8]}"
        self._hwnd = None
        self._thread: threading.Thread | None = None
        self._closed = threading.Event()

        # 原始图片（RGBA）
        self.src = Image.open(self.image_path).convert("RGBA")
        self.nat_w, self.nat_h = self.src.size

        # 样式参数
        self.opacity = max(0.15, min(1.0, float(self.args.get("opacity") or 100) / 100.0))
        self.always_on_top = bool(self.args.get("alwaysOnTop", True))
        self.show_border = bool(self.args.get("showBorder", True))
        self.show_shadow = bool(self.args.get("showShadow", True))
        self.show_close = bool(self.args.get("showClose", True))
        self.show_size = bool(self.args.get("showSize", False))
        self.border_color = self.args.get("borderColor") or "#2563EB"
        self.margin = 8 if self.show_shadow else 0

        # 初始缩放：宽高按传入逻辑像素 * 屏幕 DPI 缩放换算成物理像素
        self.dpi = _dpi_scale()
        req_w = int(self.args.get("width") or 0)
        if req_w > 0:
            self.zoom = max(0.1, min(6.0, (req_w * self.dpi) / max(1, self.nat_w)))
        else:
            self.zoom = 1.0

        # 窗口位置（物理像素，含阴影边距）
        self.x = int(self.args.get("x") or 120)
        self.y = int(self.args.get("y") or 120)
        self.win_w = 0
        self.win_h = 0
        self.hover = False
        self._moving = False
        self._mouse_tracking = False
        self._cursor_handles = {
            "arrow": user32.LoadCursorW(None, ctypes.c_void_p(IDC_ARROW)),
            "hand": user32.LoadCursorW(None, ctypes.c_void_p(IDC_HAND)),
            "move": user32.LoadCursorW(None, ctypes.c_void_p(IDC_SIZEALL)),
        }

    # ---------- 生命周期 ----------
    @property
    def hwnd(self):
        return self._hwnd

    @property
    def closed(self) -> bool:
        return self._closed.is_set()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="LaputaSnapPin")
        self._thread.start()

    def close(self) -> None:
        hwnd = self._hwnd
        if hwnd:
            try:
                if user32.IsWindow(hwnd):
                    user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass

    def _run(self) -> None:
        hwnd = None
        try:
            _ensure_class()
            # 尺寸先算出来，保证创建时就有合理大小
            self._compute_layout()
            vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
            vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
            vw = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
            vh = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
            wx = max(vx, min(self.x - self.margin, vx + vw - self.win_w))
            wy = max(vy, min(self.y - self.margin, vy + vh - self.win_h))
            self.x, self.y = wx, wy
            ex = WS_EX_LAYERED | WS_EX_TOOLWINDOW | (WS_EX_TOPMOST if self.always_on_top else 0)
            hwnd = user32.CreateWindowExW(
                ex, CLASS_NAME, self.title, WS_POPUP,
                wx, wy, self.win_w, self.win_h,
                None, None, kernel32.GetModuleHandleW(None), None,
            )
            if not hwnd:
                paths.log("贴图窗口创建失败")
                return
            self._hwnd = hwnd
            with _PINS_LOCK:
                _PINS[hwnd] = self
            # 首次提交整张位图（UpdateLayeredWindow 同时完成显示）
            if not self._render():
                paths.log("贴图窗口 UpdateLayeredWindow 失败")
            user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
            if self.always_on_top:
                user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
            msg = wintypes.MSG()
            while True:
                r = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if r <= 0:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as e:
            paths.log(f"贴图窗口线程异常: {e}")
        finally:
            hwnd = self._hwnd
            self._hwnd = None
            if hwnd:
                with _PINS_LOCK:
                    _PINS.pop(hwnd, None)
                try:
                    if user32.IsWindow(hwnd):
                        user32.DestroyWindow(hwnd)
                except Exception:
                    pass
            self._closed.set()
            try:
                if self._on_close:
                    self._on_close(self)
            except Exception:
                pass

    # ---------- 布局与绘制 ----------
    def _content_size(self) -> tuple[int, int]:
        w = max(16, int(round(self.nat_w * self.zoom)))
        h = max(16, int(round(self.nat_h * self.zoom)))
        return w, h

    def _compute_layout(self) -> tuple[int, int]:
        cw, ch = self._content_size()
        self.win_w = cw + self.margin * 2
        self.win_h = ch + self.margin * 2
        return cw, ch

    def _close_center(self, cw: int, ch: int) -> tuple[int, int]:
        return self.margin + cw - 16, self.margin + 16

    def _hit_close(self, x: int, y: int) -> bool:
        if not self.show_close:
            return False
        cw, ch = self._content_size()
        cx, cy = self._close_center(cw, ch)
        dx, dy = x - cx, y - cy
        return dx * dx + dy * dy <= 12 * 12

    def _compose(self) -> Image.Image:
        """把原图、边框、阴影、悬停按钮合成为窗口 RGBA 位图。"""
        cw, ch = self._compute_layout()
        canvas = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))

        # 阴影：整体轮廓模糊后铺在底层
        if self.show_shadow and self.margin > 0:
            sh = Image.new("RGBA", (self.win_w, self.win_h), (0, 0, 0, 0))
            sd = ImageDraw.Draw(sh)
            sd.rounded_rectangle(
                [self.margin - 1, self.margin - 1 + 2,
                 self.margin + cw + 1, self.margin + ch + 1 + 2],
                radius=4, fill=(0, 0, 0, 110),
            )
            sh = sh.filter(ImageFilter.GaussianBlur(3.2))
            canvas.alpha_composite(sh)

        # 图片本体
        if (cw, ch) != (self.nat_w, self.nat_h):
            img = self.src.resize((cw, ch), Image.LANCZOS)
        else:
            img = self.src
        canvas.alpha_composite(img, (self.margin, self.margin))

        draw = ImageDraw.Draw(canvas)
        if self.show_border:
            r, g, b = _parse_hex(self.border_color)
            draw.rounded_rectangle(
                [self.margin, self.margin, self.margin + cw - 1, self.margin + ch - 1],
                radius=3, outline=(r, g, b, 255), width=2,
            )

        if self.hover:
            if self.show_close:
                cx, cy = self._close_center(cw, ch)
                draw.ellipse([cx - 11, cy - 11, cx + 11, cy + 11],
                             fill=(15, 23, 42, 210))
                draw.line([cx - 4, cy - 4, cx + 4, cy + 4], fill=(241, 245, 249, 255), width=2)
                draw.line([cx + 4, cy - 4, cx - 4, cy + 4], fill=(241, 245, 249, 255), width=2)
            if self.show_size:
                text = f"{cw} × {ch} px"
                font = _load_font(12)
                try:
                    box = draw.textbbox((0, 0), text, font=font)
                    tw, th = box[2] - box[0], box[3] - box[1]
                except Exception:
                    tw, th = len(text) * 7, 14
                bx = self.margin + 6
                by = self.margin + ch - th - 14
                draw.rounded_rectangle([bx, by, bx + tw + 12, by + th + 10],
                                       radius=4, fill=(15, 23, 42, 200))
                draw.text((bx + 6, by + 4), text, fill=(226, 232, 240, 255), font=font)
        return canvas

    def _render(self) -> bool:
        """把当前画面一次性提交到分层窗口；窗口位置/尺寸随位图一起更新。"""
        hwnd = self._hwnd
        if not hwnd:
            return False
        try:
            canvas = self._compose()
            w, h = canvas.size
            # PIL RGBA -> 预乘 alpha 的 BGRA（UpdateLayeredWindow / AC_SRC_ALPHA 要求）
            r, g, b, a = canvas.split()
            rp = ImageChops.multiply(r, a)
            gp = ImageChops.multiply(g, a)
            bp = ImageChops.multiply(b, a)
            raw = Image.merge("RGBA", (bp, gp, rp, a)).tobytes()
            self.win_w, self.win_h = w, h

            hdc_screen = user32.GetDC(None)
            mem_dc = gdi32.CreateCompatibleDC(hdc_screen)
            bmi = BITMAPINFOHEADER()
            bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.biWidth = w
            bmi.biHeight = -h  # top-down
            bmi.biPlanes = 1
            bmi.biBitCount = 32
            bmi.biCompression = 0  # BI_RGB
            bits = ctypes.c_void_p()
            hbmp = gdi32.CreateDIBSection(
                hdc_screen, ctypes.byref(bmi), DIB_RGB_COLORS,
                ctypes.byref(bits), None, 0,
            )
            if not mem_dc or not hbmp or not bits.value:
                if hbmp:
                    gdi32.DeleteObject(hbmp)
                if mem_dc:
                    gdi32.DeleteDC(mem_dc)
                user32.ReleaseDC(None, hdc_screen)
                return False
            old = gdi32.SelectObject(mem_dc, hbmp)
            ctypes.memmove(bits, raw, len(raw))

            dst = POINT(int(self.x), int(self.y))
            size = SIZE(w, h)
            src_pt = POINT(0, 0)
            blend = BLENDFUNCTION(AC_SRC_OVER, 0, int(round(self.opacity * 255)), AC_SRC_ALPHA)
            ok = user32.UpdateLayeredWindow(
                hwnd, hdc_screen, ctypes.byref(dst), ctypes.byref(size),
                mem_dc, ctypes.byref(src_pt), 0, ctypes.byref(blend), ULW_ALPHA,
            )
            gdi32.SelectObject(mem_dc, old)
            gdi32.DeleteObject(hbmp)
            gdi32.DeleteDC(mem_dc)
            user32.ReleaseDC(None, hdc_screen)
            return bool(ok)
        except Exception as e:
            paths.log(f"贴图渲染异常: {e}")
            return False

    def _set_zoom(self, new_zoom: float) -> None:
        """以窗口中心为锚点缩放并重新提交位图。"""
        new_zoom = max(0.1, min(6.0, new_zoom))
        old_cx = self.x + self.win_w / 2
        old_cy = self.y + self.win_h / 2
        self.zoom = new_zoom
        self._compute_layout()
        self.x = int(round(old_cx - self.win_w / 2))
        self.y = int(round(old_cy - self.win_h / 2))
        self._render()

    def _set_hover(self, hover: bool) -> None:
        if hover == self.hover:
            return
        self.hover = hover
        # 系统移动循环进行中不重新提交位图，等松开鼠标后统一校正一次，避免停顿瞬间闪一下
        if self._moving:
            return
        self._render()

    # ---------- 窗口消息 ----------
    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        if msg == WM_ERASEBKGND:
            return 1
        if msg == WM_PAINT:
            # 分层窗口由 UpdateLayeredWindow 提交画面，这里只需验证更新区域
            ps = PAINTSTRUCT()
            hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
            if hdc:
                user32.EndPaint(hwnd, ctypes.byref(ps))
            return 0
        if msg == WM_MOUSEACTIVATE:
            return MA_NOACTIVATE
        if msg == WM_MOUSEMOVE:
            x, y = _xy(lparam)
            if not self._mouse_tracking:
                self._mouse_tracking = True
                tme = TRACKMOUSEEVENT()
                tme.cbSize = ctypes.sizeof(TRACKMOUSEEVENT)
                tme.dwFlags = TME_LEAVE
                tme.hwndTrack = hwnd
                user32.TrackMouseEvent(ctypes.byref(tme))
            self._set_hover(True)
            return 0
        if msg == WM_MOUSELEAVE:
            self._mouse_tracking = False
            self._set_hover(False)
            return 0
        if msg == WM_SETCURSOR:
            if (lparam & 0xFFFF) == HTCLIENT:
                pt = POINT()
                user32.GetCursorPos(ctypes.byref(pt))
                user32.ScreenToClient(hwnd, ctypes.byref(pt))
                name = "hand" if self._hit_close(pt.x, pt.y) else "move"
                user32.SetCursor(self._cursor_handles.get(name))
                return 1
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
        if msg == WM_LBUTTONDOWN:
            x, y = _xy(lparam)
            if self._hit_close(x, y):
                self.close()
                return 0
            # 交给系统原生移动循环：窗口与像素整体移动，不漂移不闪屏
            self._moving = True
            try:
                user32.ReleaseCapture()
                pt = POINT()
                user32.GetCursorPos(ctypes.byref(pt))
                lp = ((pt.y & 0xFFFF) << 16) | (pt.x & 0xFFFF)
                user32.SendMessageW(hwnd, WM_NCLBUTTONDOWN, HTCAPTION, lp)
            except Exception as e:
                paths.log(f"贴图拖动异常: {e}")
            finally:
                self._moving = False
                # 同步移动后的真实位置；若悬停态在移动期间变化过，这里一次性重新提交
                r = wintypes.RECT()
                try:
                    if user32.GetWindowRect(hwnd, ctypes.byref(r)):
                        self.x, self.y = r.left, r.top
                except Exception:
                    pass
                try:
                    self._render()
                except Exception as e:
                    paths.log(f"贴图拖动结束重绘异常: {e}")
            return 0
        if msg == WM_LBUTTONDBLCLK:
            self._set_zoom(1.0)
            return 0
        if msg == WM_RBUTTONUP:
            self.close()
            return 0
        if msg == WM_MOUSEWHEEL:
            delta = ctypes.c_short((wparam >> 16) & 0xFFFF).value
            if delta:
                factor = 1.1 if delta > 0 else 1 / 1.1
                self._set_zoom(self.zoom * factor)
            return 0
        if msg == WM_CLOSE:
            user32.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
