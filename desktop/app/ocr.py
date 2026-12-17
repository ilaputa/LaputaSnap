"""离线 OCR：直接调用 Windows 10/11 内置 OCR 引擎（Windows.Media.Ocr）。

不依赖网络、不额外打包上百 MB 的模型：系统自带的中英文识别语言包即可工作。
通过 powershell 调 WinRT API，结果写入 UTF-8 JSON 文件再读回，避免控制台编码问题。
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import subprocess
import threading
import uuid
from pathlib import Path
from typing import Any

from . import i18n, paths

_LOCK = threading.Lock()
_CACHE: dict[str, Any] = {"probed": False, "available": False, "languages": [], "message": ""}

_PS_SCRIPT = r'''
param([string]$Mode, [string]$ImagePath, [string]$OutPath, [string]$Lang)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}
function Write-Json($Path, $Obj) {
    $enc = New-Object System.Text.UTF8Encoding($false)
    [IO.File]::WriteAllText($Path, ($Obj | ConvertTo-Json -Compress -Depth 4), $enc)
}

$langs = @()
foreach ($l in [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages) { $langs += $l.LanguageTag }

if ($Mode -eq 'probe') {
    $eng = $null
    try { $eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() } catch {}
    if ($null -eq $eng -and $langs.Count -gt 0) {
        try { $eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($langs[0]) } catch {}
    }
    Write-Json $OutPath @{ ok = ($null -ne $eng); languages = $langs }
    exit 0
}

$engine = $null
if ($Lang -and $Lang -ne 'mixed') {
    try {
        $langObj = New-Object Windows.Globalization.Language($Lang)
        $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($langObj)
    } catch {}
}
if ($null -eq $engine) {
    try { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() } catch {}
}
if ($null -eq $engine) {
    foreach ($l in $langs) {
        try { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage((New-Object Windows.Globalization.Language($l))) } catch {}
        if ($null -ne $engine) { break }
    }
}
if ($null -eq $engine) {
    Write-Json $OutPath @{ ok = $false; error = 'no_engine'; languages = $langs }
    exit 0
}

try {
    $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ImagePath)) ([Windows.Storage.StorageFile])
    $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $lines = @()
    foreach ($line in $result.Lines) { $lines += $line.Text }
    Write-Json $OutPath @{ ok = $true; text = ($lines -join "`n"); lang = $engine.RecognizerLanguage.LanguageTag }
} catch {
    Write-Json $OutPath @{ ok = $false; error = $_.Exception.Message }
}
'''


def _powershell_exe() -> str:
    exe = shutil.which("powershell") or shutil.which("powershell.exe")
    if exe:
        return exe
    root = os.environ.get("SystemRoot", r"C:\Windows")
    cand = Path(root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return str(cand) if cand.exists() else "powershell"


def _script_path() -> Path:
    d = paths.data_root() / "ocr"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        d = Path(os.environ.get("TEMP", ".")) / "LaputaSnap_ocr"
        d.mkdir(parents=True, exist_ok=True)
    p = d / "win_ocr.ps1"
    if not p.exists() or p.stat().st_size < 100:
        # 带 BOM 写出，避免 Windows PowerShell 5.1 以 ANSI 误读
        p.write_text(_PS_SCRIPT, encoding="utf-8-sig")
    return p


def _run_ps(mode: str, image_path: str, out_path: str, lang: str = "", timeout: int = 30) -> dict[str, Any]:
    ps = _powershell_exe()
    script = _script_path()
    cmd = [
        ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
        "-File", str(script), "-Mode", mode, "-ImagePath", image_path or "",
        "-OutPath", out_path, "-Lang", lang or "",
    ]
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW：不闪黑框
    startupinfo = None
    if os.name == "nt":
        try:
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = 0
            startupinfo = si
        except Exception:
            startupinfo = None
    try:
        subprocess.run(
            cmd, timeout=timeout, creationflags=flags, startupinfo=startupinfo,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout"}
    except Exception as e:
        return {"ok": False, "error": str(e)}
    try:
        data = json.loads(Path(out_path).read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            return {"ok": False, "error": "bad_result"}
        return data
    except Exception as e:
        return {"ok": False, "error": f"bad_json: {e}"}


def _temp_file(suffix: str) -> Path:
    d = paths.data_root() / "ocr"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        d = Path(os.environ.get("TEMP", "."))
    return d / f"job_{uuid.uuid4().hex[:10]}{suffix}"


def probe() -> dict[str, Any]:
    """探测系统 OCR 是否可用（结果缓存）。"""
    with _LOCK:
        if _CACHE["probed"]:
            return dict(_CACHE)
        ok = False
        langs: list[str] = []
        message = ""
        if os.name != "nt":
            message = "仅支持 Windows 系统内置 OCR"
        else:
            out = _temp_file(".json")
            try:
                data = _run_ps("probe", "", str(out), timeout=25)
                if data.get("ok"):
                    ok = True
                    lv = data.get("languages") or []
                    if isinstance(lv, str):
                        lv = [lv]
                    langs = [str(x) for x in lv if x]
                    message = "Windows 内置 OCR 可用（" + ", ".join(langs) + "）" if langs else "Windows 内置 OCR 可用"
                else:
                    message = "未检测到可用的 Windows OCR 语言包，请在 系统设置 → 时间和语言 → 语言 中安装中文/英文语言包"
            finally:
                try:
                    out.unlink()
                except Exception:
                    pass
        _CACHE.update({"probed": True, "available": ok, "languages": langs, "message": message})
        return dict(_CACHE)


def _localized_message(info: dict[str, Any]) -> str:
    """probe() 缓存的是中文原始文案，这里按当前界面语言输出（含带语言列表的模板）。"""
    raw = str(info.get("message") or "")
    langs = [str(x) for x in (info.get("languages") or [])]
    if raw == "Windows 内置 OCR 可用":
        return i18n.t("Windows 内置 OCR 可用")
    if raw.startswith("Windows 内置 OCR 可用") and langs:
        return i18n.t("Windows 内置 OCR 可用（{langs}）", langs=", ".join(langs))
    return i18n.t(raw) if raw else ""


def status() -> dict[str, Any]:
    info = probe()
    return {
        "available": bool(info.get("available")),
        "message": _localized_message(info),
        "languages": info.get("languages") or [],
        "engine": "Windows.Media.Ocr",
    }


def _map_language(language: str, available: list[str]) -> str:
    """把设置里的语言选项映射到 Windows OCR 语言标签。"""
    lang = (language or "mixed").lower()
    avail = [x.lower() for x in available]

    def pick(preferred: list[str]) -> str:
        for p in preferred:
            for a in available:
                if a.lower() == p.lower():
                    return a
        for p in preferred:
            for a in available:
                if a.lower().startswith(p.lower()):
                    return a
        return ""

    if lang in ("en", "en-us", "english"):
        return pick(["en-US", "en-GB", "en"]) or ""
    if lang in ("zh", "zh-cn", "zh-hans", "chinese"):
        return pick(["zh-Hans-CN", "zh-Hans", "zh-CN"]) or ""
    if lang in ("zh-hant", "zh-tw"):
        return pick(["zh-Hant-TW", "zh-Hant"]) or ""
    # mixed / 默认：交给系统用户语言配置；若用户配置语言不存在再用可用语言兜底
    return ""


def _prepare_image(png_bytes: bytes) -> bytes:
    """按 OCR 引擎友好尺寸预处理：过小放大，过大缩小到 2000px 内。"""
    from PIL import Image

    img = Image.open(io.BytesIO(png_bytes))
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    w, h = img.size
    max_side = 2000
    min_side = 320
    scale = 1.0
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
    elif max(w, h) < min_side:
        scale = min(2.5, min_side / float(max(w, h)))
    if abs(scale - 1.0) > 0.01:
        nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
        resample = Image.LANCZOS if hasattr(Image, "LANCZOS") else Image.BICUBIC
        img = img.resize((nw, nh), resample)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


_CJK = r"\u3400-\u4dbf\u4e00-\u9fff\u3000-\u303f\uff01-\uff60"
_CJK_GAP = re.compile(rf"(?<=[{_CJK}])\s+(?=[{_CJK}])")
_CJK_ASCII_GAP = re.compile(rf"(?<=[{_CJK}])\s+(?=[A-Za-z0-9])|(?<=[A-Za-z0-9])\s+(?=[{_CJK}])")


def tidy_text(text: str) -> str:
    """Windows OCR 会在每个汉字之间插空格，这里合并回正常中文排版。"""
    if not text:
        return ""
    lines: list[str] = []
    for raw in str(text).splitlines():
        line = re.sub(r"[ \t]+", " ", raw).strip()
        if not line:
            continue
        prev = None
        while prev != line:
            prev = line
            line = _CJK_GAP.sub("", line)
        line = _CJK_ASCII_GAP.sub(" ", line)
        lines.append(line)
    return "\n".join(lines).strip()


def recognize(png_bytes: bytes, language: str = "mixed") -> str:
    """识别 PNG 图片中的文字，返回整理后的文本；失败抛出 RuntimeError。"""
    info = probe()
    if not info.get("available"):
        raise RuntimeError(_localized_message(info) or i18n.t("OCR 引擎不可用"))
    if not png_bytes:
        raise RuntimeError(i18n.t("没有可识别的图片"))
    prepared = _prepare_image(png_bytes)
    img_path = _temp_file(".png")
    out_path = _temp_file(".json")
    try:
        img_path.write_bytes(prepared)
        lang_tag = _map_language(language, info.get("languages") or [])
        data = _run_ps("recognize", str(img_path), str(out_path), lang_tag, timeout=40)
        if not data.get("ok"):
            err = str(data.get("error") or "识别失败")
            if err == "no_engine":
                raise RuntimeError(i18n.t("未检测到可用的 Windows OCR 语言包"))
            if err == "timeout":
                raise RuntimeError(i18n.t("OCR 识别超时"))
            raise RuntimeError(i18n.t("OCR 识别失败: {err}", err=i18n.t(err)))
        text = tidy_text(str(data.get("text") or ""))
        paths.log(f"OCR 完成: lang={data.get('lang')} chars={len(text)}")
        return text
    finally:
        for p in (img_path, out_path):
            try:
                p.unlink()
            except Exception:
                pass
