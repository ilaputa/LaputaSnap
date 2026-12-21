# LaputaSnap v3.0.0 — 原生重写 / Native Rewrite

> 本次发布是 **技术栈重写**，功能与界面保持连续：v2 的界面、标注、贴图、设置全部保留，
> 换掉的是底层实现——不再需要 Python，安装包从 ~28 MB 降到 ~1.1 MB。
>
> This release is a **rewrite of the underlying stack**, not of the product: the UI,
> annotation, pin and settings behaviour of v2 are preserved. What changed is what runs
> underneath — Python is gone and the installer dropped from ~28 MB to ~1.1 MB.

---

## 中文

### 一句话

LaputaSnap 从 **Python + pywebview** 重写为 **C#（WinForms）+ .NET Framework 4.8 + WebView2**。
界面仍是同一套 HTML/CSS/JS，原生层全部换成 C#，用系统自带的 `csc.exe` 编译，无需 Visual Studio 或 .NET SDK。

### 改了什么

**技术栈**

| | v2.3.2 | v3.0.0 |
|---|---|---|
| 原生层 | Python 3 + pywebview | C# 5 / WinForms |
| 运行时框架 | 打包的 CPython + 依赖 | .NET Framework 4.8（Windows 内置） |
| 界面 | WebView2（Edge） | WebView2（Edge，同一套前端） |
| 构建 | PyInstaller | `csc.exe`（`build\build.ps1` + `package.ps1`） |
| 安装包 | ~28 MB | **~1.1 MB** |
| 便携包 | ~20 MB | **~1.0 MB** |
| 程序本体 | 打包 exe + 大量依赖 | 单个 **185 KB** exe + 前端资源 |

**体积**：不再打包 Python 解释器、Pillow、pywin32 等依赖，只带程序本体和前端资源。
代价是依赖系统的 .NET Framework 4.8 与 WebView2 运行时——两者在 Windows 11 与已更新的
Windows 10 上都是内置的。

**兼容性修复**：v2 在别人的电脑上偶尔启动失败，根因就是打包运行时与目标机的
WebView2 版本不匹配。v3 直接使用系统 WebView2，不需要自带运行时，这类问题从根上消失。

**功能层面的新增与修正**

- **离线 OCR 可用**：改用 Windows 内置的 `Windows.Media.Ocr`，不需要联网、不需要下载
  模型，识别结果在截图旁以可选中面板呈现（v2 时代 OCR 一直是「未配置」状态）。
- **启动后台自动查更新**：设置 → 更新会在启动后静默查询 GitHub Releases，有新版时
  给出下载入口；查询结果缓存（成功 6 小时 / 失败 2 分钟），并在 GitHub API 被限流时
  自动回退到 `releases/latest` 跳转解析，不再因为 403 而永远查不到更新。
- **版本号统一**：设置页页脚与「更新」页显示的版本号由原生层注入，与程序版本一致
  （v2 里前端硬编码的版本号曾长期停留在旧值）。
- **安装版默认目录**：`D:\Program Files\LaputaSnap`，安装界面默认英文。
- **贴图窗口按截图比例缩放**：拖拽缩放时严格保持原始宽高比，不再自由变形。
- **文字颜色实时预览**：标注文字取色时即时生效，所见即所得。
- **界面清理**：移除了开发期留在页面里的视觉原型层（演示控制条、模拟桌面场景、预置
  示例标注、假 OCR 数据）。发布版截图上不会再出现这些演示内容。

**保持不变的**

- 16 种界面语言（简体中文、繁體中文、English、日本語、한국어、Deutsch、Français、
  Español、Italiano、Português、Nederlands、Polski、Русский、Türkçe、Tiếng Việt、
  Bahasa Indonesia），语言名称用各自语言书写。
- 全部标注工具、贴图、导出、设置分区、全局快捷键默认值（`F1` 区域截图等）。
- 配置文件与截图输出位置策略：安装版写用户目录，便携版写程序旁 `data\`。

### 下载

| 文件 | 说明 |
|---|---|
| `LaputaSnap-Setup-x64-v3.0.0.exe` | 安装版，默认装到 `D:\Program Files\LaputaSnap` |
| `LaputaSnap-Portable-x64-v3.0.0.zip` | 便携版，解压即用 |

运行要求：Windows 10 1809+ / Windows 11，64 位；.NET Framework 4.8；WebView2 运行时
（后两者在新系统上已内置）。

### 升级说明

v2 与 v3 的配置格式兼容，直接覆盖安装即可，主题、语言、快捷键、输出模板都会保留。
v2.3.2 及更早版本的安装包与源码仍保留在历史 Release 与 tag 中，可随时回退。

---

## English

### In one line

LaputaSnap was rewritten from **Python + pywebview** to **C# (WinForms) + .NET Framework
4.8 + WebView2**. The interface is the same HTML/CSS/JS front end; the whole native layer
is now C#, compiled with the in-box `csc.exe` — no Visual Studio, no .NET SDK.

### What changed

**Stack**

| | v2.3.2 | v3.0.0 |
|---|---|---|
| Native layer | Python 3 + pywebview | C# 5 / WinForms |
| Runtime | bundled CPython + dependencies | .NET Framework 4.8 (in Windows) |
| UI | WebView2 (Edge) | WebView2 (Edge, same front end) |
| Build | PyInstaller | `csc.exe` (`build\build.ps1` + `package.ps1`) |
| Installer | ~28 MB | **~1.1 MB** |
| Portable | ~20 MB | **~1.0 MB** |
| Binary | frozen exe + many dependencies | one **185 KB** exe + front-end assets |

**Size**: the Python interpreter, Pillow, pywin32 and friends are no longer bundled; only
the executable and the front-end assets ship. The trade-off is a dependency on the system's
.NET Framework 4.8 and WebView2 Runtime — both are in-box on Windows 11 and up-to-date
Windows 10.

**Compatibility fix**: v2 occasionally failed to start on other people's machines because
the bundled runtime and the target machine's WebView2 version disagreed. v3 uses the system
WebView2 and bundles no runtime, so that class of failure is gone.

**Fixes and additions**

- **Working offline OCR** — now powered by the built-in `Windows.Media.Ocr`; no network, no
  model download, and the recognised text appears in a selectable panel next to the capture
  (OCR had been stuck in a "not configured" state throughout v2).
- **Silent update check on startup** — Settings → Update queries GitHub Releases in the
  background, shows a download button when a newer tag exists, caches results (6 h on
  success, 2 min on failure) and falls back to the `releases/latest` redirect when the
  GitHub API is rate-limited, so a 403 no longer means "never finds updates".
- **Version number fixed** — the settings footer and the Update page now read the version
  injected by the native layer; v2's front end had a hard-coded version string that drifted.
- **Installer defaults** — installs to `D:\Program Files\LaputaSnap`, English UI.
- **Pins keep their aspect ratio** — dragging a pinned image scales it proportionally
  instead of distorting it.
- **Live text-colour preview** — picking a colour for annotation text updates immediately.
- **Cleaner UI** — the development-time visual prototype layer (demo control bar, mock
  desktop scenes, preset sample annotations, fake OCR rows) has been removed, so it can
  never leak into a real capture.

**Unchanged**

- 16 interface languages (简体中文, 繁體中文, English, 日本語, 한국어, Deutsch, Français,
  Español, Italiano, Português, Nederlands, Polski, Русский, Türkçe, Tiếng Việt,
  Bahasa Indonesia), each shown in its own language.
- All annotation tools, pinning, export, the eight settings sections and the default global
  hotkeys (`F1` for region capture, etc.).
- Configuration and output paths: user profile for the installed build, `data\` next to the
  executable for the portable build.

### Downloads

| File | Notes |
|---|---|
| `LaputaSnap-Setup-x64-v3.0.0.exe` | Installer, defaults to `D:\Program Files\LaputaSnap` |
| `LaputaSnap-Portable-x64-v3.0.0.zip` | Portable, unzip and run |

Requirements: Windows 10 1809+ / Windows 11, x64; .NET Framework 4.8; WebView2 Runtime
(the last two are in-box on current systems).

### Upgrading

The v2 and v3 configuration formats are compatible — install over the old version and your
theme, language, hotkeys and output templates are kept. v2.3.2 and earlier installers and
sources remain available in the historical releases and tags for rollback.

---

## 构建 / Build from source

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File build\build.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File build\package.ps1
```

**Full Changelog**: https://github.com/ilaputa/LaputaSnap/compare/v2.3.2...v3.0.0
