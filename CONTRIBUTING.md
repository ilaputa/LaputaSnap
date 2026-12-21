# Contributing / 贡献指南

Thanks for helping improve LaputaSnap — a lightweight Windows screen capture and annotation tool.

## English

### What the codebase looks like

| Layer | Where | What it is |
| --- | --- | --- |
| Native shell | `src/` | C# 5, **.NET Framework 4.8** + **WinForms** (hotkeys, region capture, pin windows, tray, OCR, settings host) |
| UI | `frontend/index.html`, `frontend/pin.html` | One self-contained HTML page per surface, rendered by **WebView2** |
| Bridge | `src/Api.cs` ↔ `frontend/index.html` | JSON-RPC style dispatch over `window.chrome.webview`; the page also runs in a plain browser, where the bridge is absent |
| Localisation | `frontend/i18n/*.js`, `src/res/i18n_native.json` | 16 UI locales + native strings (tray, menus, toasts) |

There is no Python, no Node and no bundler in the build: front-end assets ship as they are.

### Ways to help

- **Bug reports and feature requests** → open an Issue. Please include the Windows version, the app version (shown in **Settings → About**, or the footer), reproduction steps, a screenshot, and the log file: `%APPDATA%\LaputaSnap\laputasnap.log` (portable builds write `data\laputasnap.log` next to the exe).
- **Translations** → `frontend/i18n/<locale>.js`. Native strings live in `src/res/i18n_native.json`.
- **Pull requests** → keep them focused on one thing, and explain the motivation.

### Requirements to build

- Windows 10 (1903 or newer) or Windows 11, x64
- .NET Framework 4.8 — in-box on supported Windows; no Visual Studio and no .NET SDK required
- WebView2 Evergreen Runtime — ships with Microsoft Edge
- Compiler: the in-box `csc.exe` (`%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe`), **language level C# 5**. No string interpolation (`$"…"`), no expression-bodied members, no `nameof`, no tuples, no `async/await` in the plain form.

### Build and package

```powershell
powershell -ExecutionPolicy Bypass -File build\build.ps1
# -> out\LaputaSnap\  (the portable tree: exe + WebView2 DLLs + frontend + res)

powershell -NoProfile -ExecutionPolicy Bypass -File build\package.ps1
# -> dist\LaputaSnap-Portable-x64-vX.Y.Z.zip
# -> dist\LaputaSnap-Setup-x64-vX.Y.Z.exe
```

`package.ps1` calls `build.ps1` first, so one command is enough. `build.ps1` preserves the runtime `data\` folder (settings, history) across rebuilds.

Asset file names are matched by regex on `tools.laputa.icu` to fill the download buttons — renaming them breaks the site.

### Cutting a release

1. `src\Program.cs` → `public const string Version = "X.Y.Z";`
2. `build\package.ps1` → `$version = "X.Y.Z"`
3. `frontend/index.html` → `APP_VERSION` (the settings page also reads the value back from the native `get_version`)
4. Run `build\package.ps1`, then attach both assets to a `vX.Y.Z` GitHub Release
5. Release notes: English first, Chinese after (same order as `RELEASE_NOTES_v3.0.0.md`)

The version number on the website is pulled automatically from the latest release tag, so no site edit is needed.

### Conventions

- **Chinese is the source language of the UI.** Add new strings as Chinese literals in `frontend/index.html` first, then add that exact Chinese string as a key in the locale files you want it translated in. A missing key simply falls back to Chinese. `{0}` and `{1}` are runtime placeholders; subtrees marked `data-i18n-ignore` are never translated.
- Keep the operation names in `src\Api.cs` in sync with the calls made from the front end.
- Do not commit build output or user data: `out/`, `dist/`, `data/`, `*.exe`, `*.zip`, logs.
- Contributions are accepted under the project's **MIT** licence.

### A note on the v2 tree

The v2.x Python + pywebview implementation (`desktop/`, `installer/`, `scripts/`) still exists in git history and in the v2 releases, but it is not part of the working tree and is not maintained. Please don't open pull requests against it.

---

## 中文

感谢你帮助改进 LaputaSnap —— 一个轻量的 Windows 截图与标注工具。

### 代码结构

| 层 | 位置 | 说明 |
| --- | --- | --- |
| 原生外壳 | `src/` | C# 5，**.NET Framework 4.8** + **WinForms**（热键、区域截图、贴图窗、托盘、OCR、设置宿主） |
| 界面 | `frontend/index.html`、`frontend/pin.html` | 每个界面一个自包含 HTML，由 **WebView2** 渲染 |
| 桥接 | `src/Api.cs` ↔ `frontend/index.html` | 走 `window.chrome.webview` 的 JSON 调用分发；页面也能直接在浏览器里打开，此时桥接不存在 |
| 本地化 | `frontend/i18n/*.js`、`src/res/i18n_native.json` | 16 种界面语言 + 原生字符串（托盘、菜单、提示） |

构建过程里没有 Python、没有 Node、没有打包器，前端资源原样随包发布。

### 可以怎么帮

- **缺陷与需求** → 提 Issue。请附上 Windows 版本、软件版本（**设置 → 关于** 或页脚可见）、复现步骤、截图，以及日志文件：`%APPDATA%\LaputaSnap\laputasnap.log`（绿色版在 exe 同级的 `data\laputasnap.log`）。
- **翻译** → `frontend/i18n/<语言>.js`；原生字符串在 `src/res/i18n_native.json`。
- **Pull Request** → 一个 PR 只做一件事，并说明动机。

### 编译所需的运行环境

- Windows 10（1903 及以上）或 Windows 11，x64
- .NET Framework 4.8 —— 受支持的 Windows 自带，不需要装 Visual Studio，也不需要 .NET SDK
- WebView2 Evergreen Runtime —— 随 Edge 一起安装
- 编译器用系统内置的 `csc.exe`（`%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe`），语言级别是 **C# 5**：不能用字符串插值 `$"…"`、不能用表达式体成员、不能用 `nameof`、不能用元组。

### 编译与打包

```powershell
powershell -ExecutionPolicy Bypass -File build\build.ps1
# -> out\LaputaSnap\  （绿色目录：exe + WebView2 DLL + frontend + res）

powershell -NoProfile -ExecutionPolicy Bypass -File build\package.ps1
# -> dist\LaputaSnap-Portable-x64-vX.Y.Z.zip
# -> dist\LaputaSnap-Setup-x64-vX.Y.Z.exe
```

`package.ps1` 会先调 `build.ps1`，一条命令就够。`build.ps1` 在重建时会保留运行时 `data\` 目录（设置、历史），不会把用户的主题色和偏好清空。

产物文件名会被 `tools.laputa.icu` 用正则匹配来填下载按钮，改名会导致站点下载 404。

### 发布一个版本

1. `src\Program.cs` → `public const string Version = "X.Y.Z";`
2. `build\package.ps1` → `$version = "X.Y.Z"`
3. `frontend/index.html` → `APP_VERSION`（设置页还会通过原生 `get_version` 回填一次）
4. 跑 `build\package.ps1`，把两个产物挂到 `vX.Y.Z` 的 GitHub Release 上
5. 发布说明：英文在前、中文在后（与 `RELEASE_NOTES_v3.0.0.md` 一致）

官网上的版本号是从最新 release tag 自动读取的，不需要改页面。

### 约定

- **界面的源语言是简体中文。** 新文案先以中文字面量写进 `frontend/index.html`，再把这段中文原文作为键加到你想翻译的语言文件里；缺键会直接回落到中文。`{0}`、`{1}` 是运行时占位符；标了 `data-i18n-ignore` 的子树不参与翻译。
- `src\Api.cs` 里的操作名要和前端调用保持一致。
- 不要提交编译产物和用户数据：`out/`、`dist/`、`data/`、`*.exe`、`*.zip`、日志。
- 贡献代码即视为同意以项目的 **MIT** 许可证发布。

### 关于 v2 分支代码

v2.x 的 Python + pywebview 实现（`desktop/`、`installer/`、`scripts/`）仍保留在 git 历史与 v2 的 Release 里，但已不在工作区、也不再维护，请不要针对它提 PR。
