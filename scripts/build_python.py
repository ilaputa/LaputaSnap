"""用 PyInstaller 打包 LaputaSnap 为 Windows x64 exe 与绿色便携包。

产物：
  dist/LaputaSnap/           绿色版目录（含 LaputaSnap.exe + 前端 + data）
  release/LaputaSnap-Portable-x64.zip
"""
from __future__ import annotations

import os
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DESKTOP = ROOT / "desktop"
DIST = ROOT / "dist"
RELEASE = ROOT / "release"

# 版本号：产物文件名带版本号，且与旧版本共存（不删除任何历史产物）
import time
VERSION = "2.3.2"

# 体积精简：以下模块不会被代码在运行时静态/动态加载（已用 import 隔离验证），
# 但会被 PyInstaller 的依赖分析顺带收进来，合计约 43 MB。显式排除以缩小产物。
#   numpy / numpy.libs  ~26 MB  （mss 声明了可选依赖，实际截图不调用）
#   cryptography       ~15 MB  （pywebview 声明依赖，winforms 后端用不到）
#   PIL.AvifImagePlugin / PIL._avif ~7.5 MB（截图只存 PNG/JPG，不用 AVIF）
EXCLUDE_MODULES = [
    "numpy", "numpy.libs",
    "cryptography",
    "PIL.AvifImagePlugin", "PIL._avif",
]


def run(cmd: list[str]) -> int:
    print("+", " ".join(cmd), flush=True)
    return os.system(" ".join(f'"{c}"' if " " in c else c for c in cmd))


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
    RELEASE.mkdir(parents=True, exist_ok=True)
    # 沙箱 safe-delete 会拦截批量删除。旧目录用 rename 让位（非删除），
    # PyInstaller 即可写入全新目录；改名后的旧目录随后由用户自行清理。
    app_dir = DIST / "LaputaSnap"
    if app_dir.exists():
        backup = DIST / f"_old_LaputaSnap_{os.getpid()}"
        try:
            app_dir.rename(backup)
            print("旧构建已改名让位:", backup, flush=True)
        except Exception as e:
            print("改名失败，尝试继续:", e, flush=True)

    # 同步前端到打包源目录（frontend/ 是唯一编辑源；先清空目标，避免遗留旧测试文件）
    src_front = ROOT / "frontend"
    dst_front = DESKTOP / "frontend"
    if dst_front.exists():
        shutil.rmtree(dst_front)
    shutil.copytree(src_front, dst_front)
    print("前端已同步:", src_front, "->", dst_front, flush=True)

    # PyInstaller：onedir，窗口程序（无控制台），x64
    py = sys.executable
    spec = DESKTOP / "LaputaSnap.spec"
    cmd = [
        py, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onedir",
        "--windowed",
        "--name", "LaputaSnap",
        "--distpath", str(DIST),
        "--workpath", str(ROOT / "build"),
        "--specpath", str(DESKTOP),
        "--add-data", f"{DESKTOP / 'frontend'}{os.pathsep}frontend",
        "--add-data", f"{DESKTOP / 'app' / 'i18n_native.json'}{os.pathsep}app",
        "--hidden-import", "webview.platforms.winforms",
        "--hidden-import", "clr",
        "--collect-data", "webview",
    ]
    # 逐个加入排除项
    for mod in EXCLUDE_MODULES:
        cmd.extend(["--exclude-module", mod])
    # UPX 压缩（可选）：仅当系统装了 upx 才启用，找不到就跳过，不影响打包
    upx = shutil.which("upx")
    if upx:
        cmd.extend(["--upx-dir", str(Path(upx).parent)])
        print("检测到 UPX，启用压缩:", upx, flush=True)
    else:
        print("未检测到 UPX，跳过二进制压缩（排除冗余模块仍可显著瘦身）", flush=True)
    cmd += [
        "--icon", str(ROOT / "src-tauri" / "icons" / "icon.ico"),
        str(DESKTOP / "run.py"),
    ]
    rc = run(cmd)
    if rc != 0:
        print("PyInstaller 失败", rc)
        return rc

    app_dir = DIST / "LaputaSnap"
    exe = app_dir / "LaputaSnap.exe"
    if not exe.exists():
        print("未找到 exe:", exe)
        return 1

    # 绿色版标记：让程序把配置写到程序目录 data 下
    (app_dir / "portable").write_text("", encoding="utf-8")
    (app_dir / "data").mkdir(exist_ok=True)
    # 附带说明
    (app_dir / "使用说明.txt").write_text(
        f"LaputaSnap 绿色便携版 v{VERSION}\n"
        "直接双击 LaputaSnap.exe 运行。\n"
        "配置与截图保存在本目录 data 文件夹。\n"
        "默认截图快捷键：F1（全局）。\n"
        "官网：https://tools.laputa.icu/snap/\n",
        encoding="utf-8",
    )

    # 打 zip：文件名带版本号。绝不删除旧版本产物，同名时加时间戳让位。
    zip_path = RELEASE / f"LaputaSnap-Portable-x64-v{VERSION}.zip"
    if zip_path.exists():
        zip_path = RELEASE / f"LaputaSnap-Portable-x64-v{VERSION}-{int(time.time())}.zip"
        print("同名产物已存在，改用带时间戳文件名:", zip_path.name, flush=True)
    # 记录本次产物文件名，供 build_setup.py 精确取用（避免版本号两处维护不同步）
    (RELEASE / "latest_portable.txt").write_text(zip_path.name, encoding="utf-8")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in app_dir.rglob("*"):
            if f.is_file():
                z.write(f, f.relative_to(DIST))
    print("便携包:", zip_path, f"({zip_path.stat().st_size / 1024 / 1024:.1f} MB)")
    print("绿色目录:", app_dir)
    print("主程序:", exe)
    sanitize_spec(spec)
    return 0


if __name__ == "__main__":
    sys.exit(main())
