"""LaputaSnap 安装器（自包含）。运行时把内嵌的绿色版解压到目标目录，
创建开始菜单/桌面快捷方式、卸载程序，写入卸载注册表。

默认安装目录 D:\\Program Files\\LaputaSnap；D 盘不存在时明确提示，不静默改路径。
界面语言跟随系统：中文系统显示简体中文，其他语言显示 English。
"""
from __future__ import annotations

import ctypes
import os
import shutil
import sys
import zipfile
from pathlib import Path

APP_NAME = "LaputaSnap"
APP_VERSION = "2.1.7"
DEFAULT_DIR = r"D:\Program Files\LaputaSnap"
ICON_NAME = "icon.ico"


def _is_chinese() -> bool:
    try:
        return (int(ctypes.windll.kernel32.GetUserDefaultUILanguage()) & 0x3FF) == 0x04
    except Exception:
        return True


_ZH = _is_chinese()

_MESSAGES = {
    "title_setup": ("LaputaSnap 安装", "LaputaSnap Setup"),
    "title_error": ("错误", "Error"),
    "title_uninstall": ("卸载 LaputaSnap", "Uninstall LaputaSnap"),
    "ask_dir": (
        "选择 LaputaSnap 安装目录（默认 D:\\Program Files\\LaputaSnap）",
        "Select the LaputaSnap installation folder (default: D:\\Program Files\\LaputaSnap)",
    ),
    "incomplete": ("安装包不完整：缺少 payload.zip", "Incomplete package: payload.zip is missing"),
    "install_failed": ("安装失败：{e}", "Installation failed: {e}"),
    "no_drive": (
        "未检测到 D 盘。默认安装目录 D:\\Program Files\\LaputaSnap 不可用。\n\n"
        "点击「确定」选择其它目录，或点击「取消」退出安装。",
        "Drive D: was not found, so the default folder D:\\Program Files\\LaputaSnap is unavailable.\n\n"
        "Click OK to choose another folder, or Cancel to exit.",
    ),
    "confirm_dir": (
        "将安装 LaputaSnap 到：\n{dir}\n\n确定 = 使用该目录　取消 = 选择其它目录",
        "LaputaSnap will be installed to:\n{dir}\n\nOK = use this folder    Cancel = choose another folder",
    ),
    "ask_desktop": (
        "是否创建桌面快捷方式？\n\n是 = 创建　否 = 不创建",
        "Create a desktop shortcut?\n\nYes = create    No = skip",
    ),
    "installed": (
        "LaputaSnap 安装完成！\n\n安装目录：{dir}\n已从开始菜单创建快捷方式。",
        "LaputaSnap has been installed.\n\nInstallation folder: {dir}\nStart menu shortcuts have been created.",
    ),
    "uninstall_confirm": (
        "确定卸载 LaputaSnap 吗？\n\n安装目录：{dir}\n\n"
        "你的截图文件和配置（位于 Pictures\\LaputaSnap 与 %LOCALAPPDATA%）不会被删除。",
        "Uninstall LaputaSnap?\n\nInstallation folder: {dir}\n\n"
        "Your screenshots and settings (in Pictures\\LaputaSnap and %LOCALAPPDATA%) will be kept.",
    ),
    "uninstalled": (
        "LaputaSnap 已卸载。用户截图与配置已保留。",
        "LaputaSnap has been uninstalled. Your screenshots and settings have been kept.",
    ),
    "uninstall_lnk": ("卸载 LaputaSnap.lnk", "Uninstall LaputaSnap.lnk"),
}


def T(key: str, **kw) -> str:
    zh, en = _MESSAGES[key]
    out = zh if _ZH else en
    return out.format(**kw) if kw else out


def resource(rel: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / rel
    return Path(__file__).resolve().parent / rel


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def msg_box(text: str, title: str | None = None, flags: int = 0x40) -> int:
    return ctypes.windll.user32.MessageBoxW(None, text, title if title is not None else T("title_setup"), flags)


def ask_dir() -> str | None:
    """用 Win32 文件夹选择对话框让用户确认/选择安装目录。"""
    try:
        from ctypes import wintypes

        class BROWSEINFOW(ctypes.Structure):
            _fields_ = [
                ("hwndOwner", wintypes.HWND), ("pidlRoot", ctypes.c_void_p),
                ("pszDisplayName", wintypes.LPWSTR), ("lpszTitle", wintypes.LPCWSTR),
                ("ulFlags", wintypes.UINT), ("lpfn", ctypes.c_void_p),
                ("lParam", wintypes.LPARAM), ("iImage", ctypes.c_int),
            ]
        shell32 = ctypes.windll.shell32
        ole32 = ctypes.windll.ole32
        bi = BROWSEINFOW()
        bi.lpszTitle = T("ask_dir")
        bi.ulFlags = 0x40 | 0x4
        disp = ctypes.create_unicode_buffer(260)
        bi.pszDisplayName = disp
        pidl = shell32.SHBrowseForFolderW(ctypes.byref(bi))
        if not pidl:
            return None
        buf = ctypes.create_unicode_buffer(260)
        shell32.SHGetPathFromIDListW(pidl, buf)
        ole32.CoTaskMemFree(pidl)
        return buf.value or None
    except Exception:
        return None


def create_shortcut(target: str, lnk_path: str, workdir: str, icon: str) -> bool:
    try:
        import pythoncom
        from win32com.shell import shell, shellcon
    except Exception:
        # 回退：用 PowerShell WScript.Shell
        try:
            import subprocess
            ps = f'$s=(New-Object -ComObject WScript.Shell).CreateShortcut("{lnk_path}");' \
                 f'$s.TargetPath="{target}";$s.WorkingDirectory="{workdir}";' \
                 f'$s.IconLocation="{icon},0";$s.Save()'
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=False)
            return True
        except Exception:
            return False
    pythoncom.CoInitialize()
    try:
        # 使用 IShellLinkW via pythoncom
        link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None,
                                          pythoncom.CLSCTX_INPROC_SERVER,
                                          shell.IID_IShellLink)
        link.SetPath(target)
        link.SetWorkingDirectory(workdir)
        link.SetIconLocation(icon, 0)
        link.QueryInterface(pythoncom.IID_IPersistFile).Save(lnk_path, 0)
        return True
    except Exception:
        return False
    finally:
        pythoncom.CoUninitialize()


def install(target_dir: str, desktop: bool) -> bool:
    zip_path = resource("payload.zip")
    if not zip_path.exists():
        msg_box(T("incomplete"), T("title_error"), 0x10)
        return False
    try:
        target = Path(target_dir)
        target.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path) as z:
            # zip 内顶层是 LaputaSnap/ 目录，去掉这层
            for info in z.infolist():
                name = info.filename
                if "/" in name:
                    rel = name.split("/", 1)[1]
                else:
                    rel = ""
                if not rel:
                    continue
                dest = target / rel
                if info.is_dir():
                    dest.mkdir(parents=True, exist_ok=True)
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(info) as src, open(dest, "wb") as out:
                        shutil.copyfileobj(src, out)
        # 安装版：去掉 portable 标记，数据写到 %LOCALAPPDATA%
        marker = target / "portable"
        if marker.exists():
            marker.unlink()
        exe = target / "LaputaSnap.exe"
        icon = target / "LaputaSnap.ico"
        if not icon.exists():
            icon_src = resource(ICON_NAME)
            if icon_src.exists():
                shutil.copy2(icon_src, icon)

        # 快捷方式
        start_menu = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "LaputaSnap"
        start_menu.mkdir(parents=True, exist_ok=True)
        create_shortcut(str(exe), str(start_menu / "LaputaSnap.lnk"), str(target), str(icon))
        create_shortcut(str(exe), str(start_menu / T("uninstall_lnk")), str(target), str(icon))
        if desktop:
            desktop_dir = Path(os.environ.get("USERPROFILE", "")) / "Desktop"
            create_shortcut(str(exe), str(desktop_dir / "LaputaSnap.lnk"), str(target), str(icon))

        # 卸载注册表（用户级，无需管理员）
        write_uninstall(str(target), str(exe))
        return True
    except Exception as e:
        msg_box(T("install_failed", e=e), T("title_error"), 0x10)
        return False


def write_uninstall(target: str, exe: str) -> None:
    import winreg
    key = winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                           r"Software\Microsoft\Windows\CurrentVersion\Uninstall\LaputaSnap")
    try:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "LaputaSnap")
        winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
        winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, "Laputa")
        winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, target)
        winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, exe)
        winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ,
                          f'"{exe}" --uninstall')
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
    finally:
        winreg.CloseKey(key)


def main() -> None:
    # 卸载模式（由卸载快捷方式调用）
    if "--uninstall" in sys.argv:
        uninstall()
        return

    # D 盘检测
    if not os.path.exists("D:\\"):
        r = msg_box(T("no_drive"), None, 0x1 | 0x30)
        if r != 1:  # IDCANCEL
            return
        chosen = ask_dir()
        if not chosen:
            return
        target_dir = chosen.rstrip("\\") + r"\LaputaSnap"
    else:
        target_dir = DEFAULT_DIR
        r = msg_box(T("confirm_dir", dir=target_dir), None, 0x1 | 0x40)
        if r == 2:  # 用户取消 → 选目录
            chosen = ask_dir()
            if not chosen:
                return
            target_dir = chosen.rstrip("\\") + r"\LaputaSnap"

    # 桌面快捷方式询问
    r2 = msg_box(T("ask_desktop"), None, 0x4 | 0x40)
    desktop = (r2 == 6)  # IDYES

    if install(target_dir, desktop):
        msg_box(T("installed", dir=target_dir), None, 0x40)


def uninstall() -> None:
    import winreg
    target = ""
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Uninstall\LaputaSnap")
        target, _ = winreg.QueryValueEx(key, "InstallLocation")
        winreg.CloseKey(key)
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER,
                         r"Software\Microsoft\Windows\CurrentVersion\Uninstall\LaputaSnap")
    except Exception:
        pass
    r = msg_box(T("uninstall_confirm", dir=target), T("title_uninstall"), 0x1 | 0x30)
    if r != 1:
        return
    # 删除开始菜单/桌面快捷方式与程序目录；保留用户数据
    try:
        sm = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "LaputaSnap"
        if sm.exists():
            shutil.rmtree(sm)
        dd = Path(os.environ.get("USERPROFILE", "")) / "Desktop" / "LaputaSnap.lnk"
        if dd.exists():
            dd.unlink()
    except Exception:
        pass
    msg_box(T("uninstalled"), T("title_uninstall"), 0x40)


if __name__ == "__main__":
    main()
