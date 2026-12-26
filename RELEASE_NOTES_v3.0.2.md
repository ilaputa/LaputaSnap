# LaputaSnap v3.0.2 — Fixes / 修正版

> A focused patch on top of v3.0.1: step numbers now continue from what is left on the
> canvas after an undo (no more skipping), and holding **Shift** while drawing a line, arrow
> or polyline snaps it to horizontal / vertical / ±45° / ±135°. No new features, no
> configuration migration.
>
> v3.0.1 之后的一版修正：序号在撤销后接着画布上剩下的编号继续，不再跳号；画直线、箭头、
> 折线时按住 **Shift** 会吸附到水平、垂直、±45°、±135° 四个斜向。不加新功能，不需要迁移配置。

---

## English

### In one line

Undo a step number and the next one carries on from the number still on screen, and Shift
locks a line or arrow to 0° / 45° / 90° / 135° while you drag.

### What changed

**1. Step numbers no longer skip after an undo (`index.html`)**

The step tool used a plain running counter (`state.stepCounter++`), so it only ever grew:
place 1-2-3, undo once, and the next click produced **4** — leaving a gap where 3 used to be.

The counter is now re-derived from the canvas after every operation that can remove a step:
undo, redo, eraser, clear-all, and applying settings while annotations already exist. The next
number is always `max(existing) + 1`:

- place 1, 2, 3 → next shows 4; undo once → next shows 3; click → the new badge is **3**
- erase the middle badge → the next number stays `max + 1`, so no duplicate and no gap
- opening Settings mid-session no longer pushes the counter back to the configured start value
  (which used to create duplicate numbers)
- the `#` counter on the sub-toolbar refreshes together with the canvas; the reset button now
  recounts from the annotations on screen

**2. Shift constrains line, arrow and polyline drawing (`index.html`)**

While dragging with the arrow tool (`A`), holding Shift snaps the end point to the 8 compass
directions — 0°, 45°, 90°, 135°, 180°, 225°, 270°, 315° — i.e. straight horizontal, straight
vertical and the four diagonals. Length still follows the pointer, so Shift only fixes the
angle. The same rule applies segment by segment to the polyline / straight-line tool (`L`),
measured from the previous point.

Curved arrows keep their bend: the end point is snapped first, then the 25% curvature is
recomputed from the snapped chord. Shift can be pressed or released mid-drag — the preview
re-snaps immediately without moving the mouse again. Snapping that would collapse a polyline
segment to zero length is ignored.

**Version**

Program version, installer `$version`, and the front end's `APP_VERSION` / static fallback
label are all `3.0.2`.

### Downloads

| File | Notes |
|---|---|
| `LaputaSnap-Setup-x64-v3.0.2.exe` | Installer, defaults to `D:\Program Files\LaputaSnap` |
| `LaputaSnap-Portable-x64-v3.0.2.zip` | Portable, unzip and run |

Requirements: Windows 10 1903+ / Windows 11, x64; .NET Framework 4.8; WebView2 Runtime
(the last two are in-box on current systems).

### Upgrading

Install over v3.0.1 — settings, theme, language and hotkeys are kept. The portable build can
simply be replaced. v3.0.1 and every earlier version remain available in the historical
releases and tags.

---

## 中文

### 一句话

撤销掉一个序号后，下一个编号接着画布上还剩的最大号继续，不再跳号；拖动直线或箭头时按住
Shift，角度会被锁在 0° / 45° / 90° / 135°。

### 改了什么

**1. 序号撤销后不再跳号（`index.html`）**

序号工具原来用一个只增不减的计数器（`state.stepCounter++`）：连着落 1、2、3，撤销一次，
下次点出来的就是 **4**，3 和 4 之间空了一个号。

现在凡是可能减少序号的操做之后——撤销、重做、橡皮擦、清空画布，以及画布上已有标注时应用
设置——都会按画布实际情况重算，下一个号恒为「现有最大号 + 1」：

- 落 1、2、3 → 下一序号显示 4；撤销一次 → 显示 3；再点 → 落下的就是 **3 号**
- 擦掉中间那个号 → 下一个号仍是「最大号 + 1」，既不重复也不空格
- 中途打开设置面板，不会再被设置里的「起始序号」拉回去（以前会造成重号）
- 子工具栏上 `#` 后面的数字跟着刷新；「重置计数」按钮改为按现有标注重新计数

**2. Shift 约束直线 / 箭头 / 折线（`index.html`）**

箭头工具（`A`）拖拽时按住 Shift，终点会吸附到 8 个方向——0°、45°、90°、135°、180°、
225°、270°、315°，也就是绝对水平、绝对垂直和四条 45° 斜线；长度仍随指针变化，Shift 只锁角度。
折线 / 直线连画工具（`L`）同样按「上一点 → 当前点」逐段吸附。

弧形箭头保留弧度：先把终点吸附到方向，再按吸附后的弦长重算 25% 的弯曲量。拖到一半再按下或
松开 Shift 会立即重算预览，不用重新拖；吸附后若与前一点重合（零长度线段）则不会落点。

**版本号**

程序版本、安装脚本 `$version`、前端 `APP_VERSION` 与静态兜底标签统一为 `3.0.2`。

### 下载

| 文件 | 说明 |
|---|---|
| `LaputaSnap-Setup-x64-v3.0.2.exe` | 安装版，默认装到 `D:\Program Files\LaputaSnap` |
| `LaputaSnap-Portable-x64-v3.0.2.zip` | 便携版，解压即用 |

环境要求：Windows 10 1903+ / Windows 11，x64；.NET Framework 4.8；WebView2 运行时
（后两者在当前系统上都是内置的）。

### 升级方式

直接覆盖安装 v3.0.1 即可，设置、主题、语言、快捷键全部保留；便携版直接替换目录即可。
v3.0.1 及更早版本仍在历史 Release 与 tag 中，可随时回滚。
