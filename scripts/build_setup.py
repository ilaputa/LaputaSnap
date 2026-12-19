"""打包自包含安装器：LaputaSnap-Setup-x64.exe
内嵌绿色版 payload.zip，运行时解压安装到目标目录。
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALLER = ROOT / "installer"
RELEASE = ROOT / "release"
ICON = ROOT / "src-tauri" / "icons" / "icon.ico"
SPEC = INSTALLER / "LaputaSnap-Setup-x64.spec"

# 版本号：产物文件名带版本号，与旧版本共存（不删除任何历史产物）
import time
VERSION = "2.3.0"

def resolve_payload() -> Path:
    """优先用 build_python.py 记录的带版本号产物，回退到旧固定名。"""
    marker = RELEASE / "latest_portable.txt"
    if marker.exists():
        name = marker.read_text(encoding="utf-8").strip()
        candidate = RELEASE / name
        if candidate.exists():
            return candidate
    return RELEASE / "LaputaSnap-Portable-x64.zip"

PAYLOAD = resolve_payload()


def sanitize_spec(path: Path) -> None:
    """把 PyInstaller 生成 spec 里的本机绝对路径改成仓库相对路径，便于开源共享。"""
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    prefix = str(ROOT).replace("\\", "/") + "/"
    cleaned = text.replace(prefix, "")
    if cleaned != text:
        path.write_text(cleaned, encoding="utf-8")
        print("spec 已转为相对路径:", path, flush=True)


def main() -> int:
    if not PAYLOAD.exists():
        print("缺少绿色包，请先运行 build_python.py")
        return 1
    RELEASE.mkdir(parents=True, exist_ok=True)

    # 把 payload 和图标复制进 installer 目录（打包源）
    shutil.copy2(PAYLOAD, INSTALLER / "payload.zip")
    if ICON.exists():
        shutil.copy2(ICON, INSTALLER / "icon.ico")

    py = sys.executable
    cmd = [
        py, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onefile", "--windowed",
        "--name", "LaputaSnap-Setup-x64",
        "--distpath", str(RELEASE),
        "--workpath", str(ROOT / "build_setup"),
        "--specpath", str(INSTALLER),
        "--icon", str(INSTALLER / "icon.ico") if (INSTALLER / "icon.ico").exists() else str(ICON),
        "--add-data", f"{INSTALLER / 'payload.zip'}{os.pathsep}.",
        "--add-data", f"{INSTALLER / 'icon.ico'}{os.pathsep}.",
        str(INSTALLER / "setup.py"),
    ]
    print("+", " ".join(cmd), flush=True)
    rc = os.system(" ".join(f'"{c}"' if " " in c else c for c in cmd))
    if rc != 0:
        print("安装器打包失败", rc)
        return rc
    out = RELEASE / f"LaputaSnap-Setup-x64-v{VERSION}.exe"
    if out.exists():
        out = RELEASE / f"LaputaSnap-Setup-x64-v{VERSION}-{int(time.time())}.exe"
        print("同名安装器已存在，改用带时间戳文件名:", out.name, flush=True)
    # PyInstaller 默认输出到固定名，这里改名为带版本号；旧 exe 保持不动
    raw = RELEASE / "LaputaSnap-Setup-x64.exe"
    if raw.exists() and raw.resolve() != out.resolve():
        raw.replace(out)
    print("安装器:", out, f"({out.stat().st_size/1024/1024:.1f} MB)" if out.exists() else "未生成")
    sanitize_spec(SPEC)
    return 0 if out.exists() else 1


if __name__ == "__main__":
    sys.exit(main())
