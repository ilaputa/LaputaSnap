# LaputaSnap v3.0.1 — Fixes / 修正版

> A small patch on top of v3.0.0: three annotation fixes that had been reported against the
> rewritten build, and one localisation gap in the native dialogs. No new features, no
> behaviour removed, no configuration migration.
>
> v3.0.0 之后的一版修正：三个标注相关的缺陷 + 原生弹窗的多语言缺口。不加新功能、不删旧行为、
> 不需要迁移配置。

---

## English

### In one line

Annotation keyboard shortcuts `B` / `T` / `P` work again, the main toolbar now remembers
which shape you used last, the pin window toolbar is icons only, and the native error
dialogs follow the 15-language pack instead of being Chinese-only.

### What changed

**1. `B`, `T`, `P` shortcuts (`index.html`)**

The annotation keyboard handler only wired `V A C R O N M L H E` — callout `B`, text `T` and
pen `P` were documented in the tooltips, the README and the user guide, but never connected.
They are now bound: `B` → callout, `T` → text, `P` → pen.

**2. Sub-style memory for tools (`index.html`)**

After picking a sub-style, going back to the main toolbar used to reset the tool to its
default (circle → rectangle again). The selected sub-style is now stored in `state.shapeTool`
and the main toolbar button (`形状` / shape) re-enters the tool you used last — circle stays
circle, polyline stays polyline. `R` follows the same rule.

**3. Pin window toolbar: icons only (`PinForm.cs`)**

The toolbar on a pinned image no longer paints any background block — no pale blue plate
behind the always-on-top button, no grey hover plate, no pale red plate behind close. State
is expressed by the icon itself: active/hovered icons draw in full colour, inactive ones are
dimmed to 60%.

**4. Native dialogs follow the UI language (`Program.cs`, `res/i18n_native.json`)**

The "WebView2 is missing" guidance box and the fatal-error dialog were hard-coded in
Chinese, so a user running the app in Japanese or German got a Chinese popup. Every string
in those two dialogs — title bar caption, body, URL button label, and the
`主窗口异常 / 界面线程异常 / 后台线程异常` variants — now goes through `I18n.T()`. Nine new
keys × 15 locales were added; the native pack is now 59 keys per locale (en-US, ja-JP,
ko-KR, de-DE, fr-FR, es-ES, it-IT, pt-PT, nl-NL, pl-PL, ru-RU, tr-TR, vi-VN, id-ID, zh-TW).

**Version**

Program version, installer `$version` and the front end's `APP_VERSION` / static fallback
label are all `3.0.1`.

### Downloads

| File | Notes |
|---|---|
| `LaputaSnap-Setup-x64-v3.0.1.exe` | Installer (1.06 MB), defaults to `D:\Program Files\LaputaSnap` |
| `LaputaSnap-Portable-x64-v3.0.1.zip` | Portable (1.02 MB), unzip and run |

Requirements: Windows 10 1903+ / Windows 11, x64; .NET Framework 4.8; WebView2 Runtime
(the last two are in-box on current systems).

### Upgrading

Install over v3.0.0 — settings, theme, language and hotkeys are kept. Nothing is renamed, so
the portable build can simply be replaced. v3.0.0 and every earlier version remain available
in the historical releases and tags.

---

## 中文

### 一句话

标注快捷键 `B` / `T` / `P` 恢复生效；主工具栏会记住你上次选的形状；贴图窗口顶栏只留图标；
原生错误弹窗跟着 15 种界面语言走，不再固定中文。

### 改了什么

**1. `B`、`T`、`P` 快捷键（`index.html`）**

标注的键盘处理只接了 `V A C R O N M L H E`——气泡 `B`、文字 `T`、画笔 `P` 三个键写在
工具提示、README 和使用教程里，但代码里根本没接。现已补上：`B` → 气泡、`T` → 文字、
`P` → 画笔。

**2. 工具子样式记忆（`index.html`）**

选过子样式后再点主工具栏，工具会被重置回默认（选了圆形，又变回矩形）。现在子样式记在
`state.shapeTool`，主工具栏的「形状」按钮会直接回到你上次用的那个：圆的还是圆的，折线的
还是折线；`R` 键同样遵守这条规则。

**3. 贴图窗口顶栏只留图标（`PinForm.cs`）**

贴图窗顶栏不再画任何底块——置顶按钮没有淡蓝底，1–4 号按钮没有悬停灰底，关闭按钮没有淡红底。
状态全部由图标本身表达：激活/悬停的图标画原色，其余压暗到 60%。

**4. 原生弹窗跟随界面语言（`Program.cs`、`res/i18n_native.json`）**

「缺少 WebView2 运行组件」提示框和致命错误弹窗原来写死中文，用日文或德文界面的用户会看到
中文弹窗。现在这两处的所有文案——标题、正文、下载按钮、以及
`主窗口异常 / 界面线程异常 / 后台线程异常` 三种来源说明——都走 `I18n.T()`。新增 9 个键
× 15 种语言；原生语言包现在每种语言 59 个键（en-US、ja-JP、ko-KR、de-DE、fr-FR、es-ES、
it-IT、pt-PT、nl-NL、pl-PL、ru-RU、tr-TR、vi-VN、id-ID、zh-TW）。

**版本号**

程序版本、安装脚本 `$version`、前端 `APP_VERSION` 与静态兜底标签统一为 `3.0.1`。

### 下载

| 文件 | 说明 |
|---|---|
| `LaputaSnap-Setup-x64-v3.0.1.exe` | 安装版（1.06 MB），默认装到 `D:\Program Files\LaputaSnap` |
| `LaputaSnap-Portable-x64-v3.0.1.zip` | 便携版（1.02 MB），解压即用 |

环境要求：Windows 10 1903+ / Windows 11，x64；.NET Framework 4.8；WebView2 运行时
（后两者在当前系统上都是内置的）。

### 升级方式

直接覆盖安装 v3.0.0 即可，设置、主题、语言、快捷键全部保留；便携版直接替换目录即可。
v3.0.0 及更早版本仍在历史 Release 与 tag 中，可随时回滚。
