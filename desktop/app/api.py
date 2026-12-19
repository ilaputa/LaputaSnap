"""JS 桥接 API：方法名与前端 window.LaputaSnapNative 的 invoke 命令一一对应。

pywebview 会把 JS 传来的对象作为单个 params 参数传入，因此所有方法统一
def method(self, params=None) 形态，内部从 params 取字段。
"""
from __future__ import annotations

from typing import Any

from . import capture, config, i18n, input_sys, ocr, output, paths

VERSION = "2.1.8"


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
        return {"available": False, "configured": False,
                "message": i18n.t("更新服务尚未配置，未接入真实更新服务前不会显示版本检查结果。")}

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
