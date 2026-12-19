"""原生层多语言（托盘菜单、选区层提示、系统对话框、错误信息）。

语言偏好来自配置 interface.language（auto 或下列 16 种语言代码之一）。
前端切换语言时调用 Api.set_language 同步运行时语言并刷新托盘菜单；
未切换时（启动阶段）按配置解析 auto：按 Windows 显示语言匹配对应语种。

显示名只写语言本名，不区分国家/地区：pt-PT 为葡萄牙葡语，zh-TW 为繁体中文。
"""
from __future__ import annotations

import ctypes
import json
import re
import sys
from pathlib import Path

SOURCE = "zh-CN"
SUPPORTED = (
    "zh-CN", "en-US", "ja-JP", "ko-KR", "de-DE", "fr-FR", "es-ES", "it-IT",
    "pt-PT", "nl-NL", "pl-PL", "ru-RU", "tr-TR", "vi-VN", "id-ID", "zh-TW",
)
_runtime: str | None = None

# 原生侧用户可见文案，按语言存放在同目录的 i18n_native.json（键为中文原文）。
def _load_strings() -> dict[str, dict[str, str]]:
    here = Path(__file__).with_name("i18n_native.json")
    candidates = [here]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "app" / "i18n_native.json")
        candidates.append(Path(meipass) / "i18n_native.json")
    for path in candidates:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
    return {"en-US": {}}


_STRINGS: dict[str, dict[str, str]] = _load_strings()

# Windows 主语言 ID → 语言代码；中文再按子语言区分繁简。
_LANGID_MAP = {
    0x09: "en-US", 0x07: "de-DE", 0x0C: "fr-FR", 0x0A: "es-ES",
    0x10: "it-IT", 0x16: "pt-PT", 0x13: "nl-NL", 0x15: "pl-PL",
    0x19: "ru-RU", 0x1F: "tr-TR", 0x2A: "vi-VN", 0x21: "id-ID",
    0x11: "ja-JP", 0x12: "ko-KR",
}
_TOKEN_RE = re.compile(r"\{[^{}]+\}")


def _match_tag(tag: str | None) -> str | None:
    """把 BCP-47 标签映射到受支持的语言代码。"""
    if not tag:
        return None
    s = str(tag).replace("_", "-").lower()
    parts = s.split("-")
    primary = parts[0]
    if primary == "zh":
        if "hant" in parts or any(p in parts for p in ("tw", "hk", "mo")):
            return "zh-TW"
        return "zh-CN"
    if primary == "pt":
        return "pt-PT"
    for code in SUPPORTED:
        if code.lower() == s:
            return code
    for code in SUPPORTED:
        if code.split("-")[0].lower() == primary:
            return code
    return None


def system_lang() -> str:
    """按 Windows 显示语言决定默认语言；中文按繁简区分。"""
    try:
        langid = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
        primary = langid & 0x3FF
        if primary == 0x04:                       # LANG_CHINESE
            sublang = (langid >> 10) & 0x3F
            return "zh-TW" if sublang in (0x03, 0x04) else "zh-CN"
        if primary in _LANGID_MAP:
            return _LANGID_MAP[primary]           # type: ignore[return-value]
    except Exception:
        pass
    return "en-US"


def resolve(pref: str | None) -> str:
    if pref in SUPPORTED:
        return pref  # type: ignore[return-value]
    if pref and pref not in ("auto", "system"):
        hit = _match_tag(pref)
        if hit:
            return hit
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
    """设置运行时语言（前端切换语言时调用）；返回生效的语言代码。"""
    global _runtime
    _runtime = resolve(lang) if lang and lang not in ("auto", "system") else None
    return get_lang()


def t(text: str, **kwargs) -> str:
    """翻译一条原生文案；zh-CN 时原样返回，缺失时回退英文。"""
    lang = get_lang()
    if lang == SOURCE:
        out = text
    else:
        table = _STRINGS.get(lang, {})
        out = table.get(text) or _STRINGS.get("en-US", {}).get(text, text)
    if kwargs:
        try:
            return out.format(**kwargs)
        except Exception:
            return out
    return out


def has(text: str) -> bool:
    return any(text in table for table in _STRINGS.values())


def all_keys() -> list[str]:
    return list(_STRINGS.get("en-US", {}).keys())
