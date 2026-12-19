"""JS 桥接 API：方法名与前端 window.LaputaSnapNative 的 invoke 命令一一对应。

pywebview 会把 JS 传来的对象作为单个 params 参数传入，因此所有方法统一
def method(self, params=None) 形态，内部从 params 取字段。
"""
from __future__ import annotations

import json as _json
import re as _re
import urllib.error as _urllib_error
import urllib.request as _urllib_request
from typing import Any

from . import capture, config, i18n, input_sys, ocr, output, paths

VERSION = "2.3.1"
# 更新源：GitHub 最新 release。tag 形如 v2.3.0。
UPDATE_API = "https://api.github.com/repos/ilaputa/LaputaSnap/releases/latest"
UPDATE_PAGE = "https://github.com/ilaputa/LaputaSnap/releases/latest"


def _parse_ver(tag: str) -> tuple[int, ...]:
    """把 v2.3.0 / 2.3.0-beta 之类解析成可比较的整数元组。"""
    nums = _re.findall(r"\d+", tag or "")
    return tuple(int(n) for n in nums[:3]) if nums else (0,)


def _fetch_latest_release() -> dict[str, Any]:
    """同步请求 GitHub 最新 release（短超时），返回 {tag, name, url, html_url, body}。"""
    req = _urllib_request.Request(
        UPDATE_API,
        headers={"Accept": "application/vnd.github+json",
                 "User-Agent": "LaputaSnap-UpdateChecker"},
    )
    with _urllib_request.urlopen(req, timeout=6) as resp:
        data = _json.loads(resp.read().decode("utf-8", "replace"))
    return {
        "tag": data.get("tag_name") or "",
        "name": data.get("name") or "",
        "html_url": data.get("html_url") or UPDATE_PAGE,
        "published_at": data.get("published_at") or "",
    }


class Api:
    def __init__(self, on_hotkey_action, on_exit, on_show_main, on_open_settings,
                 on_begin_capture=None, on_close_editor=None):
        self._on_hotkey_action = on_hotkey_action
        self._on_exit = on_exit
        self._on_show_main = on_show_main
        self._on_open_settings = on_open_settings
        self._on_begin_capture = on_begin_capture
        self._on_close_editor = on_close_editor
        self.hotkeys = input_sys.HotkeyManager(on_hotkey_action)

    # ---------- 设置中心 ----------
    def get_config(self, params=None) -> str:
        raw = config.load_raw()
        return raw if raw is not None else "{}"

    def set_config(self, params=None) -> bool:
        return config.write_raw((params or {}).get("raw", ""))

    def clear_recent(self, params=None) -> bool:
        output.clear_history()
        return True

    def open_external(self, params=None) -> bool:
        output.open_external((params or {}).get("url", ""))
        return True

    def open_path(self, params=None) -> bool:
        output.open_path((params or {}).get("path"))
        return True

    def browse_dir(self, params=None) -> str | None:
        return output.browse_dir()

    def get_paths(self, params=None) -> dict[str, str]:
        return {
            "pictures": str(paths.pictures_dir()),
            "data": str(paths.data_root()),
            "config": str(paths.config_file()),
            "logs": str(paths.log_file()),
            "portable": "1" if paths.is_portable() else "0",
        }

    def get_version(self, params=None) -> str:
        return VERSION

    def check_update(self, params=None) -> dict[str, Any]:
        """从 GitHub Releases 拉取最新版本并与本地比对。失败时给出可理解的提示，不抛异常。"""
        channel = str((params or {}).get("channel") or "stable").lower()
        try:
            latest = _fetch_latest_release()
            tag = latest["tag"]
            if not tag:
                raise ValueError("empty tag")
            latest_v = _parse_ver(tag)
            local_v = _parse_ver(VERSION)
            available = latest_v > local_v
            if available:
                msg = i18n.t("发现新版本 {tag}，当前 {ver}。可前往 GitHub 下载更新。",
                             tag=tag, ver=VERSION)
            else:
                msg = i18n.t("已是最新版本 {ver}。", ver=VERSION)
            return {
                "available": available,
                "configured": True,
                "current": VERSION,
                "latest": tag,
                "name": latest["name"],
                "url": latest["html_url"],
                "publishedAt": latest["published_at"],
                "message": msg,
            }
        except _urllib_error.HTTPError as e:
            paths.log(f"检查更新 HTTP 错误: {e.code}")
            return {"available": False, "configured": True, "error": True,
                    "message": i18n.t("检查更新失败：服务器返回 {code}，请稍后重试。",
                                      code=e.code)}
        except Exception as e:
            paths.log(f"检查更新失败: {e}")
            return {"available": False, "configured": True, "error": True,
                    "message": i18n.t("检查更新失败：无法连接网络，请检查网络后重试。")}

    def set_startup(self, params=None) -> bool:
        return input_sys.set_startup(bool((params or {}).get("enabled", False)))

    def get_startup(self, params=None) -> dict[str, Any]:
        return input_sys.get_startup()

    def set_language(self, params=None) -> str:
        """前端切换界面语言：同步原生层（托盘菜单 / 选区层提示 / 对话框）并刷新托盘。"""
        lang = i18n.set_language((params or {}).get("lang"))
        cb = getattr(self, "_on_language", None)
        if cb:
            try:
                cb(lang)
            except Exception as e:
                paths.log(f"语言切换回调失败: {e}")
        return lang

    # ---------- 截图 ----------
    def list_monitors(self, params=None) -> list[dict[str, Any]]:
        return capture.list_monitors()

    def begin_capture(self, params=None) -> bool:
        """启动真正的桌面截图流程（区域/全屏/窗口）。"""
        mode = (params or {}).get("mode", "region")
        if self._on_begin_capture:
            self._on_begin_capture(mode)
            return True
        return False

    def capture_screen(self, params=None) -> dict[str, Any]:
        params = params or {}
        # 截图瞬间隐藏软件窗口，避免把软件自己截进画面（真实截图软件的标准做法）
        win = getattr(self, "_window", None)
        if win:
            try:
                win.hide()
            except Exception:
                pass
        import time
        time.sleep(0.25)  # 让 Windows 重绘桌面
        try:
            return capture.capture_screen(params.get("monitorHandle"),
                                          bool(params.get("includeCursor", True)))
        finally:
            # 截图后恢复窗口；前端会立即把捕获帧铺满作为截图覆盖层
            if win:
                try:
                    win.show()
                except Exception:
                    pass

    # ---------- 输出 ----------
    def save_image(self, params=None) -> str:
        return output.save_image(params or {})

    def copy_image(self, params=None) -> bool:
        output.copy_image_to_clipboard((params or {}).get("base64Png", ""))
        return True

    def list_history(self, params=None) -> list[dict[str, Any]]:
        return output.list_history()

    def delete_history(self, params=None) -> bool:
        params = params or {}
        output.delete_history_entry(params.get("path", ""), bool(params.get("deleteFile", False)))
        return True

    # ---------- 贴图 ----------
    def pin_image(self, params=None) -> bool:
        cb = getattr(self, "_pin_callback", None)
        if cb:
            cb(params or {})
            return True
        return False

    def close_all_pins(self, params=None) -> bool:
        cb = getattr(self, "_close_pins_callback", None)
        if cb:
            cb()
        return True

    # ---------- OCR（Windows 内置离线 OCR） ----------
    def ocr_status(self, params=None) -> dict[str, Any]:
        try:
            return ocr.status()
        except Exception as e:
            return {"available": False, "message": i18n.t("OCR 引擎检测失败：{err}", err=e)}

    def run_ocr(self, params=None) -> str:
        import base64
        params = params or {}
        b64 = params.get("base64Png") or ""
        if b64.startswith("data:"):
            b64 = b64.split(",", 1)[-1]
        try:
            raw = base64.b64decode(b64)
        except Exception:
            raise RuntimeError(i18n.t("图片数据无效"))
        return ocr.recognize(raw, params.get("language") or "mixed")

    # ---------- 快捷键 / 托盘 ----------
    def register_hotkeys(self, params=None) -> list[dict[str, str]]:
        params = params or {}
        # 前端传 { map: {...} }
        m = params.get("map") if "map" in params else params
        return self.hotkeys.register_all(m or {})

    def trigger_action(self, params=None) -> bool:
        self._on_hotkey_action((params or {}).get("action", ""))
        return True

    def show_main(self, params=None) -> bool:
        self._on_show_main()
        return True

    def open_settings(self, params=None) -> bool:
        self._on_open_settings()
        return True

    def close_editor(self, params=None) -> bool:
        """复制/保存/Esc 后隐藏编辑窗口；从设置页进来的则回到原设置页。"""
        if self._on_close_editor:
            self._on_close_editor(params or {})
        return True

    def ui_state(self, params=None) -> bool:
        """前端上报界面状态（例如设置页是否打开），用于 F1 截图后恢复原页面。"""
        cb = getattr(self, "_on_ui_state", None)
        if cb:
            cb(params or {})
        return True

    def editor_shown(self, params=None) -> bool:
        """前端截图标注层首帧已经画好：把窗口移入屏幕并撤掉选区层。"""
        cb = getattr(self, "_on_editor_shown", None)
        if cb:
            cb()
        return True

    def drag_window(self, params=None) -> bool:
        """无边框主窗口：由设置页顶栏触发系统原生拖动。"""
        cb = getattr(self, "_on_drag_window", None)
        if cb:
            cb()
        return True

    def exit_app(self, params=None) -> bool:
        self._on_exit()
        return True
