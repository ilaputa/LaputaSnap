"""Windows 桌面区域选区层（微信截图 / QQ 截图同款交互）。

F1 / 托盘「区域截图」触发后：
  1. 不显示主窗口；
  2. 立即抓取一帧整屏画面并冻结在无边框全屏顶层窗口里；
  3. 窗口内直接绘制冻结画面，鼠标十字准星；
  4. 直接在桌面上任意位置拖拽框选，实时显示尺寸；
  5. 松手后用「同一张冻结画面」裁剪出选区交给标注编辑器——所见即所得，
     绝不会因为桌面动画/刷新出现「选到的和看到的不是同一帧」。

生命周期要求（历史 bug 修复重点）：
  - start() 成功即视为 active，直到回调结束才释放，避免 0.1s 内重复按 F1 生成两个选区层；
  - cancel() 随时有效：即使窗口还没创建，也会通过取消标记在下一个检查点退出；
  - 每次会话只回调一次，窗口销毁、消息循环退出、状态清理都在单一路径完成。
"""
from __future__ import annotations

import base64
import ctypes
import io
import threading
import time
from ctypes import wintypes
from typing import Any, Callable

from . import i18n, paths

# 与 pin_window.py 一样使用私有 DLL 实例，避免 argtypes 在模块间互相覆盖。
user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# ---------- Win32 常量 ----------
WS_POPUP = 0x80000000

WM_DESTROY = 0x0002
WM_PAINT = 0x000F
WM_ERASEBKGND = 0x0014
WM_SETCURSOR = 0x0020
WM_KEYDOWN = 0x0100
WM_TIMER = 0x0113
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204

VK_ESCAPE = 0x1B
VK_RBUTTON = 0x02
IDC_CROSS = 32515
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
LWA_COLORKEY = 0x00000001
LWA_ALPHA = 0x00000002
GA_ROOT = 2
DWMWA_CLOAKED = 14
SW_SHOWNOACTIVATE = 4
AC_SRC_OVER = 0
AC_SRC_ALPHA = 1
DIM_ALPHA = 156  # 选区/窗口外的压暗程度（0-255，越大越暗；约 61%，与编辑器遮罩保持一致）
DIM_ALPHA_BEFORE = 128
# 编辑器（框选松手后）压暗遮罩：需与选区内 DIM_ALPHA 保持一致，切换时不跳亮度
EDITOR_DIM_CSS = "rgba(0,0,0,0.61)"
DWMWA_EXTENDED_FRAME_BOUNDS = 9
CWP_SKIPINVISIBLE = 0x0001
CWP_SKIPDISABLED = 0x0002
CWP_SKIPTRANSPARENT = 0x0004
MONITOR_DEFAULTTONEAREST = 2
VK_SHIFT = 0x10
VK_C = 0x43
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
# 取色放大镜（按 F1 后、尚未拖拽时跟随鼠标）
LOUPE_ZOOM = 5
LOUPE_W = 200
LOUPE_H = 140
LOUPE_SRC_W = LOUPE_W // LOUPE_ZOOM   # 40
LOUPE_SRC_H = LOUPE_H // LOUPE_ZOOM   # 28
LOUPE_INFO_H = 110
LOUPE_GAP = 12                        # 面板距光标的对角偏移（右下 45° 方向靠近鼠标）
LOUPE_PAD = 3                         # 预览图外圈深色描边
LOUPE_BG = 0x001C1C1C                 # #1C1C1C 深色面板底
LOUPE_BORDER = 0x005A5A5A             # 面板外框
LOUPE_CROSS = 0x00D96F2E              # #2E6FD9 十字线蓝（保留常量，当前不再画大十字）
LOUPE_TEXT = 0x00F2F2F2
LOUPE_SUB = 0x00B0B0B0
PS_SOLID = 0
NULL_BRUSH = 5
DEFAULT_GUI_FONT = 17
SW_SHOW = 5
HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
DIB_RGB_COLORS = 0
SRCCOPY = 0x00CC0020
ERROR_CLASS_ALREADY_EXISTS = 1410

SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

# COLORREF = 0x00BBGGRR
ACCENT = 0x00FF7A00        # #007AFF 蓝色
WHITE = 0x00FFFFFF
BADGE_BG = 0x00202020      # 深色尺寸标签底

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


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [
        ("hdc", wintypes.HDC),
        ("fErase", wintypes.BOOL),
        ("rcPaint", wintypes.RECT),
        ("fRestore", wintypes.BOOL),
        ("fIncUpdate", wintypes.BOOL),
        ("rgbReserved", ctypes.c_byte * 32),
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


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", wintypes.DWORD * 3),
    ]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


# ---------- 函数签名（64 位句柄必须显式声明） ----------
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
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.SetFocus.argtypes = [wintypes.HWND]
user32.SetFocus.restype = wintypes.HWND
user32.InvalidateRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT), wintypes.BOOL]
user32.InvalidateRect.restype = wintypes.BOOL
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetClientRect.restype = wintypes.BOOL
user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.BeginPaint.restype = wintypes.HDC
user32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.EndPaint.restype = wintypes.BOOL
user32.FillRect.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.HBRUSH]
user32.FillRect.restype = ctypes.c_int
user32.SetCapture.argtypes = [wintypes.HWND]
user32.SetCapture.restype = wintypes.HWND
user32.ReleaseCapture.restype = wintypes.BOOL
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = wintypes.LPARAM
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = wintypes.LPARAM
user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
user32.LoadCursorW.restype = ctypes.c_void_p
user32.SetCursor.argtypes = [ctypes.c_void_p]
user32.SetCursor.restype = ctypes.c_void_p
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL

gdi32.CreateSolidBrush.argtypes = [wintypes.COLORREF]
gdi32.CreateSolidBrush.restype = wintypes.HBRUSH
gdi32.CreatePen.argtypes = [ctypes.c_int, ctypes.c_int, wintypes.COLORREF]
gdi32.CreatePen.restype = wintypes.HPEN
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.GetStockObject.argtypes = [ctypes.c_int]
gdi32.GetStockObject.restype = wintypes.HGDIOBJ
gdi32.Rectangle.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
gdi32.Rectangle.restype = ctypes.c_int
gdi32.SetBkMode.argtypes = [wintypes.HDC, ctypes.c_int]
gdi32.SetBkMode.restype = ctypes.c_int
gdi32.SetTextColor.argtypes = [wintypes.HDC, wintypes.COLORREF]
gdi32.SetTextColor.restype = wintypes.COLORREF
gdi32.TextOutW.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.LPCWSTR, ctypes.c_int]
gdi32.TextOutW.restype = ctypes.c_int
gdi32.StretchDIBits.argtypes = [
    wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_void_p, ctypes.POINTER(BITMAPINFO), wintypes.UINT, wintypes.DWORD,
]
gdi32.StretchDIBits.restype = ctypes.c_int
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.BitBlt.argtypes = [
    wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD,
]
gdi32.BitBlt.restype = wintypes.BOOL
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL

kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE

# ---- 窗口识别 / 压暗所需的补充函数签名 ----
user32.UpdateWindow.argtypes = [wintypes.HWND]
user32.UpdateWindow.restype = wintypes.BOOL
# 合并重绘请求用的定时器：鼠标移动 / UIA 识别变化时最多 ~60fps 触发一次 WM_PAINT
user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
user32.SetTimer.restype = ctypes.c_size_t
user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
user32.KillTimer.restype = wintypes.BOOL
PAINT_TIMER_ID = 7788
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.EnumChildWindows.argtypes = [wintypes.HWND, WNDENUMPROC, wintypes.LPARAM]
user32.EnumChildWindows.restype = wintypes.BOOL
user32.GetLayeredWindowAttributes.argtypes = [
    wintypes.HWND, ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(ctypes.c_ubyte), ctypes.POINTER(wintypes.DWORD),
]
user32.GetLayeredWindowAttributes.restype = wintypes.BOOL
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int

user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.ChildWindowFromPointEx.argtypes = [wintypes.HWND, wintypes.POINT, wintypes.UINT]
user32.ChildWindowFromPointEx.restype = wintypes.HWND
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.ClientToScreen.restype = wintypes.BOOL
user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.MonitorFromPoint.restype = wintypes.HANDLE
user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
user32.GetMonitorInfoW.restype = wintypes.BOOL
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.restype = wintypes.BOOL
user32.CloseClipboard.restype = wintypes.BOOL
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.restype = wintypes.HGLOBAL

gdi32.StretchBlt.argtypes = [
    wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.DWORD,
]
gdi32.StretchBlt.restype = wintypes.BOOL
gdi32.SetStretchBltMode.argtypes = [wintypes.HDC, ctypes.c_int]
gdi32.SetStretchBltMode.restype = ctypes.c_int
gdi32.MoveToEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
gdi32.MoveToEx.restype = wintypes.BOOL
gdi32.LineTo.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.LineTo.restype = wintypes.BOOL
gdi32.GetTextExtentPoint32W.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.SIZE)]
gdi32.GetTextExtentPoint32W.restype = wintypes.BOOL
gdi32.CreateFontW.argtypes = [
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
    wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR,
]
gdi32.CreateFontW.restype = wintypes.HFONT

gdi32.CreateDIBSection.argtypes = [
    wintypes.HDC, ctypes.POINTER(BITMAPINFO), wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP

try:
    _dwm = ctypes.windll.dwmapi
    _dwm.DwmGetWindowAttribute.argtypes = [
        wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
    ]
    _dwm.DwmGetWindowAttribute.restype = ctypes.c_long
except Exception:
    _dwm = None

try:
    # 同样用私有实例，别把 argtypes 挂到进程共享的 ctypes.windll.gdi32 上
    _msimg32 = ctypes.WinDLL("msimg32", use_last_error=True)
    _AlphaBlend = _msimg32.AlphaBlend
except Exception:
    try:
        _AlphaBlend = gdi32.AlphaBlend
    except Exception:
        _AlphaBlend = None
if _AlphaBlend is not None:
    _AlphaBlend.argtypes = [
        wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        BLENDFUNCTION,
    ]
    _AlphaBlend.restype = wintypes.BOOL


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def _lo_word(value: int) -> int:
    return ctypes.c_short(value & 0xFFFF).value


def _xy(lparam: int) -> tuple[int, int]:
    return _lo_word(lparam), _lo_word(lparam >> 16)


def enable_dpi_awareness() -> None:
    """让 Win32 坐标与 mss 的物理像素截图坐标一致。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def virtual_screen() -> tuple[int, int, int, int]:
    return (
        user32.GetSystemMetrics(SM_XVIRTUALSCREEN),
        user32.GetSystemMetrics(SM_YVIRTUALSCREEN),
        user32.GetSystemMetrics(SM_CXVIRTUALSCREEN),
        user32.GetSystemMetrics(SM_CYVIRTUALSCREEN),
    )


_SKIP_WINDOW_CLASSES = {
    "Progman", "WorkerW", "LaputaSnapRegionOverlay",
    # Windows 自带的后台/输入宿主窗口：不是用户看到的界面，却常常"可见"地挂在最上层
    "Windows.UI.Core.CoreWindow", "ForegroundStaging", "MultitaskingViewFrame",
    "XamlExplorerHostIslandWindow", "EdgeUiInputTopWndClass",
    "DummyDWMListenerWindow", "ThumbnailDeviceHelperWnd", "Internet Explorer_Hidden",
}
# 子控件里这些是绘制管道/输入法/滚动条等辅助窗口，不是可截取的区域
_SKIP_CHILD_CLASSES = {
    "Intermediate D3D Window", "MSCTFIME UI", "IME", "CicMarshalWndClass",
    "tooltips_class32", "ScrollBar", "Base_PowerMessageWindow",
}
_UIA_WINDOW_CLASSES = ("Chrome_WidgetWin", "MozillaWindowClass", "ApplicationFrameWindow")


def _get_class(hwnd) -> str:
    try:
        buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, buf, 128)
        return buf.value
    except Exception:
        return ""


def _get_title(hwnd) -> str:
    try:
        buf = ctypes.create_unicode_buffer(128)
        user32.GetWindowTextW(hwnd, buf, 128)
        return buf.value
    except Exception:
        return ""


def _is_cloaked(hwnd) -> bool:
    """UWP 后台/虚拟桌面窗口处于 cloaked 状态，虽然 visible 但实际看不到。"""
    if _dwm is None:
        return False
    try:
        flags = wintypes.DWORD(0)
        hr = _dwm.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED,
                                        ctypes.byref(flags), ctypes.sizeof(flags))
        return hr == 0 and flags.value != 0
    except Exception:
        return False


def _ghost_window(hwnd, my_pid: int = -1) -> bool:
    """判断窗口是否是「不该被智能识别」的幽灵/辅助窗口：
    不可见、最小化、本程序自己的窗口、工具/鼠标穿透/不激活浮窗、
    半透明或色键分层窗口（各种悬浮球/状态条）、被 DWM cloak 的后台窗口、
    以及无标题的 UWP 外壳宿主。"""
    try:
        if not hwnd or not user32.IsWindow(hwnd):
            return True
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == my_pid:
            return True
        cls = _get_class(hwnd)
        if cls in _SKIP_WINDOW_CLASSES:
            return True
        ex = int(user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE))
        if ex & (WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE):
            return True
        if ex & WS_EX_LAYERED:
            cr = wintypes.DWORD(0)
            alpha = ctypes.c_ubyte(255)
            fl = wintypes.DWORD(0)
            if user32.GetLayeredWindowAttributes(
                    hwnd, ctypes.byref(cr), ctypes.byref(alpha), ctypes.byref(fl)):
                if fl.value & LWA_COLORKEY:
                    return True
                if (fl.value & LWA_ALPHA) and alpha.value < 250:
                    return True
        if _is_cloaked(hwnd):
            return True
        if cls == "ApplicationFrameWindow" and not _get_title(hwnd).strip():
            return True
        return False
    except Exception:
        return True


def _window_bounds(hwnd, use_dwm: bool = True):
    """窗口真实可见边界：优先 DWM 扩展边框（去掉 Win10/11 看不见的透明阴影），失败回退 GetWindowRect。"""
    r = wintypes.RECT()
    if use_dwm and _dwm is not None:
        try:
            hr = _dwm.DwmGetWindowAttribute(
                hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(r), ctypes.sizeof(r))
            if hr == 0 and r.right > r.left and r.bottom > r.top:
                return r
        except Exception:
            pass
    if user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return r
    return None


def _monitor_rect(screen_x: int, screen_y: int):
    try:
        hmon = user32.MonitorFromPoint(wintypes.POINT(screen_x, screen_y), MONITOR_DEFAULTTONEAREST)
        if hmon:
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                return mi.rcMonitor
    except Exception:
        pass
    return None


def _child_rect_at(hwnd, top_tuple, screen_x: int, screen_y: int):
    """在顶层窗口内找光标下最贴切的子控件/内容区域。
    用 EnumChildWindows 枚举全部后代并挑「仍然明显小于整窗」的最小者，
    这样 Chromium/Edge 的 D3D 中间层、整窗容器会被跳过，能落到网页内容区、
    资源管理器文件列表这类真正有意义的区域。"""
    best = None
    best_area = None
    l, t, r, b = top_tuple
    top_w, top_h = max(1, r - l), max(1, b - t)
    top_area = top_w * top_h

    def _cb(ch, _lparam):
        nonlocal best, best_area
        try:
            if not user32.IsWindowVisible(ch) or user32.IsIconic(ch):
                return True
            ex = int(user32.GetWindowLongPtrW(ch, GWL_EXSTYLE))
            if ex & (WS_EX_TRANSPARENT | WS_EX_NOACTIVATE):
                return True
            if ex & WS_EX_LAYERED:
                cr = wintypes.DWORD(0)
                alpha = ctypes.c_ubyte(255)
                fl = wintypes.DWORD(0)
                if user32.GetLayeredWindowAttributes(
                        ch, ctypes.byref(cr), ctypes.byref(alpha), ctypes.byref(fl)):
                    if (fl.value & LWA_COLORKEY) or ((fl.value & LWA_ALPHA) and alpha.value < 200):
                        return True
            if _get_class(ch) in _SKIP_CHILD_CLASSES:
                return True
            rc = _window_bounds(ch, use_dwm=False)
            if rc is None:
                return True
            w, h = rc.right - rc.left, rc.bottom - rc.top
            if w < 48 or h < 36:
                return True
            if not (rc.left <= screen_x < rc.right and rc.top <= screen_y < rc.bottom):
                return True
            area = w * h
            # 与整窗几乎等大的只是布局容器，不当作可截取区域
            if area > top_area * 0.96:
                return True
            if best_area is None or area < best_area:
                best_area = area
                best = (rc.left, rc.top, rc.right, rc.bottom)
        except Exception:
            pass
        return True

    try:
        user32.EnumChildWindows(hwnd, WNDENUMPROC(_cb), 0)
    except Exception:
        pass
    return best


def _enum_top_window_at(sx: int, sy: int, my_pid: int):
    """回退路径：按 z-order 枚举顶层窗口，取光标下第一个真实可见窗口。"""
    found: list[tuple[Any, Any]] = []

    def _cb(hwnd, _lparam):
        try:
            if _ghost_window(hwnd, my_pid):
                return True
            r = _window_bounds(hwnd)
            if r is None:
                return True
            if r.right - r.left < 8 or r.bottom - r.top < 8:
                return True
            if not (r.left <= sx < r.right and r.top <= sy < r.bottom):
                return True
            found.append((hwnd, r))
            return False
        except Exception:
            pass
        return True

    try:
        user32.EnumWindows(WNDENUMPROC(_cb), 0)
    except Exception:
        pass
    return found[0] if found else (None, None)


def _top_window_at(st: "_State", screen_x: int, screen_y: int):
    """返回光标处真正可见的顶层窗口 (hwnd, rect)，按 z-order 枚举 + 幽灵窗口过滤。

    注意：这里绝不能为了做命中测试而临时给选区层加/去 WS_EX_TRANSPARENT。
    SetWindowLongPtrW 改扩展样式会触发 DWM 重新合成该窗口，鼠标每移动 2px 就
    改两次样式，窗口会闪出一帧未压暗的画面——这正是「网页上移动鼠标识别区域闪屏」
    的根因。枚举路径同样会过滤本进程窗口、cloaked 窗口、透明/工具浮窗，
    结果与系统命中测试一致，但完全不触碰窗口样式。
    """
    try:
        my_pid = int(kernel32.GetCurrentProcessId())
    except Exception:
        my_pid = -1
    hwnd, r = _enum_top_window_at(screen_x, screen_y, my_pid)
    if hwnd is not None and r is not None and r.right > r.left and r.bottom > r.top:
        return hwnd, (r.left, r.top, r.right, r.bottom)
    return None, None


def _window_rect_at(st: "_State", screen_x: int, screen_y: int):
    """返回光标下最贴切的识别矩形（换算成选区层局部坐标）：
    顶层窗口优先用系统命中测试，再向下取真正有意义的子控件/内容区；
    桌面上（无窗口）则识别光标所在显示器。"""
    hwnd, top = _top_window_at(st, screen_x, screen_y)
    st.top_hwnd = hwnd
    st.top_rect = top
    if hwnd is not None and top is not None:
        child = _child_rect_at(hwnd, top, screen_x, screen_y)
        target = child if child is not None else top
        x1 = max(0, target[0] - st.origin_x)
        y1 = max(0, target[1] - st.origin_y)
        x2 = min(st.vw, target[2] - st.origin_x)
        y2 = min(st.vh, target[3] - st.origin_y)
        if x2 - x1 >= 8 and y2 - y1 >= 8:
            return (x1, y1, x2, y2)
    # 桌面上没有普通窗口：识别光标所在的显示器（整屏）
    st.top_hwnd = None
    st.top_rect = None
    m = _monitor_rect(screen_x, screen_y)
    if m is not None:
        x1 = max(0, m.left - st.origin_x)
        y1 = max(0, m.top - st.origin_y)
        x2 = min(st.vw, m.right - st.origin_x)
        y2 = min(st.vh, m.bottom - st.origin_y)
        if x2 - x1 >= 8 and y2 - y1 >= 8:
            return (x1, y1, x2, y2)
    return None


def _rect_area(r) -> int:
    return max(0, r[2] - r[0]) * max(0, r[3] - r[1])


def _hex_to_colorref(hex_color: str | None, default: int = ACCENT) -> int:
    """#RRGGBB -> Win32 COLORREF(0x00BBGGRR)，随主题强调色联动 F1 选区框。"""
    if not hex_color:
        return default
    s = str(hex_color).strip().lstrip("#")
    if len(s) != 6:
        return default
    try:
        r, g, b = int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        return default
    return (b << 16) | (g << 8) | r


def _rect_close(a, b, tol: int = 6) -> bool:
    """两个识别矩形是否可视为同一个（边界容差）。

    鼠标在两个相邻窗口/网页元素的分界线附近移动时，WindowFromPoint / UIA
    会在两者之间来回跳；逐像素比较会导致压暗区域整屏反复切换，看起来就是闪屏。
    """
    if a is None or b is None:
        return a is b
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def _eff_hover(st: "_State"):
    """当前应高亮的区域：UIA 识别出的界面元素优先于窗口/子控件级区域
    （前提是它确实更小，且仍包含当前光标、位于基础区域之内）。"""
    base = st.hover_rect
    u = st.uia_rect
    if u is None:
        return base
    if st.cursor is not None:
        cx, cy = st.cursor
        if not (u[0] <= cx < u[2] and u[1] <= cy < u[3]):
            return base
    if base is None:
        return u
    # 必须落在基础识别区域之内（允许 2px 误差）
    if u[0] < base[0] - 2 or u[1] < base[1] - 2 or u[2] > base[2] + 2 or u[3] > base[3] + 2:
        return base
    return u if _rect_area(u) < _rect_area(base) else base


def _uia_window_kind(cls: str) -> bool:
    """只对浏览器/Electron/UWP 这类自绘界面窗口使用 UIA 细化（网页内容块识别）。"""
    return cls.startswith(_UIA_WINDOW_CLASSES[0]) or cls in _UIA_WINDOW_CLASSES[1:]


class _UiaClient:
    """极轻量的只读 UI Automation 客户端（纯 ctypes COM，无第三方依赖）。

    用途：浏览器/Electron 的网页内容不是 Win32 子窗口，光靠窗口层级只能识别到
    整个内容区；通过 UIA 枚举窗口内所有界面元素的屏幕矩形，就能在网页里定位到
    具体的块/卡片/按钮/图片，实现「鼠标指到哪块就锁定哪块」。"""

    _CLSID = "FF48DBA4-60EF-4201-AA87-54103EEF594E"   # CUIAutomation
    _IID = "30CBE57D-D9D0-452A-AB13-7AC5AC4825EE"     # IUIAutomation
    _UIA_RECT_IDX = 43                                  # IUIAutomationElement::get_CurrentBoundingRectangle

    def __init__(self) -> None:
        import uuid

        class GUID(ctypes.Structure):
            _fields_ = [("d1", ctypes.c_uint32), ("d2", ctypes.c_uint16),
                        ("d3", ctypes.c_uint16), ("d4", ctypes.c_ubyte * 8)]

        def _g(s: str):
            u = uuid.UUID(s)
            g = GUID()
            g.d1 = u.time_low
            g.d2 = u.time_mid
            g.d3 = u.time_hi_version
            g.d4 = (ctypes.c_ubyte * 8)(*u.bytes[8:])
            return g

        ole32 = ctypes.windll.ole32
        ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        ole32.CoInitializeEx.restype = ctypes.c_long
        ole32.CoCreateInstance.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
        ]
        ole32.CoCreateInstance.restype = ctypes.c_long
        ole32.CoInitializeEx(None, 0)  # COINIT_MULTITHREADED
        self._ole32 = ole32
        p = ctypes.c_void_p()
        clsid = _g(self._CLSID)
        iid = _g(self._IID)
        hr = ole32.CoCreateInstance(ctypes.byref(clsid), None, 1,
                                    ctypes.byref(iid), ctypes.byref(p))
        if hr != 0 or not p.value:
            raise OSError(f"UIAutomation CoCreateInstance 失败: {hr & 0xFFFFFFFF:#x}")
        self._p = p
        self._true_cond = ctypes.c_void_p()
        hr = self._vfn(p, 21, ctypes.c_long, ctypes.c_void_p,
                       ctypes.POINTER(ctypes.c_void_p))(p, ctypes.byref(self._true_cond))
        if hr != 0 or not self._true_cond.value:
            raise OSError("CreateTrueCondition 失败")
        self._from_handle = self._vfn(
            p, 6, ctypes.c_long, ctypes.c_void_p, wintypes.HWND,
            ctypes.POINTER(ctypes.c_void_p))

    @staticmethod
    def _vfn(ptr, idx: int, restype, *argtypes):
        vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0]
        fn = ctypes.cast(vtbl, ctypes.POINTER(ctypes.c_void_p))[idx]
        return ctypes.WINFUNCTYPE(restype, *argtypes)(fn)

    def descendant_rects(self, hwnd, top_tuple, budget_s: float = 0.65,
                         max_n: int = 3500):
        """返回 hwnd 窗口内所有后代元素的屏幕矩形列表（在窗口内且小于窗口的），
        失败返回 None。"""
        root = ctypes.c_void_p()
        if self._from_handle(self._p, hwnd, ctypes.byref(root)) != 0 or not root.value:
            return None
        try:
            find_all = self._vfn(
                root, 6, ctypes.c_long, ctypes.c_void_p, ctypes.c_int,
                ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
            col = ctypes.c_void_p()
            hr = find_all(root, 4, self._true_cond, ctypes.byref(col))  # 4 = Descendants
            if hr != 0 or not col.value:
                return None
            try:
                length = ctypes.c_int(0)
                self._vfn(col, 3, ctypes.c_long, ctypes.c_void_p,
                          ctypes.POINTER(ctypes.c_int))(col, ctypes.byref(length))
                n = min(length.value, max_n)
                get_el = self._vfn(col, 4, ctypes.c_long, ctypes.c_void_p,
                                   ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))
                get_rect = None
                t0 = time.time()
                out: list[tuple[int, int, int, int]] = []
                l, t, r, b = top_tuple
                skip_area = (r - l) * (b - t) * 0.94
                for i in range(n):
                    if time.time() - t0 > budget_s:
                        break
                    el = ctypes.c_void_p()
                    if get_el(col, i, ctypes.byref(el)) != 0 or not el.value:
                        continue
                    try:
                        if get_rect is None:
                            get_rect = self._vfn(
                                el, self._UIA_RECT_IDX, ctypes.c_long, ctypes.c_void_p,
                                ctypes.POINTER(wintypes.RECT))
                        rc = wintypes.RECT()
                        if get_rect(el, ctypes.byref(rc)) != 0:
                            continue
                        if rc.right - rc.left < 24 or rc.bottom - rc.top < 18:
                            continue
                        if (rc.left < l - 2 or rc.top < t - 2 or
                                rc.right > r + 2 or rc.bottom > b + 2):
                            continue
                        if (rc.right - rc.left) * (rc.bottom - rc.top) >= skip_area:
                            continue
                        out.append((rc.left, rc.top, rc.right, rc.bottom))
                    finally:
                        self._vfn(el, 2, ctypes.c_ulong, ctypes.c_void_p)(el)
                return out
            finally:
                self._vfn(col, 2, ctypes.c_ulong, ctypes.c_void_p)(col)
        finally:
            self._vfn(root, 2, ctypes.c_ulong, ctypes.c_void_p)(root)


def _set_clipboard_text(text: str) -> bool:
    """把取色值写入系统剪贴板（放大镜里按 C 复制）。"""
    try:
        data = (text + "\0").encode("utf-16-le")
        opened = False
        for _ in range(12):
            if user32.OpenClipboard(None):
                opened = True
                break
            time.sleep(0.01)
        if not opened:
            return False
        try:
            user32.EmptyClipboard()
            h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
            if not h:
                return False
            p = kernel32.GlobalLock(h)
            if not p:
                kernel32.GlobalFree(h)
                return False
            ctypes.memmove(p, data, len(data))
            kernel32.GlobalUnlock(h)
            if not user32.SetClipboardData(CF_UNICODETEXT, h):
                kernel32.GlobalFree(h)
                return False
            return True
        finally:
            user32.CloseClipboard()
    except Exception:
        return False


def _grab_virtual_frame():
    """冻结当前整屏，返回 (PIL.Image, BGRA bytes)；失败返回 (None, None)。

    mss 抓出来的 raw.bgra 已经是 StretchDIBits 需要的 top-down BGRA，
    直接复用可省掉一次 1920x1080 的 RGB→BGRA 通道合并，缩短按 F1 到出框的时间。
    """
    try:
        import mss
        from PIL import Image
        with mss.mss() as sct:
            raw = sct.grab(sct.monitors[0])
            return (Image.frombytes("RGB", (raw.width, raw.height), raw.rgb),
                    raw.bgra)
    except Exception:
        return None, None


def _img_to_bgrx(img) -> bytes:
    """PIL RGB -> BGRA(预乘无) 字节，供 StretchDIBits 直接绘制。"""
    from PIL import Image
    r, g, b = img.split()
    return Image.merge("RGBA", (b, g, r, Image.new("L", img.size, 255))).tobytes()


def _img_to_png_b64(img) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


_CLASS_LOCK = threading.Lock()
_CLASSES_READY = False
_CLASS_NAME = "LaputaSnapRegionOverlay"
# 当前活动的选区会话；窗口类回调是模块级常驻函数，再分发到实例。
# （不能把实例方法的 WNDPROC 注册给窗口类：实例被回收后回调指针失效，
#   后续 F1 创建的选区窗口就会收不到消息 / 无法取消。）
_ACTIVE: "RegionOverlay | None" = None


def _class_wnd_proc(hwnd, msg, wparam, lparam):
    inst = _ACTIVE
    if inst is not None:
        try:
            return inst._wnd_proc(hwnd, msg, wparam, lparam)
        except Exception as e:
            try:
                paths.log(f"选区窗口过程异常: {e}")
            except Exception:
                pass
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


_CLASS_PROC = WNDPROC(_class_wnd_proc)  # 模块级持有，永不释放


def _register_class(proc: Any, hinstance: Any, cursor: Any) -> None:
    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
    wc.style = 0
    wc.lpfnWndProc = proc
    wc.cbClsExtra = 0
    wc.cbWndExtra = 0
    wc.hInstance = hinstance
    wc.hIcon = None
    wc.hCursor = cursor
    wc.hbrBackground = None
    wc.lpszMenuName = None
    wc.lpszClassName = _CLASS_NAME
    wc.hIconSm = None
    atom = user32.RegisterClassExW(ctypes.byref(wc))
    if not atom and ctypes.get_last_error() != ERROR_CLASS_ALREADY_EXISTS:
        raise ctypes.WinError(ctypes.get_last_error())


def _make_bmi(w: int, h: int) -> BITMAPINFO:
    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = w
    bmi.bmiHeader.biHeight = -h  # 负值 = top-down
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = 0  # BI_RGB
    return bmi


class _State:
    def __init__(self, origin_x: int, origin_y: int, vw: int, vh: int):
        self.origin_x = origin_x
        self.origin_y = origin_y
        self.vw = vw
        self.vh = vh
        self.dragging = False
        self.start: tuple[int, int] | None = None
        self.current: tuple[int, int] | None = None
        self.selection: tuple[int, int, int, int] | None = None
        self.hwnd: Any = None
        self.done = threading.Event()
        self.result_rect: dict[str, int] | None = None
        self.orig_buf: Any = None
        self.orig_bmi: BITMAPINFO | None = None
        self.frame_w = 0
        self.frame_h = 0
        self.cross: Any = None
        # 离屏缓冲：所有绘制先画进内存 DC，再一次性 BitBlt 到窗口，避免闪屏
        self.mem_dc: Any = None
        self.mem_bmp: Any = None
        self.mem_w = 0
        self.mem_h = 0
        # 冻结帧缓存：整屏只做一次 StretchDIBits，之后每帧只是内存到内存的 BitBlt
        self.frame_dc: Any = None
        self.frame_bmp: Any = None
        # 鼠标未拖拽时自动识别到的窗口矩形（局部坐标 x1,y1,x2,y2）
        self.hover_rect: tuple[int, int, int, int] | None = None
        self.moved = False
        self.press_pt: tuple[int, int] | None = None
        # 压暗用的 1x1 半透明黑位图
        self.dim_dc: Any = None
        self.dim_bmp: Any = None
        # 区外压暗程度（0-255，来自配置 screenshot.maskOpacity）与开关
        self.dim_alpha: int = DIM_ALPHA
        self.show_mask: bool = True
        # 选区框颜色（COLORREF，来自配置 interface.accentColor）
        self.accent: int = ACCENT
        # 鼠标位置（局部坐标）与取色放大镜
        self.frame_img = None
        self.cursor: tuple[int, int] | None = None
        self.color_mode = "rgb"
        self.copied_until = 0.0
        self._shift_down = False
        self._c_down = False
        self._detect_pt: tuple[int, int] | None = None
        # 当前光标下顶层窗口（供 UIA 细化线程查询其界面元素）
        self.top_hwnd: Any = None
        self.top_rect: tuple[int, int, int, int] | None = None
        # UIA 识别到的更细的界面元素矩形（局部坐标），由后台线程更新
        self.uia_rect: tuple[int, int, int, int] | None = None
        # 按下鼠标瞬间的识别结果（单击直接锁定它；拖拽过程中后台线程可能已清空 uia_rect）
        self.press_hover: tuple[int, int, int, int] | None = None
        # 合并重绘：高频鼠标移动 / UIA 变化只置标志，由定时器统一触发一次 WM_PAINT
        self._paint_pending = False
        self._paint_timer = 0
        self._ui_font17 = None
        # 稳定显示的 hover 矩形（蓝框与压暗共用）：命中 UIA 元素（更细）立即切换，
        # 退回粗粒度窗口/控件级要连续保持 ~0.12s 才切换，避免跨元素时闪屏
        self.shown_hover: tuple[int, int, int, int] | None = None
        self._hover_cand: tuple[int, int, int, int] | None = None
        self._hover_since = 0.0


class RegionOverlay:
    """整屏冻结画面上的拖拽选区，独立 GUI 线程运行，不阻塞 webview 主线程。"""

    def __init__(self, on_complete: Callable[[dict[str, int] | None, dict | None], None],
                 dim_alpha: int | None = None, show_mask: bool = True,
                 accent: str | None = None):
        # 回调签名: on_complete(rect | None, frame | None)
        # frame = {png_base64,width,height,offset_x,offset_y,full_png_base64,full_width,full_height}
        # dim_alpha: 区外压暗程度 0-255（来自配置 screenshot.maskOpacity 换算），None 用默认
        # show_mask: 是否显示区外遮罩（来自配置 screenshot.showMask）
        # accent: 选区框颜色 #RRGGBB（来自配置 interface.accentColor），None 用默认蓝
        self._on_complete = on_complete
        self._dim_alpha = DIM_ALPHA if dim_alpha is None else max(0, min(255, int(dim_alpha)))
        self._show_mask = bool(show_mask)
        self._accent = _hex_to_colorref(accent)
        self._lock = threading.Lock()
        self._state: _State | None = None
        self._alive = False
        self._cancel_evt = threading.Event()
        # 选区松手后不立刻销毁窗口：保持冻结画面盖在屏幕上，等编辑器首帧画好再释放，
        # 避免「选区层销毁 → 编辑器窗口显示」之间闪一下空白/旧画面。
        self._release_evt = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def active(self) -> bool:
        with self._lock:
            return self._alive

    def start(self) -> bool:
        with self._lock:
            if self._alive:
                return False
            self._alive = True
            self._cancel_evt = threading.Event()
            self._release_evt = threading.Event()
            self._state = None
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="LaputaSnapRegionOverlay")
        self._thread.start()
        return True

    def release(self) -> None:
        """编辑器首帧已经就绪，允许选区层销毁自己的窗口。"""
        self._release_evt.set()

    def cancel(self) -> None:
        """随时可取消：窗口还没建好也能在下一个检查点退出。"""
        self._cancel_evt.set()
        st = self._state
        hwnd = st.hwnd if st is not None else None
        if hwnd:
            try:
                if user32.IsWindow(hwnd) and not st.done.is_set():
                    user32.PostMessageW(hwnd, WM_KEYDOWN, VK_ESCAPE, 0)
            except Exception:
                pass

    # ---------- 线程内部 ----------
    def _run(self) -> None:
        global _CLASSES_READY, _ACTIVE
        rect: dict[str, int] | None = None
        frame: dict | None = None
        delivered = False
        img = None
        try:
            enable_dpi_awareness()
            # 给主窗口隐藏、桌面重绘留一点时间，避免把软件自己冻结进画面
            if self._cancel_evt.wait(0.05):
                paths.log("选区层: 启动阶段被取消")
                return
            vx, vy, vw, vh = virtual_screen()
            img, bgra = _grab_virtual_frame()
            if self._cancel_evt.is_set():
                paths.log("选区层: 抓屏后被取消")
                return
            if img is None:
                paths.log("选区层: 冻结屏抓取失败")
                return
            vw, vh = img.size

            st = _State(vx, vy, vw, vh)
            st.dim_alpha = self._dim_alpha
            st.show_mask = self._show_mask
            st.accent = self._accent
            st.frame_img = img
            self._state = st
            orig = bgra or _img_to_bgrx(img)
            st.orig_buf = ctypes.create_string_buffer(orig, len(orig))
            st.orig_bmi = _make_bmi(vw, vh)
            st.frame_w, st.frame_h = vw, vh

            hinstance = kernel32.GetModuleHandleW(None)
            st.cross = user32.LoadCursorW(None, ctypes.c_void_p(IDC_CROSS))
            with _CLASS_LOCK:
                if not _CLASSES_READY:
                    _register_class(_CLASS_PROC, hinstance, st.cross)
                    _CLASSES_READY = True

            _ACTIVE = self
            # 先在屏幕外创建并画好首帧，再移入屏幕显示：避免按 F1 瞬间出现未绘制的白/黑闪一下
            st.hwnd = user32.CreateWindowExW(
                WS_EX_TOPMOST | WS_EX_TOOLWINDOW, _CLASS_NAME, i18n.t("LaputaSnap 截图"),
                WS_POPUP, vx + vw + 200, vy, vw, vh, None, None, hinstance, None,
            )
            if not st.hwnd:
                paths.log("选区层: CreateWindowExW 失败")
                return

            # 首帧绘制之前就算好光标位置与窗口识别矩形，让「按 F1 立刻有高亮框」，
            # 不用等窗口显示后再多跑一轮消息循环才补画。
            try:
                pt = wintypes.POINT()
                if user32.GetCursorPos(ctypes.byref(pt)):
                    st.cursor = (max(0, min(pt.x - st.origin_x, vw - 1)),
                                 max(0, min(pt.y - st.origin_y, vh - 1)))
                    st.hover_rect = _window_rect_at(st, pt.x, pt.y)
            except Exception:
                st.hover_rect = None
            user32.ShowWindow(st.hwnd, SW_SHOWNOACTIVATE)
            user32.InvalidateRect(st.hwnd, None, False)
            user32.UpdateWindow(st.hwnd)
            user32.SetWindowPos(st.hwnd, HWND_TOPMOST, vx, vy, vw, vh,
                                SWP_SHOWWINDOW | SWP_NOACTIVATE)
            user32.SetForegroundWindow(st.hwnd)
            user32.SetFocus(st.hwnd)

            if self._cancel_evt.is_set():
                paths.log("选区层: 显示前已被取消")
                return

            threading.Thread(target=self._key_watch, args=(st,), daemon=True,
                             name="LaputaSnapOverlayKeys").start()
            threading.Thread(target=self._uia_watch, args=(st,), daemon=True,
                             name="LaputaSnapUiaWatch").start()

            msg = wintypes.MSG()
            while not st.done.is_set():
                r = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if r <= 0:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))

            if st.result_rect:
                rect = st.result_rect
                frame = self._build_frame(img, st, rect)
                paths.log(f"选区完成: {rect} 帧={vw}x{vh}")
                # 先把结果交给主窗口去绘制编辑器，选区层继续保持冻结画面，
                # 直到编辑器调用 editor_shown（或超时）释放，整个切换过程不露空白帧。
                try:
                    if self._on_complete:
                        self._on_complete(rect, frame)
                    delivered = True
                except Exception as e:
                    paths.log(f"选区回调异常: {e}")
                # 留足兜底窗口：首帧解码 + 合成 + 原生延迟释放都在此期间完成，
                # 正常流程由 editor_shown 提前释放，不会真的等满。
                self._release_evt.wait(1.8)
            else:
                paths.log("选区已取消")
        except Exception as e:
            paths.log(f"选区层异常: {e}")
        finally:
            st = self._state
            if st is not None:
                try:
                    self._destroy_window(st)
                except Exception:
                    pass
            self._state = None
            if _ACTIVE is self:
                _ACTIVE = None
            if not delivered:
                try:
                    if self._on_complete:
                        self._on_complete(rect, frame)
                except Exception as e:
                    paths.log(f"选区回调异常: {e}")
            with self._lock:
                self._alive = False

    def _key_watch(self, st: _State) -> None:
        """轮询 Esc / 鼠标右键：窗口没拿到焦点也能取消选区；同时处理放大镜的 Shift / C。
        取消只在「按下瞬间」（由松到按）触发：选区层启动前就已经按住的键/键鼠不会误取消。"""
        prev_esc = False
        prev_rmb = False
        try:
            prev_esc = bool(user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000)
            prev_rmb = bool(user32.GetAsyncKeyState(VK_RBUTTON) & 0x8000)
        except Exception:
            pass
        while not st.done.is_set() and not self._cancel_evt.is_set():
            try:
                esc = bool(user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000)
                rmb = bool(user32.GetAsyncKeyState(VK_RBUTTON) & 0x8000)
            except Exception:
                return
            if (esc and not prev_esc) or (rmb and not prev_rmb):
                hwnd = st.hwnd
                if hwnd and not st.done.is_set():
                    user32.PostMessageW(hwnd, WM_KEYDOWN, VK_ESCAPE, 0)
                return
            prev_esc, prev_rmb = esc, rmb
            try:
                # 放大镜：Shift 切换 RGB / HEX，C 复制当前颜色值
                shift = bool(user32.GetAsyncKeyState(VK_SHIFT) & 0x8000)
                if shift and not st._shift_down:
                    st.color_mode = "hex" if st.color_mode == "rgb" else "rgb"
                    self._invalidate(st)
                st._shift_down = shift
                ckey = bool(user32.GetAsyncKeyState(VK_C) & 0x8000)
                if ckey and not st._c_down and not st.dragging and st.cursor is not None:
                    self._copy_color(st)
                st._c_down = ckey
                if st.copied_until and time.time() > st.copied_until:
                    st.copied_until = 0.0
                    self._invalidate(st)
            except Exception:
                pass
            time.sleep(0.016)

    def _uia_watch(self, st: _State) -> None:
        """后台细化识别：对于浏览器/Electron 窗口，用 UIA 把整窗/内容区细化到
        鼠标下的具体界面元素。耗时的 UIA 枚举在后台线程做，按窗口缓存；查询在
        光标短暂停稳时触发，避免鼠标快速划动时反复重算，也不阻塞选区层消息循环。"""
        try:
            client = _UiaClient()
        except Exception as e:
            paths.log(f"UIA 初始化失败（仅使用窗口/控件级识别）: {e}")
            return
        cache_hwnd = None
        cache_top = None
        cache_rects: list[tuple[int, int, int, int]] = []
        cache_ts = 0.0
        query_fail_until = 0.0
        fail_logged: set = set()
        last_cur = None
        last_change = 0.0
        last_cand = None          # 待确认的 UIA 候选矩形
        cand_hits = 0             # 候选连续一致的次数（时间迟滞）
        while not st.done.is_set() and not self._cancel_evt.is_set():
            try:
                time.sleep(0.016)
                if (st.dragging or st.cursor is None or
                        st.top_hwnd is None or st.top_rect is None):
                    if st.uia_rect is not None:
                        st.uia_rect = None
                        self._invalidate(st)
                    last_cur = None
                    last_cand, cand_hits = None, 0
                    continue
                cx, cy = st.cursor
                now = time.time()
                if st.cursor != last_cur:
                    last_cur = st.cursor
                    last_change = now
                sx, sy = st.origin_x + cx, st.origin_y + cy
                hwnd = st.top_hwnd
                top = st.top_rect
                if hwnd != cache_hwnd or top != cache_top:
                    cache_hwnd, cache_top = hwnd, top
                    cache_rects, cache_ts = [], 0.0
                    last_cand, cand_hits = None, 0
                cls = _get_class(hwnd)
                if not _uia_window_kind(cls):
                    cache_rects = []
                else:
                    # 首次/换窗口后立即预热枚举，不必等鼠标停稳；之后在光标短暂停稳时
                    # 刷新缓存。前台首帧由窗口级识别立即出框，UIA 只负责把它细化。
                    first = cache_ts == 0.0
                    stable = (now - last_change) >= 0.06
                    stale = first or (now - cache_ts > 0.9)
                    if (first or stable) and stale and now >= query_fail_until:
                        budget = 0.45 if first else 1.2
                        rects = client.descendant_rects(hwnd, top, budget_s=budget)
                        if rects is None:
                            # 保留旧结果，稍后重试；同一窗口只记一次日志
                            query_fail_until = now + 1.5
                            if hwnd not in fail_logged:
                                fail_logged.add(hwnd)
                                paths.log(f"UIA 枚举失败，退回窗口/控件级识别: hwnd={hwnd} cls={cls}")
                        else:
                            cache_rects = rects
                            cache_ts = time.time()
                best = None
                best_area = None
                if cache_rects:
                    l, t, r, b = top
                    top_area = max(1, (r - l) * (b - t))
                    for (el, et, er, eb) in cache_rects:
                        if el <= sx < er and et <= sy < eb:
                            a = (er - el) * (eb - et)
                            if a < top_area * 0.94 and (best_area is None or a < best_area):
                                best_area = a
                                best = (el, et, er, eb)
                eff = None
                if best is not None:
                    x1 = max(0, best[0] - st.origin_x)
                    y1 = max(0, best[1] - st.origin_y)
                    x2 = min(st.vw, best[2] - st.origin_x)
                    y2 = min(st.vh, best[3] - st.origin_y)
                    if x2 - x1 >= 24 and y2 - y1 >= 24:
                        eff = (x1, y1, x2, y2)
                # 迟滞：光标仍在旧元素边缘附近时保持原结果，避免相邻网页块之间
                # 来回跳导致压暗区域整屏切换（视觉上就是闪屏）。
                if eff is None and st.uia_rect is not None and st.cursor is not None:
                    ox1, oy1, ox2, oy2 = st.uia_rect
                    cx0, cy0 = st.cursor
                    if ox1 - 8 <= cx0 < ox2 + 8 and oy1 - 8 <= cy0 < oy2 + 8:
                        eff = st.uia_rect
                # 时间迟滞：候选连续两次（约 32ms）一致才采纳，避免鼠标划过
                # 相邻网页块时高亮边框来回抖。
                if not _rect_close(eff, last_cand, 4):
                    last_cand = eff
                    cand_hits = 1
                else:
                    cand_hits = min(cand_hits + 1, 3)
                if cand_hits >= 2 and not _rect_close(last_cand, st.uia_rect, 4):
                    st.uia_rect = last_cand
                    self._invalidate(st)
            except Exception as e:
                if "err" not in fail_logged:
                    fail_logged.add("err")
                    paths.log(f"UIA 监视线程异常: {e}")
                time.sleep(0.05)

    def _update(self, st: _State) -> None:
        if st.moved and st.start and st.current:
            x1, y1 = st.start
            x2, y2 = st.current
            st.selection = (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
        else:
            st.selection = None
        self._request_paint(st)

    def _release_dim(self, st: _State) -> None:
        try:
            if st.dim_bmp:
                gdi32.DeleteObject(st.dim_bmp)
            if st.dim_dc:
                gdi32.DeleteDC(st.dim_dc)
        except Exception:
            pass
        st.dim_dc = None
        st.dim_bmp = None

    def _ensure_dim(self, st: _State, hdc) -> Any:
        """1x1 半透明黑位图（预乘 alpha），用 AlphaBlend 拉伸成压暗区域。"""
        if st.dim_dc and st.dim_bmp:
            return st.dim_dc
        if _AlphaBlend is None:
            return None
        try:
            ddc = gdi32.CreateCompatibleDC(hdc)
            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = 1
            bmi.bmiHeader.biHeight = -1
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = 0
            bits = ctypes.c_void_p()
            bmp = gdi32.CreateDIBSection(hdc, ctypes.byref(bmi), DIB_RGB_COLORS,
                                         ctypes.byref(bits), None, 0)
            if not ddc or not bmp or not bits.value:
                if bmp:
                    gdi32.DeleteObject(bmp)
                if ddc:
                    gdi32.DeleteDC(ddc)
                return None
            gdi32.SelectObject(ddc, bmp)
            # 预乘 alpha：黑色 RGB=0，A=配置的 dim_alpha（默认 DIM_ALPHA）
            px = (ctypes.c_ubyte * 4)(0, 0, 0, st.dim_alpha)
            ctypes.memmove(bits, px, 4)
            st.dim_dc = ddc
            st.dim_bmp = bmp
            return ddc
        except Exception:
            return None

    def _dim_rect(self, hdc, dim_dc, x: int, y: int, w: int, h: int) -> None:
        if w <= 0 or h <= 0 or dim_dc is None or _AlphaBlend is None:
            return
        bf = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        _AlphaBlend(hdc, x, y, w, h, dim_dc, 0, 0, 1, 1, bf)

    def _dim_outside(self, hdc, st: _State, rect: tuple[int, int, int, int]) -> None:
        """把 rect 以外的区域压暗，突出选区 / 识别到的窗口。"""
        if not st.show_mask or st.dim_alpha <= 0:
            return
        dim_dc = self._ensure_dim(st, hdc)
        if dim_dc is None:
            return
        x1, y1, x2, y2 = rect
        vw, vh = st.vw, st.vh
        x1 = max(0, min(x1, vw)); x2 = max(0, min(x2, vw))
        y1 = max(0, min(y1, vh)); y2 = max(0, min(y2, vh))
        self._dim_rect(hdc, dim_dc, 0, 0, vw, y1)
        self._dim_rect(hdc, dim_dc, 0, y2, vw, vh - y2)
        self._dim_rect(hdc, dim_dc, 0, y1, x1, y2 - y1)
        self._dim_rect(hdc, dim_dc, x2, y1, vw - x2, y2 - y1)

    def _release_backbuffer(self, st: _State) -> None:
        try:
            if st.mem_dc and st.mem_bmp:
                gdi32.DeleteObject(st.mem_bmp)
            if st.mem_dc:
                gdi32.DeleteDC(st.mem_dc)
        except Exception:
            pass
        st.mem_dc = None
        st.mem_bmp = None
        st.mem_w = 0
        st.mem_h = 0

    def _ensure_backbuffer(self, st: _State, hdc) -> Any:
        if st.mem_dc and st.mem_bmp and st.mem_w == st.vw and st.mem_h == st.vh:
            return st.mem_dc
        self._release_backbuffer(st)
        mem_dc = gdi32.CreateCompatibleDC(hdc)
        bmp = gdi32.CreateCompatibleBitmap(hdc, st.vw, st.vh)
        if not mem_dc or not bmp:
            return None
        gdi32.SelectObject(mem_dc, bmp)
        st.mem_dc = mem_dc
        st.mem_bmp = bmp
        st.mem_w = st.vw
        st.mem_h = st.vh
        return mem_dc

    def _release_frame_cache(self, st: _State) -> None:
        try:
            if st.frame_dc and st.frame_bmp:
                gdi32.DeleteObject(st.frame_bmp)
            if st.frame_dc:
                gdi32.DeleteDC(st.frame_dc)
        except Exception:
            pass
        st.frame_dc = None
        st.frame_bmp = None

    def _ensure_frame_cache(self, st: _State, hdc) -> Any:
        """把冻结的整屏画面一次性渲染进内存位图，后续每帧直接 BitBlt 复用。"""
        if st.frame_dc and st.frame_bmp:
            return st.frame_dc
        if st.orig_buf is None or st.orig_bmi is None:
            return None
        fdc = gdi32.CreateCompatibleDC(hdc)
        fbmp = gdi32.CreateCompatibleBitmap(hdc, st.vw, st.vh)
        if not fdc or not fbmp:
            if fbmp:
                gdi32.DeleteObject(fbmp)
            if fdc:
                gdi32.DeleteDC(fdc)
            return None
        gdi32.SelectObject(fdc, fbmp)
        gdi32.StretchDIBits(
            fdc, 0, 0, st.vw, st.vh, 0, 0, st.frame_w, st.frame_h,
            ctypes.cast(st.orig_buf, ctypes.c_void_p),
            ctypes.byref(st.orig_bmi), DIB_RGB_COLORS, SRCCOPY,
        )
        st.frame_dc = fdc
        st.frame_bmp = fbmp
        return fdc

    def _destroy_window(self, st: _State) -> None:
        self._release_backbuffer(st)
        self._release_frame_cache(st)
        self._release_dim(st)
        if st._ui_font17:
            try:
                gdi32.DeleteObject(st._ui_font17)
            except Exception:
                pass
            st._ui_font17 = None
        if st._paint_timer and st.hwnd:
            try:
                user32.KillTimer(st.hwnd, st._paint_timer)
            except Exception:
                pass
            st._paint_timer = 0
        st._paint_pending = False
        hwnd = st.hwnd
        st.hwnd = None
        if hwnd:
            try:
                user32.ReleaseCapture()
            except Exception:
                pass
            try:
                if user32.IsWindow(hwnd):
                    user32.DestroyWindow(hwnd)
            except Exception:
                pass

    def _complete(self, st: _State, rect: dict[str, int] | None) -> None:
        """结束当前会话：只设置一次结果并销毁窗口，由 _run 统一回调。"""
        if st.done.is_set():
            return
        st.done.set()
        st.result_rect = rect
        hwnd = st.hwnd
        if hwnd:
            try:
                user32.ReleaseCapture()
            except Exception:
                pass
        user32.PostQuitMessage(0)

    def _build_frame(self, img, st: _State, rect: dict[str, int]) -> dict:
        """从冻结画面里裁剪选区，保证结果和拖拽时看到的是同一帧。"""
        x1 = max(0, int(rect["left"]) - st.origin_x)
        y1 = max(0, int(rect["top"]) - st.origin_y)
        x2 = min(img.width, x1 + int(rect["width"]))
        y2 = min(img.height, y1 + int(rect["height"]))
        crop = img.crop((x1, y1, max(x1 + 1, x2), max(y1 + 1, y2)))
        return {
            "png_base64": _img_to_png_b64(crop),
            "width": crop.width,
            "height": crop.height,
            "offset_x": int(rect["left"]),
            "offset_y": int(rect["top"]),
            "full_png_base64": _img_to_png_b64(img),
            "full_width": img.width,
            "full_height": img.height,
        }

    # ---------- 合并重绘 ----------
    def _flush_paint(self, st: _State) -> None:
        """真正触发一次重绘（由 WM_TIMER 或需要立即刷新的场合调用）。"""
        if st._paint_timer:
            try:
                user32.KillTimer(st.hwnd, st._paint_timer)
            except Exception:
                pass
            st._paint_timer = 0
        st._paint_pending = False
        if st.hwnd:
            try:
                user32.InvalidateRect(st.hwnd, None, False)
            except Exception:
                pass

    def _request_paint(self, st: _State, urgent: bool = False) -> None:
        """把高频重绘请求合并到 ~60fps。

        WM_MOUSEMOVE 可达 100+ 次/秒，UIA 线程每 16ms 也会请求一次；若每次都
        InvalidateRect 全屏，整帧 BitBlt + 四次 AlphaBlend 会被反复提交到 DWM，
        加上识别矩形变化造成的压暗区域跳变，肉眼就是闪屏。这里只置一个标志，
        由 16ms 定时器统一触发一次；定时器兜底保证最后一次变化一定会被画出来。
        """
        if not st.hwnd:
            return
        if urgent:
            self._flush_paint(st)
            return
        if st._paint_pending:
            return
        st._paint_pending = True
        if st._paint_timer:
            return
        try:
            if user32.SetTimer(st.hwnd, PAINT_TIMER_ID, 16, None):
                st._paint_timer = PAINT_TIMER_ID
            else:
                self._flush_paint(st)
        except Exception:
            self._flush_paint(st)

    # ---------- 取色放大镜 ----------
    def _invalidate(self, st: _State) -> None:
        self._request_paint(st)

    def _resolve_hover(self, st: _State):
        """选出真正用于绘制（蓝色边框 + 区外压暗）的稳定 hover 矩形。

        v2.3.0 起压暗跟随蓝框后，鼠标在浏览器/Electron 的网页元素间移动会出现
        「旧元素 → 整窗 → 新元素」的瞬间跳变：UIA 细化结果有 2 个 tick（约 32ms）
        的迟滞，期间 `_eff_hover` 会退回窗口级 base，压暗范围整屏跳一次，肉眼就是
        闪屏。这里给「显示」单独加一层稳定器（不改 `_eff_hover` 的判定语义——
        单击取区仍按实时识别结果走）：
          - 命中 UIA 元素（更细）→ 立即切换，保持跟手；
          - 退回粗粒度 base 或其它变化 → 需连续保持 ~0.12s 才切换。
        返回 st.shown_hover；有候选在等待时会在 _paint 里继续排下一次重绘计时。
        """
        cand = _eff_hover(st)
        if cand is None:
            st._hover_cand = None
            return st.shown_hover
        if st.shown_hover is None:
            st.shown_hover = cand
            st._hover_cand = None
            return cand
        if _rect_close(cand, st.shown_hover, 6):
            st._hover_cand = None
            return st.shown_hover
        is_fine = st.uia_rect is not None and _rect_close(cand, st.uia_rect, 3)
        if is_fine:
            st.shown_hover = cand
            st._hover_cand = None
            return cand
        now = time.time()
        if st._hover_cand is None or not _rect_close(cand, st._hover_cand, 6):
            st._hover_cand = cand
            st._hover_since = now
            return st.shown_hover
        if now - st._hover_since >= 0.12:
            st.shown_hover = cand
            st._hover_cand = None
            return cand
        return st.shown_hover

    def _sample_color(self, st: _State, x: int, y: int):
        if st.frame_img is None:
            return (0, 0, 0)
        try:
            x = max(0, min(int(x), st.frame_w - 1))
            y = max(0, min(int(y), st.frame_h - 1))
            px = st.frame_img.getpixel((x, y))
            return (int(px[0]), int(px[1]), int(px[2]))
        except Exception:
            return (0, 0, 0)

    def _color_text(self, st: _State, rgb) -> str:
        r, g, b = rgb
        if st.color_mode == "hex":
            return f"#{r:02X}{g:02X}{b:02X}"
        return f"{r}, {g}, {b}"

    def _copy_color(self, st: _State) -> None:
        if st.cursor is None:
            return
        rgb = self._sample_color(st, st.cursor[0], st.cursor[1])
        if _set_clipboard_text(self._color_text(st, rgb)):
            st.copied_until = time.time() + 1.3
            self._invalidate(st)

    def _create_ui_font(self, size: int):
        try:
            f = gdi32.CreateFontW(-int(size), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0,
                                  "Microsoft YaHei UI")
            return f or None
        except Exception:
            return None

    def _ui_font(self, st: _State):
        """放大镜字体按会话缓存，避免每帧 CreateFontW / DeleteObject。"""
        if st._ui_font17 is None:
            st._ui_font17 = self._create_ui_font(17)
        return st._ui_font17

    def _text_width(self, hdc, text: str) -> int:
        try:
            sz = wintypes.SIZE()
            if gdi32.GetTextExtentPoint32W(hdc, text, len(text), ctypes.byref(sz)):
                return int(sz.cx)
        except Exception:
            pass
        return len(text) * 8

    def _draw_text_centered(self, hdc, text: str, cx: int, y: int, color: int) -> None:
        tw = self._text_width(hdc, text)
        gdi32.SetBkMode(hdc, 1)  # TRANSPARENT
        gdi32.SetTextColor(hdc, color)
        gdi32.TextOutW(hdc, int(cx - tw / 2), int(y), text, len(text))

    def _draw_loupe(self, hdc, st: _State, frame_dc) -> None:
        """按 F1 尚未拖拽时：跟随鼠标的取色放大镜（放大内容 + 坐标 + 颜色值）。

        不再画大十字线（系统光标本身就是十字准星），只保留放大图里的采样像素小框；
        整个深色面板贴近光标右下 45° 方向，靠边时自动翻到左上并夹在屏幕内。"""
        if st.dragging or st.cursor is None:
            return
        if frame_dc is None:
            return
        cx, cy = st.cursor
        vw, vh = st.vw, st.vh
        if st.frame_w < LOUPE_SRC_W or st.frame_h < LOUPE_SRC_H:
            return
        pad = LOUPE_PAD
        panel_w = LOUPE_W + pad * 2
        panel_h = LOUPE_H + pad * 2 + LOUPE_INFO_H
        gap = LOUPE_GAP
        # 位置：优先光标右下 45° 贴近鼠标，靠边时翻到左侧/上方
        px = cx + gap
        py = cy + gap
        if px + panel_w > vw - 4:
            px = cx - gap - panel_w
        if py + panel_h > vh - 4:
            py = cy - gap - panel_h
        px = max(4, min(px, vw - panel_w - 4))
        py = max(4, min(py, vh - panel_h - 4))

        # 面板底色
        bg = wintypes.RECT(px, py, px + panel_w, py + panel_h)
        br = gdi32.CreateSolidBrush(LOUPE_BG)
        user32.FillRect(hdc, ctypes.byref(bg), br)
        gdi32.DeleteObject(br)

        ix, iy = px + pad, py + pad
        # 放大图像（源矩形按光标居中并夹在冻结帧内；从冻结帧缓存 StretchBlt，像素放大不发虚）
        src_x = max(0, min(cx - LOUPE_SRC_W // 2, st.frame_w - LOUPE_SRC_W))
        src_y = max(0, min(cy - LOUPE_SRC_H // 2, st.frame_h - LOUPE_SRC_H))
        old_mode = gdi32.SetStretchBltMode(hdc, 3)  # COLORONCOLOR：最近邻，保持像素块清晰
        gdi32.StretchBlt(hdc, ix, iy, LOUPE_W, LOUPE_H,
                         frame_dc, src_x, src_y, LOUPE_SRC_W, LOUPE_SRC_H, SRCCOPY)
        gdi32.SetStretchBltMode(hdc, old_mode)

        # 采样像素高亮：只在放大图里框出光标所在像素块（无大十字线）
        sx_px = ix + (cx - src_x) * LOUPE_ZOOM
        sy_px = iy + (cy - src_y) * LOUPE_ZOOM
        pen_px = gdi32.CreatePen(PS_SOLID, 1, WHITE)
        pen_dk = gdi32.CreatePen(PS_SOLID, 1, 0x00101010)
        old_pen = gdi32.SelectObject(hdc, pen_dk)
        old_brush = gdi32.SelectObject(hdc, gdi32.GetStockObject(NULL_BRUSH))
        gdi32.Rectangle(hdc, sx_px - 2, sy_px - 2,
                        sx_px + LOUPE_ZOOM + 2, sy_px + LOUPE_ZOOM + 2)
        gdi32.SelectObject(hdc, pen_px)
        gdi32.Rectangle(hdc, sx_px - 1, sy_px - 1,
                        sx_px + LOUPE_ZOOM + 1, sy_px + LOUPE_ZOOM + 1)
        gdi32.SelectObject(hdc, old_pen)
        gdi32.SelectObject(hdc, old_brush)
        gdi32.DeleteObject(pen_px)
        gdi32.DeleteObject(pen_dk)

        # 预览图内框（深灰 1px）
        pen_b = gdi32.CreatePen(PS_SOLID, 1, 0x00404040)
        old_pen = gdi32.SelectObject(hdc, pen_b)
        old_brush = gdi32.SelectObject(hdc, gdi32.GetStockObject(NULL_BRUSH))
        gdi32.Rectangle(hdc, ix - 1, iy - 1, ix + LOUPE_W + 1, iy + LOUPE_H + 1)
        gdi32.SelectObject(hdc, old_pen)
        gdi32.SelectObject(hdc, old_brush)
        gdi32.DeleteObject(pen_b)

        # 面板外框
        pen_o = gdi32.CreatePen(PS_SOLID, 1, LOUPE_BORDER)
        old_pen = gdi32.SelectObject(hdc, pen_o)
        old_brush = gdi32.SelectObject(hdc, gdi32.GetStockObject(NULL_BRUSH))
        gdi32.Rectangle(hdc, px, py, px + panel_w, py + panel_h)
        gdi32.SelectObject(hdc, old_pen)
        gdi32.SelectObject(hdc, old_brush)
        gdi32.DeleteObject(pen_o)

        # 信息区文字
        font = self._ui_font(st)
        old_font = gdi32.SelectObject(hdc, font) if font else None
        try:
            info_y = iy + LOUPE_H + 10
            pcx = px + panel_w // 2
            # 1) 坐标
            self._draw_text_centered(
                hdc, f"( {st.origin_x + cx} , {st.origin_y + cy} )", pcx, info_y, LOUPE_TEXT)
            # 2) 色块 + 颜色值
            rgb = self._sample_color(st, cx, cy)
            val = self._color_text(st, rgb)
            sw = 15
            gap_t = 8
            total = sw + gap_t + self._text_width(hdc, val)
            sx = int(pcx - total / 2)
            sy = info_y + 28
            sr = wintypes.RECT(sx, sy, sx + sw, sy + sw)
            cref = (rgb[2] << 16) | (rgb[1] << 8) | rgb[0]
            cb = gdi32.CreateSolidBrush(cref)
            user32.FillRect(hdc, ctypes.byref(sr), cb)
            gdi32.DeleteObject(cb)
            pen_w = gdi32.CreatePen(PS_SOLID, 1, 0x00D0D0D0)
            op = gdi32.SelectObject(hdc, pen_w)
            ob = gdi32.SelectObject(hdc, gdi32.GetStockObject(NULL_BRUSH))
            gdi32.Rectangle(hdc, sx, sy, sx + sw, sy + sw)
            gdi32.SelectObject(hdc, op)
            gdi32.SelectObject(hdc, ob)
            gdi32.DeleteObject(pen_w)
            gdi32.SetBkMode(hdc, 1)
            gdi32.SetTextColor(hdc, LOUPE_TEXT)
            gdi32.TextOutW(hdc, sx + sw + gap_t, sy, val, len(val))
            # 3) 操作提示
            copied = time.time() < st.copied_until
            hint1 = i18n.t("已复制颜色值") if copied else i18n.t("按 C 复制颜色值")
            h1_y = sy + sw + 9
            self._draw_text_centered(
                hdc, hint1, pcx, h1_y,
                0x008AD98A if copied else LOUPE_SUB)
            self._draw_text_centered(
                hdc, i18n.t("按 Shift 切换 RGB/HEX"), pcx, h1_y + 23, LOUPE_SUB)
        finally:
            if old_font:
                gdi32.SelectObject(hdc, old_font)

    # ---------- 绘制 ----------
    def _draw_badge(self, hdc, text: str, x: int, y: int) -> None:
        font = gdi32.GetStockObject(DEFAULT_GUI_FONT)
        old_font = gdi32.SelectObject(hdc, font)
        tw = max(40, len(text) * 8 + 14)
        bg = wintypes.RECT(x, y, x + tw, y + 22)
        brush = gdi32.CreateSolidBrush(BADGE_BG)
        user32.FillRect(hdc, ctypes.byref(bg), brush)
        gdi32.DeleteObject(brush)
        gdi32.SetBkMode(hdc, 1)  # TRANSPARENT
        gdi32.SetTextColor(hdc, WHITE)
        gdi32.TextOutW(hdc, x + 7, y + 4, text, len(text))
        gdi32.SelectObject(hdc, old_font)

    def _paint(self, st: _State, hwnd) -> None:
        ps = PAINTSTRUCT()
        win_dc = user32.BeginPaint(hwnd, ctypes.byref(ps))
        try:
            vw, vh = st.vw, st.vh
            mem_dc = self._ensure_backbuffer(st, win_dc)
            frame_dc = self._ensure_frame_cache(st, win_dc) if mem_dc else None
            hdc = mem_dc if mem_dc else win_dc
            if frame_dc:
                # 每帧从冻结帧缓存做一次内存拷贝（极快），不再重算 StretchDIBits
                gdi32.BitBlt(hdc, 0, 0, vw, vh, frame_dc, 0, 0, SRCCOPY)
            elif st.orig_buf is not None and st.orig_bmi is not None:
                gdi32.StretchDIBits(
                    hdc, 0, 0, vw, vh, 0, 0, st.frame_w, st.frame_h,
                    ctypes.cast(st.orig_buf, ctypes.c_void_p),
                    ctypes.byref(st.orig_bmi), DIB_RGB_COLORS, SRCCOPY,
                )
            else:
                rect = wintypes.RECT(0, 0, vw, vh)
                brush = gdi32.CreateSolidBrush(0x00202020)
                user32.FillRect(hdc, ctypes.byref(rect), brush)
                gdi32.DeleteObject(brush)

            sel = st.selection
            hover = self._resolve_hover(st)
            if st._hover_cand is not None:
                # 粗粒度候选还没稳下来：再排一次 16ms 重绘继续计时，
                # 保证鼠标停住后最终会切到新区域（不会停在旧框上）
                self._request_paint(st)
            # 压暗范围跟随蓝色识别框（hover = 稳定后的显示矩形），实现「框内正常亮度、
            # 框外压暗」，识别区一眼突出。拖拽时则跟随拖拽框 sel。
            # 防闪：hover 的上游已有多层去抖——窗口层 hover_rect 用 6px 容差、
            # UIA 层 uia_rect 用「光标停稳 60ms + 连续两次一致 + 4px 迟滞」，
            # 再由 _resolve_hover 做粗粒度回退的时间滞回（~0.12s），
            # 且压暗与蓝色边框共用同一个矩形，边界始终同步、不会错位横跳。
            # 仅当识别完全落空时退回顶层窗口矩形，避免整屏忽明忽暗。
            dim_rect = sel if sel is not None else hover
            if dim_rect is None and st.top_rect is not None:
                l, t, r, b = st.top_rect
                dim_rect = (max(0, l - st.origin_x), max(0, t - st.origin_y),
                            min(st.vw, r - st.origin_x), min(st.vh, b - st.origin_y))
            if dim_rect is not None:
                self._dim_outside(hdc, st, dim_rect)

            if sel and st.orig_buf is not None and st.orig_bmi is not None:
                x1, y1, x2, y2 = sel
                # 画边框/控制点/尺寸标签
                pen = gdi32.CreatePen(PS_SOLID, 2, st.accent)
                old_pen = gdi32.SelectObject(hdc, pen)
                old_brush = gdi32.SelectObject(hdc, gdi32.GetStockObject(NULL_BRUSH))
                gdi32.Rectangle(hdc, x1, y1, x2 + 1, y2 + 1)
                gdi32.SelectObject(hdc, old_pen)
                gdi32.SelectObject(hdc, old_brush)
                gdi32.DeleteObject(pen)

                # 八个白色控制点
                hb = gdi32.CreateSolidBrush(WHITE)
                hp = gdi32.CreatePen(PS_SOLID, 1, st.accent)
                for hx, hy in [
                    (x1, y1), ((x1 + x2) // 2, y1), (x2, y1),
                    (x2, (y1 + y2) // 2), (x2, y2),
                    ((x1 + x2) // 2, y2), (x1, y2), (x1, (y1 + y2) // 2),
                ]:
                    r = wintypes.RECT(hx - 3, hy - 3, hx + 4, hy + 4)
                    user32.FillRect(hdc, ctypes.byref(r), hb)
                    op = gdi32.SelectObject(hdc, hp)
                    ob = gdi32.SelectObject(hdc, gdi32.GetStockObject(NULL_BRUSH))
                    gdi32.Rectangle(hdc, hx - 3, hy - 3, hx + 4, hy + 4)
                    gdi32.SelectObject(hdc, op)
                    gdi32.SelectObject(hdc, ob)
                gdi32.DeleteObject(hb)
                gdi32.DeleteObject(hp)

                # 尺寸标签
                label = f"{x2 - x1} × {y2 - y1}"
                lx = max(4, min(x1, vw - len(label) * 9 - 24))
                ly = y1 - 26 if y1 >= 26 else y2 + 6
                ly = min(ly, vh - 24)
                self._draw_badge(hdc, label, lx, ly)
            elif hover is not None:
                # 自动识别到的窗口/元素：蓝色高亮边框 + 尺寸标签（单击可直接截取该区域，拖动则自由框选）
                x1, y1, x2, y2 = hover
                pen = gdi32.CreatePen(PS_SOLID, 2, st.accent)
                old_pen = gdi32.SelectObject(hdc, pen)
                old_brush = gdi32.SelectObject(hdc, gdi32.GetStockObject(NULL_BRUSH))
                gdi32.Rectangle(hdc, x1, y1, x2 + 1, y2 + 1)
                gdi32.SelectObject(hdc, old_pen)
                gdi32.SelectObject(hdc, old_brush)
                gdi32.DeleteObject(pen)
                label = f"{x2 - x1} × {y2 - y1}"
                lx = max(4, min(x1, vw - len(label) * 9 - 24))
                ly = y1 - 26 if y1 >= 26 else y2 + 6
                ly = min(ly, vh - 24)
                self._draw_badge(hdc, label, lx, ly)
            else:
                hint = i18n.t("移动鼠标识别窗口，点击选中   ·   按住拖动自由框选   ·   右键 / Esc 取消")
                hw = len(hint) * 8 + 20
                self._draw_badge(hdc, hint, max(4, (vw - hw) // 2), 24)
            # 未拖拽时显示取色放大镜（拖动开始后隐藏，避免遮挡框选）
            self._draw_loupe(hdc, st, frame_dc)
            if mem_dc:
                # 一次性把离屏画面贴到窗口，整帧替换，不出现半帧闪烁
                gdi32.BitBlt(win_dc, 0, 0, vw, vh, mem_dc, 0, 0, SRCCOPY)
        finally:
            user32.EndPaint(hwnd, ctypes.byref(ps))

    # ---------- 窗口过程 ----------
    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        st = self._state
        if st is None:
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
        if st.hwnd is not None and hwnd != st.hwnd:
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        if msg == WM_TIMER and wparam == PAINT_TIMER_ID:
            # 合并后的重绘请求统一在这里落地，最多 ~60fps
            self._flush_paint(st)
            return 0

        if msg == WM_ERASEBKGND:
            return 1

        if msg == WM_PAINT:
            if hwnd == st.hwnd:
                self._paint(st, hwnd)
            return 0

        if msg == WM_SETCURSOR:
            user32.SetCursor(st.cross)
            return 1

        if msg == WM_MOUSEMOVE and not st.dragging:
            # 还没拖拽时：自动识别鼠标下的窗口并高亮（窗口外压暗），并更新取色放大镜
            x, y = _xy(lparam)
            x = max(0, min(x, st.vw - 1))
            y = max(0, min(y, st.vh - 1))
            st.cursor = (x, y)
            last = st._detect_pt
            if last is None or abs(x - last[0]) >= 2 or abs(y - last[1]) >= 2:
                st._detect_pt = (x, y)
                prev_hwnd, prev_top = st.top_hwnd, st.top_rect
                rect = _window_rect_at(st, st.origin_x + x, st.origin_y + y)
                # 迟滞：识别瞬时落空时保留上一结果（连同 UIA 用的窗口句柄），
                # 否则压暗层会整屏开/关一次，肉眼就是「闪一下」。
                if rect is None and st.hover_rect is not None:
                    ox1, oy1, ox2, oy2 = st.hover_rect
                    if ox1 - 12 <= x < ox2 + 12 and oy1 - 12 <= y < oy2 + 12:
                        rect = st.hover_rect
                        st.top_hwnd, st.top_rect = prev_hwnd, prev_top
                # 容差去抖：分界线附近的小幅抖动不切换识别区域，避免压暗区域反复横跳
                if not _rect_close(rect, st.hover_rect, 6):
                    st.hover_rect = rect
                    st.uia_rect = None
            self._request_paint(st)
            return 0

        if msg == WM_LBUTTONDOWN:
            x, y = _xy(lparam)
            x = max(0, min(x, st.vw - 1))
            y = max(0, min(y, st.vh - 1))
            st.cursor = (x, y)
            st._detect_pt = (x, y)
            st.press_hover = _eff_hover(st)
            st.dragging = True
            st.moved = False
            st.start = (x, y)
            st.current = (x, y)
            st.press_pt = (x, y)
            user32.SetCapture(hwnd)
            self._update(st)
            return 0

        if msg == WM_MOUSEMOVE and st.dragging:
            x, y = _xy(lparam)
            x = max(0, min(x, st.vw - 1))
            y = max(0, min(y, st.vh - 1))
            st.cursor = (x, y)
            if not st.moved:
                px, py = st.press_pt or st.start or (x, y)
                if abs(x - px) > 3 or abs(y - py) > 3:
                    st.moved = True
            if st.moved:
                st.current = (x, y)
                self._update(st)
            return 0

        if msg == WM_LBUTTONUP and st.dragging:
            x, y = _xy(lparam)
            x = max(0, min(x, st.vw))
            y = max(0, min(y, st.vh))
            st.current = (x, y)
            st.dragging = False
            user32.ReleaseCapture()
            if st.moved:
                self._update(st)
                sel = st.selection
                if sel:
                    x1, y1, x2, y2 = sel
                    w, h = x2 - x1, y2 - y1
                    if w >= 4 and h >= 4:
                        rect = {
                            "left": st.origin_x + x1,
                            "top": st.origin_y + y1,
                            "width": w,
                            "height": h,
                        }
                        self._complete(st, rect)
                        return 0
            else:
                # 没有拖动 = 单击：直接锁定按下时识别到的窗口/界面元素（含 UIA 细化的网页区域）
                target = st.press_hover or _eff_hover(st) or _window_rect_at(
                    st, st.origin_x + x, st.origin_y + y)
                if target:
                    x1, y1, x2, y2 = target
                    rect = {
                        "left": st.origin_x + x1,
                        "top": st.origin_y + y1,
                        "width": x2 - x1,
                        "height": y2 - y1,
                    }
                    self._complete(st, rect)
                    return 0
            # 单击空白处：继续等待选区，不退出
            st.start = None
            st.current = None
            st.press_pt = None
            st.press_hover = None
            st.moved = False
            st.selection = None
            st._detect_pt = None
            self._request_paint(st)
            return 0

        if msg == WM_RBUTTONDOWN:
            self._complete(st, None)
            return 0

        if msg == WM_KEYDOWN and wparam == VK_ESCAPE:
            self._complete(st, None)
            return 0

        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0

        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
