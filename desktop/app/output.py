"""输出与剪贴板：保存 PNG/JPG/WebP、文件名冲突序号、系统剪贴板写图、历史记录。"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import subprocess
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image

from . import i18n

from . import paths

ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_filename(name: str) -> str:
    return ILLEGAL.sub("_", (name or "")).strip(" .")


def _unique_path(directory: Path, filename: str) -> Path:
    """不覆盖已有文件：冲突时追加 (1)(2)...。"""
    stem, ext = os.path.splitext(filename)
    candidate = directory / filename
    i = 1
    while candidate.exists():
        candidate = directory / f"{stem} ({i}){ext}"
        i += 1
    return candidate


def save_image(args: dict[str, Any]) -> str:
    b64 = args.get("base64Png") or ""
    directory = Path(args.get("dir") or str(paths.pictures_dir()))
    filename = sanitize_filename(args.get("finalFilename") or "LaputaSnap.png")
    fmt = (args.get("format") or "png").lower()
    quality = int(args.get("quality") or 90)

    directory.mkdir(parents=True, exist_ok=True)
    unique = bool(args.get("unique", True))
    target = _unique_path(directory, filename) if unique else (directory / filename)

    raw = base64.b64decode(b64)
    img = Image.open(io.BytesIO(raw)).convert("RGBA")

    if fmt == "jpg" or fmt == "jpeg":
        out = target.with_suffix(".jpg")
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[3] if img.mode == "RGBA" else None)
        bg.save(out, "JPEG", quality=quality, optimize=True)
    elif fmt == "webp":
        out = target.with_suffix(".webp")
        img.save(out, "WEBP", quality=quality)
    else:
        out = target.with_suffix(".png")
        img.save(out, "PNG")

    # 写历史记录（记录与文件分离：删除记录不删文件）
    _add_history(str(out), img.width, img.height)
    return str(out)


def _load_history() -> list[dict[str, Any]]:
    p = paths.history_file()
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_history(items: list[dict[str, Any]]) -> None:
    try:
        paths.history_file().write_text(
            json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception as e:
        paths.log(f"写历史失败: {e}")


def _add_history(filepath: str, w: int, h: int) -> None:
    items = _load_history()
    items.insert(0, {
        "path": filepath,
        "name": os.path.basename(filepath),
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "width": w,
        "height": h,
        "size": os.path.getsize(filepath) if os.path.exists(filepath) else 0,
    })
    _save_history(items[:200])


def list_history() -> list[dict[str, Any]]:
    return _load_history()


def delete_history_entry(path: str, delete_file: bool = False) -> None:
    items = [x for x in _load_history() if x.get("path") != path]
    _save_history(items)
    if delete_file:
        try:
            os.remove(path)
        except Exception:
            pass


def clear_history() -> None:
    _save_history([])


def copy_image_to_clipboard(base64_png: str) -> None:
    """写图片到系统剪贴板：标准 40 字节 CF_DIB（32bpp 不透明 BGRA）+ PNG 双格式。

    之前用 11 个 int32 拼头像，比 BITMAPINFOHEADER 多出 4 字节，导致
    biBitCount/biCompression 字段错位，微信/QQ 等程序读不出图片。
    """
    import ctypes
    import struct
    import time
    from ctypes import wintypes

    raw = base64.b64decode(base64_png)
    img = Image.open(io.BytesIO(raw)).convert("RGBA")
    w, h = img.size
    if w <= 0 or h <= 0:
        raise RuntimeError(i18n.t("图片尺寸无效"))

    # RGBA -> BGRA 并垂直翻转（自底向上 DIB）；alpha 固定 255，避免部分程序按透明图读取
    r, g, b, _a = img.split()
    alpha = Image.new("L", img.size, 255)
    bgra = Image.merge("RGBA", (b, g, r, alpha)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    pixels = bgra.tobytes()
    header = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 32, 0, len(pixels), 0, 0, 0, 0)
    dib = header + pixels

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    GMEM_MOVEABLE = 0x0002
    CF_DIB = 8

    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterClipboardFormatW.restype = wintypes.UINT
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = ctypes.c_void_p

    def _alloc(data: bytes):
        hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not hmem:
            return None
        ptr = kernel32.GlobalLock(hmem)
        if not ptr:
            kernel32.GlobalFree(hmem)
            return None
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(hmem)
        return hmem

    # 剪贴板可能被输入法/浏览器短暂占用，重试几次
    opened = False
    for _ in range(16):
        if user32.OpenClipboard(None):
            opened = True
            break
        time.sleep(0.03)
    if not opened:
        raise RuntimeError(i18n.t("打开剪贴板失败（可能被其他程序占用）"))

    try:
        user32.EmptyClipboard()
        hdib = _alloc(dib)
        if not hdib:
            raise RuntimeError(i18n.t("分配剪贴板内存失败"))
        if not user32.SetClipboardData(CF_DIB, hdib):
            kernel32.GlobalFree(hdib)
            raise RuntimeError(i18n.t("写入剪贴板失败"))
        # 附加 PNG 格式：支持透明通道的程序（浏览器/聊天工具/Office）可直接取无损原图
        fmt_png = user32.RegisterClipboardFormatW("PNG")
        if fmt_png:
            hpng = _alloc(raw)
            if hpng and not user32.SetClipboardData(fmt_png, hpng):
                kernel32.GlobalFree(hpng)
    finally:
        user32.CloseClipboard()


def open_path(path: str | None) -> None:
    if not path:
        path = str(paths.data_root())
    try:
        os.startfile(path)  # noqa: S606
    except Exception:
        subprocess.Popen(["explorer", path])


def open_external(url: str) -> None:
    webbrowser.open(url)


def browse_dir() -> str | None:
    """用 Win32 IFileDialog（SHBrowseForFolder）选择目录，不依赖 tkinter。"""
    try:
        import ctypes
        from ctypes import wintypes

        class BROWSEINFOW(ctypes.Structure):
            _fields_ = [
                ("hwndOwner", wintypes.HWND),
                ("pidlRoot", ctypes.c_void_p),
                ("pszDisplayName", wintypes.LPWSTR),
                ("lpszTitle", wintypes.LPCWSTR),
                ("ulFlags", wintypes.UINT),
                ("lpfn", ctypes.c_void_p),
                ("lParam", wintypes.LPARAM),
                ("iImage", ctypes.c_int),
            ]

        shell32 = ctypes.windll.shell32
        ole32 = ctypes.windll.ole32
        bi = BROWSEINFOW()
        bi.lpszTitle = i18n.t("选择保存目录")
        bi.ulFlags = 0x00000040 | 0x00000004  # BIF_NEWDIALOGSTYLE | BIF_DONTGOBELOWDOMAIN
        display = ctypes.create_unicode_buffer(260)
        bi.pszDisplayName = display
        pidl = shell32.SHBrowseForFolderW(ctypes.byref(bi))
        if not pidl:
            return None
        path_buf = ctypes.create_unicode_buffer(260)
        shell32.SHGetPathFromIDListW(pidl, path_buf)
        ole32.CoTaskMemFree(pidl)
        return path_buf.value or None
    except Exception as e:
        paths.log(f"选择目录失败: {e}")
        return None
