"""原生层多语言（托盘菜单、选区层提示、系统对话框、错误信息）。

语言偏好来自配置 interface.language（auto / zh-CN / en-US）。
前端切换语言时会调用 Api.set_language 同步运行时语言并刷新托盘菜单；
未切换时（启动阶段）则按配置解析 auto：中文系统 → 简体中文，其余 → English。
"""
from __future__ import annotations

import ctypes

SOURCE = "zh-CN"
SUPPORTED = ("zh-CN", "en-US")
_runtime: str | None = None

# 原生侧用户可见文案（key 为中文原文，value 为英文）
_STRINGS: dict[str, str] = {
    # ---- 托盘菜单 ----
    "区域截图 (F1)": "Region capture (F1)",
    "全屏截图": "Fullscreen capture",
    "窗口截图": "Window capture",
    "打开主界面": "Open main window",
    "固定最近截图": "Pin last capture",
    "打开设置": "Open settings",
    "打开保存目录": "Open save folder",
    "退出": "Quit",
    # ---- 全局快捷键注册结果 ----
    "由截图界面自行处理": "Handled by the capture UI",
    "与 {combo} 冲突": "Conflicts with {combo}",
    "无法识别该按键": "Unrecognized key combination",
    "快捷键已被系统或其他程序占用": "Hotkey is already in use by Windows or another app",
    # ---- 选区层 / 取色放大镜 ----
    "LaputaSnap 截图": "LaputaSnap Capture",
    "已复制颜色值": "Color copied",
    "按 C 复制颜色值": "Press C to copy color",
    "按 Shift 切换 RGB/HEX": "Press Shift to switch RGB/HEX",
    "移动鼠标识别窗口，点击选中   ·   按住拖动自由框选   ·   右键 / Esc 取消":
        "Move to highlight a window, click to select   ·   Drag to select freely   ·   Right-click / Esc to cancel",
    # ---- 输出 / 剪贴板 / 对话框 ----
    "图片尺寸无效": "Invalid image size",
    "打开剪贴板失败（可能被其他程序占用）": "Failed to open the clipboard (it may be in use by another app)",
    "分配剪贴板内存失败": "Failed to allocate clipboard memory",
    "写入剪贴板失败": "Failed to write to the clipboard",
    "选择保存目录": "Choose save folder",
    # ---- OCR ----
    "仅支持 Windows 系统内置 OCR": "Only the built-in Windows OCR engine is supported",
    "Windows 内置 OCR 可用": "Windows built-in OCR is available",
    "Windows 内置 OCR 可用（{langs}）": "Windows built-in OCR is available ({langs})",
    "未检测到可用的 Windows OCR 语言包，请在 系统设置 → 时间和语言 → 语言 中安装中文/英文语言包":
        "No Windows OCR language pack is available. Install a Chinese or English language pack in "
        "Settings → Time & language → Language.",
    "未检测到可用的 Windows OCR 语言包": "No Windows OCR language pack is available",
    "OCR 引擎不可用": "OCR engine is unavailable",
    "没有可识别的图片": "No image to recognize",
    "识别失败": "Recognition failed",
    "OCR 识别超时": "OCR recognition timed out",
    "OCR 识别失败: {err}": "OCR failed: {err}",
    # ---- 主进程 / API ----
    "截图失败：{err}": "Capture failed: {err}",
    "更新服务尚未配置，未接入真实更新服务前不会显示版本检查结果。":
        "The update service is not configured yet. No version check results are shown until a real update service is connected.",
    "OCR 引擎检测失败：{err}": "Failed to check OCR engine: {err}",
    "图片数据无效": "Invalid image data",
    # ---- 显示器 ----
    "显示器 {i}": "Display {i}",
}


def system_lang() -> str:
    """按 Windows 显示语言决定默认语言：中文 → 简体中文，其余 → English。"""
    try:
        langid = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
        if (langid & 0x3FF) == 0x04:      # LANG_CHINESE primary language id
            return "zh-CN"
    except Exception:
        pass
    return "en-US"


def resolve(pref: str | None) -> str:
    if pref in SUPPORTED:
        return pref  # type: ignore[return-value]
    return system_lang()


def _config_pref() -> str:
    try:
        from . import config
        data = config.get_json()
        return str((data.get("interface") or {}).get("language") or "auto")
    except Exception:
        return "auto"


def get_lang() -> str:
    if _runtime in SUPPORTED:
        return _runtime  # type: ignore[return-value]
    return resolve(_config_pref())


def set_language(lang: str | None) -> str:
    """设置运行时语言（由前端切换语言时调用）；返回生效的语言代码。"""
    global _runtime
    if lang in SUPPORTED:
        _runtime = lang  # type: ignore[assignment]
    else:
        _runtime = None
    return get_lang()


def t(text: str, **kwargs) -> str:
    """翻译一条原生文案；zh-CN 时原样返回。"""
    out = text if get_lang() == SOURCE else _STRINGS.get(text, text)
    if kwargs:
        try:
            return out.format(**kwargs)
        except Exception:
            return out
    return out


def has(text: str) -> bool:
    return text in _STRINGS


def all_keys() -> list[str]:
    return list(_STRINGS.keys())
