"""系统输入：全局快捷键（keyboard）、系统托盘（pystray）、开机启动、关闭到托盘策略。"""
from __future__ import annotations

import sys
import threading
import winreg
from pathlib import Path
from typing import Any, Callable

from . import i18n, paths

# action -> 快捷键字符串
DEFAULT_HOTKEYS = {
    "region": "F1",
    "fullscreen": "ctrl+shift+f",
    "window": "ctrl+shift+w",
    "main": "ctrl+shift+l",
    "pinRecent": "ctrl+shift+p",
    "cancel": "esc",
}


def normalize_combo(combo: str) -> str:
    """前端 'Ctrl+Shift+A' -> keyboard 库 'ctrl+shift+a'；'F1' -> 'f1'。"""
    parts = [p.strip() for p in (combo or "").split("+") if p.strip()]
    mapping = {"control": "ctrl", "ctrl": "ctrl", "shift": "shift",
               "alt": "alt", "win": "win", "super": "win", "meta": "win",
               "esc": "esc", "escape": "esc", "space": "space"}
    out = [mapping.get(p.lower(), p.lower()) for p in parts]
    return "+".join(out)


MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

_MOD_KEYS = {
    "ctrl": MOD_CONTROL, "control": MOD_CONTROL,
    "shift": MOD_SHIFT, "alt": MOD_ALT,
    "win": MOD_WIN, "super": MOD_WIN, "meta": MOD_WIN,
}

_NAMED_VK = {
    "esc": 0x1B, "escape": 0x1B, "space": 0x20, "spacebar": 0x20,
    "tab": 0x09, "enter": 0x0D, "return": 0x0D, "backspace": 0x08,
    "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "ins": 0x2D,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "printscreen": 0x2C, "prtsc": 0x2C, "pause": 0x13, "capslock": 0x14,
    "-": 0xBD, "=": 0xBB, ",": 0xBC, ".": 0xBE, "/": 0xBF,
    ";": 0xBA, "'": 0xDE, "[": 0xDB, "]": 0xDD, "\\": 0xDC, "`": 0xC0,
}


def _key_to_vk(token: str):
    t = (token or "").strip().lower()
    if not t:
        return None
    if t in _NAMED_VK:
        return _NAMED_VK[t]
    if len(t) >= 2 and t[0] == "f" and t[1:].isdigit():
        n = int(t[1:])
        if 1 <= n <= 24:
            return 0x70 + n - 1
    if len(t) == 1 and ("a" <= t <= "z" or "0" <= t <= "9"):
        return ord(t.upper())
    return None


def parse_combo(combo: str):
    """把 'ctrl+shift+f' / 'f1' 解析成 Win32 RegisterHotKey 的 (modifiers, vk)。"""
    parts = [p.strip().lower() for p in (combo or "").split("+") if p.strip()]
    if not parts:
        return None
    mods = 0
    for p in parts[:-1]:
        m = _MOD_KEYS.get(p)
        if m is None:
            return None
        mods |= m
    vk = _key_to_vk(parts[-1])
    if vk is None:
        return None
    return mods, vk


class HotkeyManager:
    """全局快捷键：走 Win32 RegisterHotKey（系统级热键）。

    与第三方 keyboard 库的「监听但不拦截」不同，RegisterHotKey 注册的按键会被系统
    直接消费掉，前台程序（如 Edge 的 F1 帮助）收不到该按键，不会再被连带触发。
    """

    def __init__(self, on_action: Callable[[str], None]):
        self.on_action = on_action
        self.registered: dict[str, str] = {}
        self._lock = threading.Lock()
        self._reg_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._tid = 0

    def _stop_thread(self) -> None:
        th = self._thread
        tid = self._tid
        self._thread = None
        self._tid = 0
        if th is not None and th.is_alive():
            try:
                if tid:
                    import ctypes
                    ctypes.windll.user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
            except Exception:
                pass
            th.join(timeout=1.0)

    def _loop(self, items, results, ready) -> None:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.UnregisterHotKey.restype = wintypes.BOOL
        user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
        user32.PeekMessageW.restype = wintypes.BOOL
        user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        user32.GetMessageW.restype = ctypes.c_int

        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self._tid = int(kernel32.GetCurrentThreadId())

        id_map: dict[int, str] = {}
        ids: list[int] = []
        seen: dict[str, str] = {}
        with self._lock:
            self.registered.clear()
        for action, combo in items:
            # Esc 由选区层/编辑器自己处理，不能注册成全局热键（否则整个系统的 Esc 都会被吞掉）
            if action == "cancel" or combo == "esc":
                results.append({"action": action, "combo": combo, "ok": True,
                                "message": i18n.t("由截图界面自行处理")})
                continue
            if combo in seen:
                results.append({"action": action, "combo": combo, "ok": False,
                                "message": i18n.t("与 {combo} 冲突", combo=seen[combo])})
                continue
            parsed = parse_combo(combo)
            if not parsed:
                results.append({"action": action, "combo": combo, "ok": False,
                                "message": i18n.t("无法识别该按键")})
                continue
            mods, vk = parsed
            hid = len(ids) + 1
            ok = bool(user32.RegisterHotKey(None, hid, mods | MOD_NOREPEAT, vk))
            if ok:
                id_map[hid] = action
                ids.append(hid)
                seen[combo] = action
                with self._lock:
                    self.registered[action] = combo
                results.append({"action": action, "combo": combo, "ok": True, "message": ""})
            else:
                results.append({"action": action, "combo": combo, "ok": False,
                                "message": i18n.t("快捷键已被系统或其他程序占用")})
        ready.set()
        try:
            while True:
                r = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if r <= 0:
                    break
                if msg.message == WM_HOTKEY:
                    action = id_map.get(int(msg.wParam))
                    if action:
                        self._fire(action)
        finally:
            for hid in ids:
                try:
                    user32.UnregisterHotKey(None, hid)
                except Exception:
                    pass

    def register_all(self, map_data: dict[str, Any]) -> list[dict[str, str]]:
        with self._reg_lock:
            self._stop_thread()
            items: list[tuple[str, str]] = []
            for action, combo_val in (map_data or {}).items():
                combo = normalize_combo(str(combo_val or ""))
                if not combo:
                    continue
                items.append((action, combo))
            results: list[dict[str, str]] = []
            ready = threading.Event()
            th = threading.Thread(target=self._loop, args=(items, results, ready),
                                  daemon=True, name="LaputaSnapHotkeys")
            self._thread = th
            th.start()
            ready.wait(2.0)
            return results

    def _fire(self, action: str) -> None:
        try:
            self.on_action(action)
        except Exception as e:
            paths.log(f"快捷键回调失败 {action}: {e}")

    def unhook_all(self) -> None:
        with self._reg_lock:
            self._stop_thread()
            with self._lock:
                self.registered.clear()


class TrayManager:
    def __init__(self, on_menu: Callable[[str], None]):
        self.on_menu = on_menu
        self.icon = None

    def _load_icon_image(self):
        """托盘图标：优先使用托盘专用深色放大版（适配浅色任务栏），缺失时回退标准 logo。"""
        from PIL import Image, ImageDraw

        def _candidates(name):
            out = []
            try:
                out.append(paths.resource_path(f"frontend/assets/{name}"))
            except Exception:
                pass
            try:
                out.append(str(paths.app_dir() / "frontend" / "assets" / name))
            except Exception:
                pass
            out.append(str(Path(__file__).resolve().parents[2] / "frontend" / "assets" / name))
            return out

        for name in ("tray.png", "logo.png"):
            for cand in _candidates(name):
                try:
                    if cand and Path(cand).exists():
                        im = Image.open(cand).convert("RGBA")
                        # 托盘实际显示 16~24px，按目标尺寸高质量缩放，避免糊成一团
                        return im.resize((48, 48), Image.LANCZOS)
                except Exception as e:
                    paths.log(f"加载托盘图标失败 {cand}: {e}")
        # 资源缺失时的兜底：按新标识配色重绘（石墨蓝灰叶片 + 工业橙三角）
        graphite = (42, 49, 64, 255)   # #2A3140
        orange = (255, 90, 31, 255)    # #FF5A1F
        img = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.polygon([(24, 6), (36, 24), (12, 24)], fill=orange)
        d.polygon([(6, 26), (20, 42), (20, 26)], fill=graphite)
        d.polygon([(24, 28), (42, 28), (42, 40)], fill=graphite)
        return img

    def start(self) -> None:
        import pystray

        img = self._load_icon_image()
        self._pystray = pystray
        self.icon = pystray.Icon("LaputaSnap", img, "LaputaSnap", self._build_menu())

    def _startup_checked(self, item=None) -> bool:
        return bool(get_startup().get("enabled"))

    def _toggle_startup(self, icon=None, item=None) -> None:
        """托盘菜单直接切换开机自启（写 HKCU\\...\\Run 并回读校验）。"""
        target = not self._startup_checked()
        ok = set_startup(target)
        paths.log(f"托盘切换开机自动启动: {target} -> {'成功' if ok else '失败'}")
        self.refresh_menu()

    def _build_menu(self):
        """按当前界面语言生成托盘菜单（切换语言后通过 refresh_menu 重建）。"""
        pystray = self._pystray
        return pystray.Menu(
            pystray.MenuItem(i18n.t("区域截图 (F1)"), lambda: self.on_menu("region")),
            pystray.MenuItem(i18n.t("全屏截图"), lambda: self.on_menu("fullscreen")),
            pystray.MenuItem(i18n.t("窗口截图"), lambda: self.on_menu("window")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(i18n.t("打开主界面"), lambda: self.on_menu("main")),
            pystray.MenuItem(i18n.t("固定最近截图"), lambda: self.on_menu("pinRecent")),
            pystray.MenuItem(i18n.t("打开设置"), lambda: self.on_menu("settings")),
            pystray.MenuItem(i18n.t("开机自动启动"), self._toggle_startup,
                             checked=self._startup_checked),
            pystray.MenuItem(i18n.t("打开保存目录"), lambda: self.on_menu("openFolder")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(i18n.t("退出"), lambda: self.on_menu("exit")),
        )

    def refresh_menu(self) -> None:
        """界面语言切换后重建托盘菜单文案（线程安全：pystray 支持从外部更新菜单）。"""
        try:
            if self.icon is not None and hasattr(self, "_pystray"):
                self.icon.menu = self._build_menu()
                self.icon.update_menu()
        except Exception as e:
            paths.log(f"刷新托盘菜单失败: {e}")

    def run(self) -> None:
        if self.icon:
            self.icon.run()

    def stop(self) -> None:
        if self.icon:
            try:
                self.icon.stop()
            except Exception:
                pass


def _startup_command() -> str:
    """开机自启要执行的命令行：打包后指向 exe 本体，源码运行时带 run.py。"""
    exe = sys.executable
    if getattr(sys, "frozen", False):
        return f'"{exe}"'
    from pathlib import Path
    run_py = Path(__file__).resolve().parent.parent / "run.py"
    if run_py.exists():
        return f'"{exe}" "{run_py}"'
    return f'"{exe}"'


def get_startup() -> dict:
    """查询当前 HKCU Run 中 LaputaSnap 的自启状态及实际命令。"""
    expected = _startup_command()
    command = ""
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Run",
                             0, winreg.KEY_READ)
        try:
            command, _ = winreg.QueryValueEx(key, "LaputaSnap")
        finally:
            winreg.CloseKey(key)
    except FileNotFoundError:
        command = ""
    except Exception as e:
        paths.log(f"读取开机启动失败: {e}")
    return {
        "enabled": bool(command),
        "command": str(command or ""),
        "expected": expected,
        "matches": bool(command) and str(command).strip().lower() == expected.strip().lower(),
    }


def set_startup(enabled: bool) -> bool:
    """写入/删除 HKCU Run 启动项，并在写入后回读校验，返回是否真正生效。"""
    try:
        key = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,
                                 r"Software\Microsoft\Windows\CurrentVersion\Run",
                                 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE)
    except Exception as e:
        paths.log(f"打开开机启动注册表失败: {e}")
        return False
    try:
        if enabled:
            cmd = _startup_command()
            winreg.SetValueEx(key, "LaputaSnap", 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, "LaputaSnap")
            except FileNotFoundError:
                pass
        # 回读校验，避免“点了开关但系统没写进去”
        try:
            if enabled:
                saved, _ = winreg.QueryValueEx(key, "LaputaSnap")
                ok = str(saved).strip().lower() == _startup_command().strip().lower()
            else:
                try:
                    winreg.QueryValueEx(key, "LaputaSnap")
                    ok = False
                except FileNotFoundError:
                    ok = True
        except Exception as e:
            paths.log(f"校验开机启动失败: {e}")
            ok = False
        if not ok:
            paths.log(f"开机启动写入未生效 enabled={enabled}")
        return ok
    except Exception as e:
        paths.log(f"开机启动设置失败: {e}")
        return False
    finally:
        winreg.CloseKey(key)
