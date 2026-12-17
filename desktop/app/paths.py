"""数据路径解析：区分安装版与绿色版。

绿色版判定：程序目录下存在 `portable` 标记文件，或程序目录不可写时回退。
安装版：所有用户数据写入 %LOCALAPPDATA%\\LaputaSnap，绝不写入 Program Files。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def is_portable() -> bool:
    try:
        base = Path(sys.executable).parent
    except Exception:
        base = Path.cwd()
    # 开发环境：脚本自身目录
    if getattr(sys, "frozen", False) is False:
        base = Path(__file__).resolve().parent.parent
    marker = base / "portable"
    if marker.exists():
        return True
    # 程序目录可写且非 Program Files → 视为绿色版
    try:
        writable = os.access(base, os.W_OK)
    except Exception:
        writable = False
    in_program_files = "program files" in str(base).lower()
    return writable and not in_program_files and getattr(sys, "frozen", False)


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def data_root() -> Path:
    """返回用户数据根目录。"""
    if is_portable():
        root = app_dir() / "data"
    else:
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        root = Path(local) / "LaputaSnap"
    try:
        root.mkdir(parents=True, exist_ok=True)
    except Exception:
        # 绿色版目录不可写 → 回退用户目录
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        root = Path(local) / "LaputaSnap"
        root.mkdir(parents=True, exist_ok=True)
    return root


def config_file() -> Path:
    return data_root() / "settings.json"


def history_file() -> Path:
    return data_root() / "history.json"


def log_file() -> Path:
    return data_root() / "laputasnap.log"


def pictures_dir() -> Path:
    """默认截图保存目录：Pictures\\LaputaSnap。"""
    try:
        import ctypes
        from ctypes import wintypes
        buf = ctypes.create_unicode_buffer(260)
        # CSIDL_MYPICTURES = 0x0027
        ctypes.windll.shell32.SHGetFolderPathW(None, 0x0027, None, 0, buf)
        pics = Path(buf.value) if buf.value else (Path.home() / "Pictures")
    except Exception:
        pics = Path.home() / "Pictures"
    out = pics / "LaputaSnap"
    try:
        out.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    return out


def pin_temp_dir() -> Path:
    d = data_root() / "pins"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    return d


def resource_path(rel: str) -> str:
    """PyInstaller 打包后资源路径。"""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return str(Path(sys._MEIPASS) / rel)
    return str(app_dir() / rel)


def log(msg: str) -> None:
    try:
        with open(log_file(), "a", encoding="utf-8") as f:
            from datetime import datetime
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")
    except Exception:
        pass
