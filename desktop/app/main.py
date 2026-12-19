"""LaputaSnap 桌面主程序（Python + pywebview + Edge WebView2）。
真正可运行的 Windows x64 截图/标注软件入口。
"""
from __future__ import annotations

import base64
import ctypes
import json
import os
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

import webview

from . import config, capture, i18n, input_sys, ocr, paths, pin_window, region_overlay
from .api import Api

# ---------- Win32：把编辑窗口临时变成全屏无边框截图标注层 ----------
_u32 = ctypes.windll.user32
_u32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
_u32.FindWindowW.restype = wintypes.HWND
_u32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
_u32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
_u32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
_u32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
_u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_u32.GetWindowRect.restype = wintypes.BOOL
_u32.SetWindowPos.argtypes = [
    wintypes.HWND, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wintypes.UINT,
]
_u32.SetWindowPos.restype = wintypes.BOOL
_u32.IsWindow.argtypes = [wintypes.HWND]
_u32.IsWindow.restype = wintypes.BOOL
_u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_u32.ShowWindow.restype = wintypes.BOOL
_u32.SetForegroundWindow.argtypes = [wintypes.HWND]
_u32.SetForegroundWindow.restype = wintypes.BOOL
_u32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
_u32.GetCursorPos.restype = wintypes.BOOL
_u32.GetAsyncKeyState.argtypes = [ctypes.c_int]
_u32.GetAsyncKeyState.restype = ctypes.c_short
_u32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_u32.SendMessageW.restype = wintypes.LPARAM
_u32.ReleaseCapture.argtypes = []
_u32.ReleaseCapture.restype = wintypes.BOOL

try:
    class _Dwm:
        def __init__(self):
            self._dll = ctypes.windll.dwmapi
            self._dll.DwmSetWindowAttribute.argtypes = [
                wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
            ]
            self._dll.DwmSetWindowAttribute.restype = ctypes.c_long

        def SetWindowAttribute(self, hwnd, attr, value, size):
            self._dll.DwmSetWindowAttribute(hwnd, attr, value, size)
    _dwm = _Dwm()
except Exception:
    class _DwmStub:
        def SetWindowAttribute(self, *a, **k):
            return 0
    _dwm = _DwmStub()

GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
HWND_TOPMOST = ctypes.c_void_p(-1)
HWND_NOTOPMOST = ctypes.c_void_p(-2)
HWND_TOP = ctypes.c_void_p(0)
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040
SWP_NOACTIVATE = 0x0010
SWP_NOZORDER = 0x0004
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SW_SHOW = 5
SW_SHOWNOACTIVATE = 4
ERROR_ALREADY_EXISTS = 183
_SINGLE_INSTANCE_MUTEX = None


def frontend_dir() -> Path:
    """PyInstaller 打包后前端在 _MEIPASS/frontend，源码运行时在 desktop/frontend。"""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "frontend"
    return Path(__file__).resolve().parent.parent / "frontend"


class App:
    def __init__(self):
        self.window = None
        self.pins: list = []
        self._pin_lock = threading.Lock()
        self.overlay: region_overlay.RegionOverlay | None = None
        self._editor_visible = False
        self._startup_hide_done = False
        self._capture_chrome = None
        self._hwnd = None
        self._capture_lock = threading.Lock()
        self.api = Api(
            on_hotkey_action=self.on_action,
            on_exit=self.quit,
            on_show_main=self.show_main,
            on_open_settings=self.open_settings,
            on_begin_capture=self.begin_capture,
            on_close_editor=self.hide_main,
        )
        self.api._pin_callback = self.create_pin
        self.api._close_pins_callback = self.close_all_pins
        self.api._on_editor_shown = self.on_editor_shown
        self.api._on_drag_window = self.start_window_drag
        self.api._on_language = self.on_language_changed
        self.api._on_ui_state = self._on_ui_state
        self._capture_shown = False
        self._overlay_hold = None
        # 前端是否已确认「编辑器首帧画好」。未确认前绝不把全屏窗口推到屏幕上；
        # Esc 也据此判断是否要由原生层强制退出，避免白屏卡死退不掉。
        self._editor_ready = False
        self._capture_aborted = False
        self._esc_streak = 0
        self._last_renav = 0.0
        # 设置页状态：用于「在哪个设置页按 F1，截图结束/取消后回到同一个设置页」
        self._settings_open = False
        self._came_from_settings = False
        self._settings_rect = None
        # 兼容旧引用
        self.pin_windows = self.pins
        self.tray = input_sys.TrayManager(on_menu=self.on_tray_menu)
        # 关闭行为：从配置读取（默认最小化到托盘）
        self.minimize_on_close = True

    # ---------- 窗口：只驻留托盘，主窗口永远停在所有显示器之外 ----------
    def _window_hwnd(self):
        if self._hwnd:
            try:
                if _u32.IsWindow(self._hwnd):
                    return self._hwnd
            except Exception:
                pass
        try:
            h = _u32.FindWindowW(None, "LaputaSnap")
        except Exception:
            h = None
        self._hwnd = h or None
        return self._hwnd

    def _hide_from_taskbar(self, hwnd) -> None:
        """不占任务栏、不出现在 Alt+Tab：只保留右下角托盘图标。"""
        ex = _u32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        new_ex = (ex | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW
        if new_ex != ex:
            _u32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, new_ex)

    def _remove_taskbar_tab(self, hwnd) -> None:
        """Shell 侧把窗口从任务栏移除（ITaskbarList::DeleteTab）。

        WinForms 创建窗口时默认带 WS_EX_APPWINDOW，且可能在 Shown 事件里把
        样式加回来；DeleteTab 直接删掉 Shell 的任务栏项，不会被窗口样式覆盖，
        也不改窗口样式，不会打断 WebView2 初始化。
        """
        try:
            import uuid
            ole32 = ctypes.windll.ole32
            ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
            ole32.CoInitializeEx.restype = ctypes.c_long
            ole32.CoCreateInstance.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
                ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
            ]
            ole32.CoCreateInstance.restype = ctypes.c_long

            def _g(s):
                return (ctypes.c_ubyte * 16)(*uuid.UUID(s).bytes_le)

            clsid = _g("56FDF344-FD6D-11D0-958A-006097C9A090")  # CLSID_TaskbarList
            iid = _g("56FDF342-FD6D-11D0-958A-006097C9A090")    # IID_ITaskbarList
            ole32.CoInitializeEx(None, 2)                        # COINIT_APARTMENTTHREADED
            p = ctypes.c_void_p()
            if ole32.CoCreateInstance(ctypes.byref(clsid), None, 23,
                                     ctypes.byref(iid), ctypes.byref(p)) != 0 or not p.value:
                return
            vt = ctypes.cast(p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            # vtable: 0 QI / 1 AddRef / 2 Release / 3 HrInit / 4 AddTab / 5 DeleteTab
            ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vt[3])(p)
            ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.HWND)(vt[5])(p, hwnd)
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vt[2])(p)
        except Exception:
            pass

    def _apply_borderless(self, hwnd) -> None:
        """统一成无系统标题栏的无边框窗口：设置页/编辑层自绘顶栏，不再出现系统关闭按钮。

        幂等：只在样式确实不同时才写，避免启动期反复改窗口样式打断 WebView2 初始化。
        """
        style = _u32.GetWindowLongPtrW(hwnd, GWL_STYLE)
        ex = _u32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        new_style = (style & ~(WS_CAPTION | WS_THICKFRAME)) | WS_POPUP | WS_VISIBLE
        # 截图编辑层会临时加 WS_EX_TOPMOST；回到设置页/主窗口时必须清掉，
        # 否则设置窗口会一直压在其他程序上面（比 z-order 更持久的置顶样式）。
        new_ex = (ex | WS_EX_TOOLWINDOW) & ~(WS_EX_APPWINDOW | WS_EX_TOPMOST)
        if new_style != style:
            _u32.SetWindowLongPtrW(hwnd, GWL_STYLE, new_style)
        if new_ex != ex:
            _u32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, new_ex)
        try:
            _dwm.SetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)
        except Exception:
            pass

    def _park_offscreen(self) -> None:
        """把主窗口挪到虚拟屏幕之外：前台完全看不到任何窗口。"""
        hwnd = self._window_hwnd()
        if not hwnd:
            return
        self._capture_chrome = None
        self._apply_borderless(hwnd)
        vx, vy, vw, _vh = region_overlay.virtual_screen()
        # 不带 SWP_NOZORDER：HWND_NOTOPMOST 才会真正把窗口从置顶组里拿下来
        _u32.SetWindowPos(
            hwnd, HWND_NOTOPMOST, vx + vw + 300, vy + 120, 1280, 820,
            SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )
        self._editor_visible = False
        self._capture_shown = False
        self._editor_ready = False

    def create_main_window(self):
        index = frontend_dir() / "index.html"
        vx, vy, vw, _vh = region_overlay.virtual_screen()
        # 关键：窗口一开始就创建在所有显示器外侧，webview 正常初始化但不显示给用户
        self.window = webview.create_window(
            "LaputaSnap",
            url=index.as_uri(),
            js_api=self.api,
            width=1280,
            height=820,
            x=vx + vw + 300,
            y=vy + 120,
            min_size=(960, 600),
            background_color="#F7F8FA",
            text_select=False,
            confirm_close=False,
            focus=False,
        )
        self.window.events.closing += self.on_closing
        # 页面就绪后再次确认：去掉任务栏入口并保持在屏幕外（不 hide，避免 WebView2 白屏）
        self.window.events.loaded += self.on_window_loaded
        self.api._window = self.window

    def _watch_window_handle(self) -> None:
        """窗口句柄一出现就加托盘属性并挪出屏幕；重复几秒，避免被 WinForms 初始样式覆盖。"""
        hwnd = None
        # 5ms 轮询：窗口一诞生就摘掉任务栏入口，尽量不让 WS_EX_APPWINDOW 有机会
        # 在任务栏上停留（原来 50ms 轮询会留下约 0.14s 的一闪）
        for _ in range(2400):
            hwnd = self._window_hwnd()
            if hwnd:
                break
            time.sleep(0.005)
        if not hwnd:
            return
        self._apply_window_icon(hwnd)
        # 启动瞬间 WinForms 默认带 WS_EX_APPWINDOW，若不先处理，任务栏会先出现
        # 窗口按钮、几秒后才「缩回」托盘。拿到句柄的第一时间就移除任务栏入口，
        # 不要等到 JS 桥检查（最多 4s）结束之后。
        self._hide_from_taskbar(hwnd)
        self._remove_taskbar_tab(hwnd)
        # 确保窗体 Shown 事件触发，pywebview 才会完成 JS 桥注入；
        # 同时别在桥注入期间反复改窗口样式，避免 WebView2 初始化被打断。
        try:
            _u32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
            # Show 可能让 WinForms 重新把窗口登记进任务栏，紧接着再摘一次。
            # 只做 Shell 侧 DeleteTab + 幂等样式修正，不动窗体构造过程，
            # 避免打断 WebView2 初始化（在 pywebview 的 __init__ 里改样式会导致
            # 桥注入线程抛 E_NOINTERFACE，按 F1 起不来选区层）。
            self._hide_from_taskbar(hwnd)
            self._remove_taskbar_tab(hwnd)
            # 启动阶段就把 JS 桥准备好，避免「启动后第一次截图」撞上桥未就绪
            self._ensure_js_bridge(4)
        except Exception as e:
            paths.log(f"启动期 JS 桥检查异常: {e}")
        for _ in range(8):
            if self._editor_visible:
                return
            self._park_offscreen()
            # Shown/loaded 事件可能把窗口重新登记进任务栏，兜底再删一次
            self._remove_taskbar_tab(hwnd)
            time.sleep(0.15)

    def _apply_window_icon(self, hwnd) -> None:
        """任务栏 / Alt+Tab 窗口图标统一使用软件 logo（exe 内嵌图标，开发环境回退到 ico 文件）。"""
        try:
            WM_SETICON = 0x0080
            ICON_SMALL = 0
            ICON_BIG = 1
            IMAGE_ICON = 1
            LR_LOADFROMFILE = 0x0010
            shell32 = ctypes.windll.shell32
            shell32.ExtractIconExW.argtypes = [
                wintypes.LPCWSTR, ctypes.c_int,
                ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p), wintypes.UINT,
            ]
            shell32.ExtractIconExW.restype = wintypes.UINT
            large = small = None
            if getattr(sys, "frozen", False):
                big_icon = ctypes.c_void_p()
                small_icon = ctypes.c_void_p()
                n = shell32.ExtractIconExW(sys.executable, 0, ctypes.byref(big_icon), ctypes.byref(small_icon), 1)
                if not n:
                    large = small = None
                else:
                    large = big_icon.value
                    small = small_icon.value
            if not large:
                ico = Path(__file__).resolve().parents[2] / "src-tauri" / "icons" / "icon.ico"
                if ico.exists():
                    _u32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                                ctypes.c_int, ctypes.c_int, wintypes.UINT]
                    _u32.LoadImageW.restype = wintypes.HANDLE
                    large = _u32.LoadImageW(None, str(ico), IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
                    small = _u32.LoadImageW(None, str(ico), IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
            if large:
                _u32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, int(large))
            if small:
                _u32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, int(small))
        except Exception as e:
            paths.log(f"设置窗口图标失败: {e}")

    def on_window_loaded(self):
        self._park_offscreen()
        hwnd = self._window_hwnd()
        if hwnd:
            self._remove_taskbar_tab(hwnd)

    def show_main(self):
        """托盘/设置入口：把窗口正常显示到屏幕中央（只有用户主动打开才出现）。"""
        hwnd = self._window_hwnd()
        if not hwnd:
            return
        self._capture_chrome = None
        # 无系统标题栏：设置页面自带的顶栏是唯一的标题栏与关闭按钮
        self._apply_borderless(hwnd)
        vx, vy, vw, vh = region_overlay.virtual_screen()
        w, h = 1280, 820
        x = vx + max(0, (vw - w) // 2)
        y = vy + max(0, (vh - h) // 2)
        # 普通窗口：放到非置顶组顶部即可，不再常驻最顶层
        _u32.SetWindowPos(hwnd, HWND_NOTOPMOST, x, y, w, h,
                          SWP_NOACTIVATE | SWP_FRAMECHANGED)
        _u32.ShowWindow(hwnd, SW_SHOW)
        _u32.SetForegroundWindow(hwnd)
        self._editor_visible = True

    def start_window_drag(self):
        """无边框主窗口：由前端顶栏按下鼠标时触发系统原生移动循环。"""
        hwnd = self._window_hwnd()
        if not hwnd:
            return
        try:
            _u32.ReleaseCapture()
            pt = wintypes.POINT()
            _u32.GetCursorPos(ctypes.byref(pt))
            lp = ((pt.y & 0xFFFF) << 16) | (pt.x & 0xFFFF)
            _u32.SendMessageW(hwnd, 0x00A1, 2, lp)
        except Exception as e:
            paths.log(f"拖动窗口异常: {e}")

    def _on_ui_state(self, params: dict) -> None:
        self._settings_open = bool((params or {}).get("settingsOpen", False))
        if not self._settings_open:
            self._came_from_settings = False

    def _restore_settings_view(self):
        """从设置页按 F1 截图结束/取消后：按原位置把设置窗口显示回来，保持原分类页不跳页。"""
        self._came_from_settings = False
        hwnd = self._window_hwnd()
        rect = self._settings_rect
        self._settings_rect = None
        if hwnd:
            self._capture_chrome = None
            self._apply_borderless(hwnd)
            if rect:
                x, y, w, h = rect
            else:
                vx, vy, vw, vh = region_overlay.virtual_screen()
                w, h = 1280, 820
                x = vx + max(0, (vw - w) // 2)
                y = vy + max(0, (vh - h) // 2)
            _u32.SetWindowPos(hwnd, HWND_NOTOPMOST, x, y, w, h,
                              SWP_NOACTIVATE | SWP_FRAMECHANGED)
            _u32.ShowWindow(hwnd, SW_SHOW)
            _u32.SetForegroundWindow(hwnd)
            self._editor_visible = True
        self.eval_js("window.LaputaSnapSettings && window.LaputaSnapSettings.reopenPanel "
                     "&& window.LaputaSnapSettings.reopenPanel()")

    def hide_main(self, params=None):
        """关闭编辑/设置窗口：从设置页截图进来的回到原设置页，否则挪回屏幕外只留托盘。"""
        opts = params if isinstance(params, dict) else {}
        if not opts.get("closeSettings") and self._came_from_settings and self._settings_open:
            self._restore_settings_view()
            return
        self._came_from_settings = False
        self._settings_rect = None
        self._park_offscreen()

    # ---------- 截图编辑层：全屏无边框，截图按原屏幕位置显示 ----------
    def _prepare_capture_layout(self):
        """把主窗口铺成整屏尺寸但暂留在屏外，让前端先把编辑器首帧画好，
        再由 editor_shown 回调移进屏幕显示，避免「选区层消失 → 编辑器显示」之间闪一下。"""
        hwnd = self._window_hwnd()
        if not hwnd:
            return
        if self._capture_chrome is None:
            self._capture_chrome = (
                hwnd, None,
                _u32.GetWindowLongPtrW(hwnd, GWL_STYLE),
                _u32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE),
            )
        self._apply_borderless(hwnd)
        ex = _u32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        _u32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex | WS_EX_TOPMOST | WS_EX_TOOLWINDOW)
        vx, vy, vw, vh = region_overlay.virtual_screen()
        self._capture_shown = False
        self._editor_ready = False
        self._capture_aborted = False
        self._esc_streak = 0
        # 屏外但保持「已显示」状态：WebView2 需要可见窗口才能完成初始化与 JS 执行，
        # 否则 pywebview 的桥注入线程会失败，evaluate_js 一直等到 20s 超时。
        _u32.SetWindowPos(hwnd, HWND_TOPMOST, vx + vw + 400, vy + 120, vw, vh,
                          SWP_NOACTIVATE | SWP_FRAMECHANGED | SWP_SHOWWINDOW)
        _u32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)

    def _show_capture_layout(self):
        hwnd = self._window_hwnd()
        if not hwnd or self._capture_shown or self._capture_aborted:
            self._release_overlay()
            return
        self._capture_shown = True
        vx, vy, vw, vh = region_overlay.virtual_screen()
        _u32.SetWindowPos(hwnd, HWND_TOPMOST, vx, vy, vw, vh,
                          SWP_FRAMECHANGED | SWP_SHOWWINDOW | SWP_NOACTIVATE)
        _u32.ShowWindow(hwnd, SW_SHOW)
        _u32.SetForegroundWindow(hwnd)
        self._editor_visible = True
        # 窗口刚从屏外移入，WebView2 / DWM 提交首帧可能还要一到两帧，
        # 首次截图（合成面未预热）尤其明显。让选区层的冻结画面再垫一小段，
        # 等首帧确实上屏后再撤，避免中间露出一帧空白而「闪一下」。
        def _release_after_first_frame():
            time.sleep(0.15)
            self._release_overlay()
        threading.Thread(target=_release_after_first_frame, daemon=True,
                         name="LaputaSnapOverlayRelease").start()

    def on_editor_shown(self):
        # 前端已确认图片解码并画完首帧，才允许把全屏窗口移入屏幕
        if self._capture_aborted:
            return
        self._editor_ready = True
        self._show_capture_layout()

    def _abort_capture_layout(self, reason: str):
        """首帧未确认 / 注入失败：取消本次截图，绝不把空白全屏窗口留给桌面。"""
        if self._capture_aborted:
            return
        self._capture_aborted = True
        self._editor_ready = False
        self._capture_shown = False
        paths.log(f"取消本次截图（{reason}）")
        self._release_overlay()
        # 一律挪出屏幕回到托盘：桥未就绪时页面交互也不可信，不要留下任何可见空窗口
        self._park_offscreen()
        # 尽力清掉前端残留的编辑层状态（evaluate_js 可能挂起，放到后台线程）
        def _cleanup():
            self.eval_js("document.documentElement.classList.remove('ls-capture');"
                         "var h=document.getElementById('desktopCaptureHost');"
                         "if(h) h.innerHTML='';")
        threading.Thread(target=_cleanup, daemon=True,
                         name="LaputaSnapAbortCleanup").start()

    def _release_overlay(self):
        ov = self._overlay_hold
        self._overlay_hold = None
        if ov is not None:
            try:
                ov.release()
            except Exception:
                pass

    def _restore_capture_layout(self):
        self._park_offscreen()

    # ---------- 真正的桌面截图流程 ----------
    def _include_cursor(self) -> bool:
        try:
            raw = config.load_raw()
            cfg = json.loads(raw) if raw else {}
            return bool((cfg.get("screenshot") or {}).get("showCursor", True))
        except Exception:
            return True

    def begin_capture(self, mode: str):
        """F1 / 托盘 / 前端按钮统一入口：先不弹主窗口。"""
        mode = (mode or "region").lower()
        # 记录截图是否来自设置页（以及窗口位置），结束后原样回到这个设置页
        self._came_from_settings = bool(self._settings_open)
        if self._came_from_settings:
            hwnd = self._window_hwnd()
            if hwnd:
                r = wintypes.RECT()
                if _u32.GetWindowRect(hwnd, ctypes.byref(r)):
                    self._settings_rect = (r.left, r.top,
                                           r.right - r.left, r.bottom - r.top)
        with self._capture_lock:
            # 选区层还活着（含刚按下 F1、窗口尚未创建的一段启动时间）就直接忽略重复触发
            if self.overlay is not None and self.overlay.active:
                paths.log("选区层进行中，忽略重复触发")
                return
            include_cursor = self._include_cursor()

            if mode == "region":
                self._park_offscreen()
                # 区外遮罩与编辑器层共用配置 screenshot.maskOpacity / showMask，
                # 两处亮度一致、切换不跳。默认 maskOpacity=61% ≈ 156/255。
                dim_alpha, show_mask, accent = 156, True, "#2563EB"
                try:
                    cfg = config.get_json()
                    sc = (cfg.get("screenshot") or {})
                    pct = max(0, min(100, int(sc.get("maskOpacity", 61) or 0)))
                    dim_alpha = round(pct * 255 / 100)
                    show_mask = sc.get("showMask", True) is not False
                    ac = str((cfg.get("interface") or {}).get("accentColor") or "")
                    if len(ac) == 7 and ac.startswith("#"):
                        try:
                            int(ac[1:], 16)
                            accent = ac
                        except ValueError:
                            pass
                except Exception:
                    pass
                paths.log(f"启动桌面区域选区 (遮罩 {dim_alpha}/255, 显示={show_mask}, 强调色={accent})")
                self.overlay = region_overlay.RegionOverlay(
                    self.on_region_selected, dim_alpha=dim_alpha, show_mask=show_mask,
                    accent=accent)
                self.overlay.start()
                return

        # 窗口/全屏截图先抓取画面，再隐藏编辑器（窗口模式需保留前台窗口）
        if mode == "window":
            frame = capture.capture_active_window(include_cursor)
        else:  # fullscreen
            frame = capture.capture_screen(None, include_cursor)
        self._park_offscreen()
        rect = {
            "left": int(frame.get("offset_x") or 0),
            "top": int(frame.get("offset_y") or 0),
            "width": int(frame.get("width") or 0),
            "height": int(frame.get("height") or 0),
        }
        self.on_region_selected(rect, frame)

    def on_region_selected(self, rect: dict[str, int] | None, frame: dict | None = None):
        """选区结束（或取消）：用选区阶段冻结的同一帧画面送入编辑器。"""
        if not rect or rect.get("width", 0) < 4 or rect.get("height", 0) < 4:
            # 取消截图：如果是从设置页按的 F1，回到原来的设置页；否则回到托盘
            if self._came_from_settings:
                self._restore_settings_view()
                paths.log("已取消截图（回到设置页）")
            else:
                self._park_offscreen()
                paths.log("已取消截图")
            return
        try:
            if frame is None:
                frame = capture.capture_region(
                    rect["left"], rect["top"], rect["width"], rect["height"],
                    self._include_cursor(),
                )
            payload = {
                "pngBase64": frame.get("png_base64") or frame.get("pngBase64") or "",
                "width": int(frame.get("width") or rect["width"]),
                "height": int(frame.get("height") or rect["height"]),
                "left": int(rect["left"]),
                "top": int(rect["top"]),
                "mode": "region",
            }
            # 显示器列表（物理像素绝对坐标）：前端据此判断选区所在显示器、
            # 以及截图是否位于显示器正中，从而决定菜单栏居中或靠边自适应。
            try:
                payload["monitors"] = capture.list_monitors()
            except Exception:
                payload["monitors"] = []
            # 整屏背景：优先用选区阶段冻结的整帧（和拖拽时看到的一致），否则重新抓一帧
            full_b64 = frame.get("full_png_base64") or ""
            full_w = int(frame.get("full_width") or 0)
            full_h = int(frame.get("full_height") or 0)
            if not full_b64:
                try:
                    full = capture.capture_screen(None, False)
                    full_b64 = full.get("png_base64") or ""
                    full_w = int(full.get("width") or 0)
                    full_h = int(full.get("height") or 0)
                except Exception:
                    full_b64 = ""
            if full_b64:
                payload["fullPngBase64"] = full_b64
                payload["fullWidth"] = full_w
                payload["fullHeight"] = full_h
            # 选区层此刻仍盖着冻结画面：先让窗口在屏外把编辑器首帧画好，
            # 前端画完后回调 editor_shown 再把窗口移入屏幕并释放选区层，切换不闪屏
            self._overlay_hold = self.overlay
            vx, vy, _, _ = region_overlay.virtual_screen()
            payload["screenLeft"] = vx
            payload["screenTop"] = vy
            self._prepare_capture_layout()
            self._inject_editor(payload)

            def _reveal_watchdog():
                # 首帧没确认就取消本次截图：以前这里会强行把窗口推上屏幕，
                # 若 JS 桥未就绪、注入失败，桌面就会被一个空白全屏置顶窗口盖住且 Esc 退不掉。
                deadline = time.time() + 0.9
                while time.time() < deadline and not self._capture_shown:
                    time.sleep(0.02)
                if not self._capture_shown:
                    self._abort_capture_layout("编辑器首帧回调超时")

            threading.Thread(target=_reveal_watchdog, daemon=True,
                             name="LaputaSnapReveal").start()
            paths.log(f"选区截图完成: {rect}")
        except Exception as e:
            paths.log(f"区域截图失败: {e}")
            msg = i18n.t("截图失败：{err}", err=e)
            self.eval_js("window.showToast && window.showToast(" + json.dumps(msg, ensure_ascii=False) + ")")

    def _inject_editor(self, payload: dict):
        """等页面真正就绪后再注入截图；失败自动重试，避免偶发不显示。"""
        def worker():
            script = ("window.LaputaSnapShowEditor && window.LaputaSnapShowEditor("
                      + json.dumps(payload) + ")")
            # pywebview 的桥偶发未就绪（首次启动、窗口一直在屏外时），
            # 此时 evaluate_js 会等满 20s 才抛 "Main window failed to start"。
            # 只等 1.5s，不等就直接取消，避免长时间卡住并让 watchdog 推出白屏。
            try:
                if not self._ensure_js_bridge(1.5):
                    paths.log("JS 桥未就绪，取消本次截图")
                    self._abort_capture_layout("pywebview JS 桥未就绪")
                    return
            except Exception as e:
                paths.log(f"检查 JS 桥异常: {e}")
            last_err = None
            for _ in range(3):
                try:
                    self.window.evaluate_js(script)
                    return
                except Exception as e:
                    last_err = e
                    time.sleep(0.2)
            paths.log(f"注入截图失败: {last_err}")
            self._abort_capture_layout("截图注入失败")
        threading.Thread(target=worker, daemon=True, name="LaputaSnapInject").start()

    def open_settings(self):
        # 只有用户主动打开设置时才把窗口显示到屏幕中央
        self._came_from_settings = False
        self._settings_rect = None
        self.show_main()
        self.eval_js("document.documentElement.classList.remove('ls-capture');"
                     "window.openSettings && window.openSettings()")

    def on_closing(self):
        """关闭主窗口：按配置决定退出或回到托盘（挪出屏幕，不销毁窗口）。"""
        try:
            raw = config.load_raw()
            cfg = json.loads(raw) if raw else {}
            self.minimize_on_close = bool((cfg.get("general") or {}).get("minimizeToTrayOnClose", True))
        except Exception:
            self.minimize_on_close = True
        if self.minimize_on_close:
            self._park_offscreen()
            return False  # 阻止关闭，回到托盘

    def eval_js(self, script: str):
        if not self.window:
            return
        try:
            self.window.evaluate_js(script)
        except Exception as e:
            paths.log(f"evaluate_js 失败: {e}")

    def _try_renavigate(self):
        """WebView2 的 JS 桥注入失败时，重新导航一次让 pywebview 再走一遍初始化。

        pywebview 用 ExecuteScriptAsync + ContinueWith 注入 JS 桥，个别环境下
        该 Task 回调不会执行（CoreWebView2 COM 接口 / pythonnet 线程问题），
        此后所有 evaluate_js 都会等满 20s 失败。重新导航不依赖 JS 执行通道，
        是唯一还能主动触发恢复的动作；带冷却避免反复导航。
        """
        now = time.time()
        if now - self._last_renav < 20:
            return
        self._last_renav = now

        def _nav():
            try:
                url = getattr(self.window, "real_url", None) or (frontend_dir() / "index.html").as_uri()
                self.window.load_url(url)
                paths.log("已重新导航主窗口，尝试恢复 JS 桥")
            except Exception as e:
                paths.log(f"重新导航失败: {e}")
        threading.Thread(target=_nav, daemon=True, name="LaputaSnapRenavigate").start()

    def _ensure_js_bridge(self, timeout: float = 2.5) -> bool:
        """快速确认 pywebview JS 桥可用；未就绪则取消本次截图并尝试自恢复。"""
        ev = getattr(self.window.events, "_pywebviewready", None)
        if ev is None or ev.is_set():
            return True
        if not ev.wait(timeout):
            self._try_renavigate()
            return bool(ev.wait(0.6))
        return True

    # ---------- 动作分发（快捷键 / 托盘） ----------
    def on_action(self, action: str):
        paths.log(f"action: {action}")
        if action in ("region", "fullscreen", "window"):
            self.begin_capture(action)
        elif action == "main":
            self.show_main()
        elif action == "pinRecent":
            self.eval_js("window.pinScreenshot && window.pinScreenshot()")
        elif action == "settings":
            self.open_settings()
        elif action == "cancel":
            if self.overlay is not None and self.overlay.active:
                self.overlay.cancel()
            elif self._capture_shown and not self._editor_ready:
                # 窗口已上屏但前端没确认首帧（白屏 / 桥失效），Esc 必须能退出。
                # 不能只靠前端 KeyboardEvent：前端脚本挂掉时它不会有任何响应。
                self._abort_capture_layout("Esc 强制退出")
            else:
                # 正常编辑层：交给页面处理（编辑层 Esc 关闭、正在输入文字时只取消本次输入）
                self._esc_streak += 1
                self.eval_js("window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}))")
                # 最后一道保险：连按两次 Esc 后前端仍未关掉窗口，说明页面已失去响应，
                # 由原生层直接把窗口挪出屏幕，用户永远不会被全屏窗口困住。
                if self._capture_shown:
                    streak = self._esc_streak
                    def _esc_fallback():
                        time.sleep(0.8)
                        if (self._capture_shown and self._esc_streak >= 2
                                and self._esc_streak == streak):
                            self._abort_capture_layout("Esc 连续无响应，强制退出")
                    threading.Thread(target=_esc_fallback, daemon=True,
                                     name="LaputaSnapEscFallback").start()

    def on_language_changed(self, lang: str):
        """前端切换界面语言：重建托盘菜单，并让后续选区层/对话框使用新语言。"""
        paths.log(f"界面语言切换为: {lang}")
        try:
            self.tray.refresh_menu()
        except Exception as e:
            paths.log(f"刷新托盘菜单失败: {e}")

    def on_tray_menu(self, action: str):
        if action == "exit":
            self.quit()
        elif action == "openFolder":
            output_path = str(paths.pictures_dir())
            try:
                os.startfile(output_path)
            except Exception:
                pass
        else:
            self.on_action(action)

    # ---------- 贴图窗口 ----------
    def create_pin(self, args: dict):
        """创建独立置顶贴图窗口。

        使用原生 Win32 分层窗口（UpdateLayeredWindow）而不是 WebView2：
        贴图只是一张静态位图，由窗口自己持有像素并走系统原生移动循环拖动，
        不存在 WebView2 跟随窗口滞后导致的“起步滚一下 / 停顿闪一下”。
        """
        b64 = args.get("base64Png") or ""
        if not b64:
            return
        # 图片落到临时文件（便于原生窗口用 PIL 读取）
        pin_dir = paths.pin_temp_dir()
        import uuid
        name = f"pin_{uuid.uuid4().hex[:8]}.png"
        img_path = pin_dir / name
        try:
            with open(img_path, "wb") as f:
                f.write(base64.b64decode(b64))
        except Exception as e:
            paths.log(f"贴图写入临时文件失败: {e}")
            return
        try:
            pin = pin_window.NativePin(img_path, args, on_close=self._remove_pin)
        except Exception as e:
            paths.log(f"创建贴图窗口失败: {e}")
            return
        with self._pin_lock:
            self.pins.append(pin)
        pin.start()
        paths.log(f"贴图窗口已创建: {pin.title} {pin.win_w}x{pin.win_h} zoom={pin.zoom:.2f}")

    def _remove_pin(self, pin):
        with self._pin_lock:
            try:
                self.pins.remove(pin)
            except ValueError:
                pass
        try:
            if pin.image_path and os.path.exists(pin.image_path):
                os.remove(pin.image_path)
        except Exception:
            pass

    def close_all_pins(self):
        with self._pin_lock:
            pins = list(self.pins)
        for p in pins:
            try:
                p.close()
            except Exception:
                pass

    # ---------- 生命周期 ----------
    def load_hotkeys(self):
        try:
            raw = config.load_raw()
            cfg = json.loads(raw) if raw else {}
            hk = (cfg.get("control") or {}).get("hotkeys") or dict(input_sys.DEFAULT_HOTKEYS)
            results = self.api.register_hotkeys(hk)
            paths.log("快捷键已注册: " + ", ".join(
                f"{r.get('action')}={r.get('combo')}" for r in results if r.get("ok")
            ))
            for r in results:
                if not r.get("ok"):
                    paths.log(f"快捷键注册失败 {r['action']}: {r['message']}")
        except Exception as e:
            paths.log(f"加载快捷键失败: {e}")

    def quit(self):
        paths.log("退出程序")
        try:
            self.api.hotkeys.unhook_all()
            self.close_all_pins()
            self.tray.stop()
        finally:
            os._exit(0)

    def run(self):
        self.create_main_window()
        self.tray.start()
        # 托盘在后台线程运行
        threading.Thread(target=self.tray.run, daemon=True).start()
        # 主窗口关闭后，快捷键仍需在托盘线程可用；加载快捷键
        self.load_hotkeys()
        # 窗口句柄一出现就立刻加托盘属性并挪出屏幕
        threading.Thread(target=self._watch_window_handle, daemon=True,
                         name="LaputaSnapPark").start()
        # 主窗口始终创建在屏幕外，启动时只驻留托盘；F1 选区完成后才移入屏幕
        webview.start(func=None, debug=False)


def _acquire_single_instance():
    """只允许一个实例驻留托盘，避免重复启动出现两套快捷键/托盘/窗口。"""
    global _SINGLE_INSTANCE_MUTEX
    try:
        k32 = ctypes.windll.kernel32
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        k32.CreateMutexW.restype = ctypes.c_void_p
        handle = k32.CreateMutexW(None, False, "Local\\LaputaSnap_SingleInstance")
        if ctypes.windll.kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
            return False
        _SINGLE_INSTANCE_MUTEX = handle
        return True
    except Exception:
        return True


def _setup_webview_logging():
    """把 pywebview / WebView2 初始化异常写进应用日志，便于定位桥未就绪。"""
    try:
        import logging
        lg = logging.getLogger("pywebview")
        lg.setLevel(logging.WARNING)
        h = logging.FileHandler(paths.log_file(), encoding="utf-8")
        h.setFormatter(logging.Formatter("[%(asctime)s] pywebview %(levelname)s: %(message)s"))
        lg.addHandler(h)
    except Exception:
        pass


def main():
    paths.log("=== LaputaSnap 启动 ===")
    _setup_webview_logging()
    if not _acquire_single_instance():
        paths.log("已有 LaputaSnap 实例在运行，本次启动退出")
        return
    # 必须早于任何窗口/截图调用，保证鼠标坐标与 mss 物理像素一致
    region_overlay.enable_dpi_awareness()
    app = App()
    app.run()


if __name__ == "__main__":
    main()
