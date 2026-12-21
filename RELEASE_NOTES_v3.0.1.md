# LaputaSnap v3.0.1 — Fixes / 修正版

> A small patch on top of v3.0.0: three annotation fixes reported against the rewritten
> build, one localisation gap in the native dialogs, and two pin-window fixes (the drop
> shadow could smear over the pinned image, and the pin had no window icon). No new
> features, no behaviour removed, no configuration migration.
>
> v3.0.0 之后的一版修正：三个标注相关的缺陷、原生弹窗的多语言缺口，外加两处贴图窗问题
> （投影会糊在贴图上、贴图窗没有窗口图标）。不加新功能、不删旧行为、不需要迁移配置。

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

**5. Pin window: drop shadow no longer smears over the image (`PinShadow.cs`, `PinForm.cs`)**

Two problems in the shadow layer that sits around a pinned image:

- the shadow window was created *after* the pin and was always top-most on its own, so it
  could stack **above** the pinned image instead of behind it — the image then looked like a
  hazy patch with only a window shadow left;
- its layered bitmap used straight alpha while `UpdateLayeredWindow` expects **premultiplied**
  alpha, so the faint halo was composited at full strength and painted dark strokes across
  the image.

The shadow now never sets top-most by itself; it is re-inserted directly **below** the pin
window (`SetWindowPos`) every time the pin moves, resizes or toggles always-on-top, so the
two always travel together in the same z-order band. The buffer is `Format32bppPArgb`, and
the pin re-asserts its own top-most state after a handle rebuild (minimise / restore).

**6. Pin window: correct window icon (`PinForm.cs`)**

The pin form never set `Icon`, so Alt+Tab, Task View and Task Manager showed the generic
.NET icon instead of the LaputaSnap logo. It now takes the icon embedded in the executable.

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

**5. 贴图窗：投影不再糊在图上（`PinShadow.cs`、`PinForm.cs`）**

贴图外面那层阴影有两个问题：

- 阴影窗是在贴图之后创建的、而且自己写死置顶，所以它会**浮到贴图上面**——看起来就是截图上
  蒙了一层灰，只剩一圈窗口阴影；
- 它的分层位图用的是普通 alpha，而 `UpdateLayeredWindow` 要求**预乘 alpha**，淡淡的投影
  被按全强度叠加，等于在图上画了几道暗线。

现在阴影层从不自己置顶，每次贴图移动、缩放、切换置顶时都用 `SetWindowPos` 把它重新插到
贴图**正下方**，两层永远在同一个层级带里一起走；位图改为 `Format32bppPArgb`；贴图在句柄
重建（最小化/还原）后会重新确认自己的置顶状态。

**6. 贴图窗：窗口图标（`PinForm.cs`）**

贴图窗从来没设过 `Icon`，Alt+Tab、任务视图、任务管理器里显示的都是 .NET 默认图标，而不是
LaputaSnap 的 LOGO。现在直接取可执行文件内嵌的图标。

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
