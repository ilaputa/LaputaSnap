# LaputaSnap

<p align="center">
  <img src="frontend/assets/logo.svg" alt="LaputaSnap" width="120" height="120" />
</p>

<p align="center">
  <strong>轻量 · 快速 · 专注标注的 Windows 截图工具</strong><br />
  [English](README.md) | [简体中文](README.zh-CN.md) · [使用教程](docs/06-使用教程.md) · [产品介绍页](site/index.html) · https://www.laputa.icu
</p>

> 本文件为 [README.md](README.md) 的中文翻译；如有差异，以英文版为准。

**LaputaSnap** 是一个面向 Windows 的桌面截图与标注工具：全局快捷键一键截图，鼠标拖拽或自动识别窗口/网页区域，随后在悬浮工具栏里完成标注、马赛克脱敏、贴图置顶、保存或复制，全程不上传任何数据。

当前版本 **v2.1.6**，采用 Python + pywebview (Edge WebView2) 实现原生窗口与前端桥接，已在 Windows x64 上实测打包并运行。

---

## ✨ 核心特性

| 分类 | 能力 |
|---|---|
| **捕获** | 全局快捷键触发、全屏 / 区域 / 窗口截图、冻结屏选区、窗口与网页区域自动识别（UIA）、尺寸标签、放大镜与像素提示、多显示器、高 DPI、可选包含鼠标指针、定时延迟截图 |
| **标注** | 箭头、引出气泡（尾巴可拖拽）、序号、矩形 / 圆形 / 圆角方形、弧形箭头、直线连画、画笔、荧光笔、橡皮擦、马赛克 / 高斯模糊 / 色块遮挡；颜色、线宽、字号、字体、填充与描边可调；撤销 / 重做 / 删除 / 清空 |
| **输出** | PNG / JPG / WebP、剪贴板 PNG、文件名模板 `{prefix} {time} {date}`、同名自动追加 `(1)(2)(3)`、日期文件夹、导出预览、导出后自动复制 / 打开目录、原始分辨率 |
| **贴图（钉住）** | 独立置顶无边框窗口、拖动、滚轮缩放、双击恢复 100%、多贴图并存、边框 / 阴影 / 位置记忆、关闭确认 |
| **设置中心** | 常规 / 界面 / 截屏 / 贴图 / 输出 / 控制 / 更新 / 关于 共 8 个分类，逐项即时生效并持久化 |
| **语言与外观** | 简体中文 / English 双语一键切换（自动跟随系统）、浅色 / 深色 / 跟随系统、界面缩放、工具栏尺寸与图标大小 |
| **系统集成** | 系统托盘、关闭窗口最小化到托盘、开机自启、全局快捷键自定义与冲突检测、最近截图记录 |

默认全局快捷键：

| 动作 | 快捷键 |
|---|---|
| 区域截图 | `F1` |
| 全屏截图 | `Ctrl+Shift+F` |
| 窗口截图 | `Ctrl+Shift+W` |
| 显示主窗口 | `Ctrl+Shift+L` |
| 固定最近截图 | `Ctrl+Shift+P` |
| 取消 | `Esc` |

标注快捷键：`V` 选择、`A` 箭头、`B` 气泡、`N` 序号、`R` 矩形、`O` 圆形、`C` 弧形箭头、`L` 直线连画、`P` 画笔、`H` 荧光笔、`E` 橡皮擦、`M` 马赛克；`Ctrl+Z` 撤销、`Ctrl+Y` 重做、`Delete` 删除选中、`Enter` 完成并复制。

> 完整操作说明见 [使用教程](docs/06-使用教程.md)，或打开 [单页产品介绍 + 教程](site/index.html)。

---

## 📦 下载与安装

发布包在 **GitHub Releases** 提供（本仓库只放源码，二进制不进 Git）：

- `LaputaSnap-Setup-x64.exe` — 安装版，约 28 MB
- `LaputaSnap-Portable-x64.zip` — 绿色便携版，约 20 MB，解压即用，配置写入程序目录 `data/`

环境要求：Windows 10/11 x64 + **Microsoft Edge WebView2 Runtime**（Win11 通常已内置）。

也可从源码构建：

```powershell
python -m pip install pywebview mss pillow pystray keyboard pyinstaller
python scripts\build_python.py    # 绿色版 + zip
python scripts\build_setup.py     # 安装版 exe
```

---

## 🏗 项目结构

```
LaputaSnap/
├── frontend/
│   ├── index.html              # 主界面：标注编辑器 + 设置中心 + 原生桥接
│   ├── pin.html               # 贴图窗口页面
│   ├── i18n/                  # i18n 运行时 + en-US 词典（约 420 条）
│   └── assets/                # Logo / 托盘图标 / 本地 Tailwind
├── desktop/
│   ├── run.py                 # 入口
│   └── app/                   # 原生层
│       ├── main.py            # 窗口生命周期、任务栏/托盘、首帧与白屏防护
│       ├── api.py             # 暴露给前端的原生 API
│       ├── region_overlay.py # 冻结屏选区层、UIA 区域识别、合并重绘
│       ├── pin_window.py      # GDI 分层贴图窗口
│       ├── capture.py / output.py / config.py / paths.py
│       ├── input_sys.py       # 全局快捷键、托盘
│       └── i18n.py / ocr.py
├── installer/                 # 安装器构建源码
├── scripts/                   # 构建、图标、i18n 抽取脚本
├── docs/                      # 分析、架构、教程、测试记录
└── site/index.html            # 单页产品介绍 + 完整教程（中英可切换）
```

## 🔧 实现要点

- **冻结屏选区**：`mss` 抓取 BGRA 帧，通过 `UpdateLayeredWindow` 绘制全屏分层窗口；`WM_MOUSEMOVE` / `WM_TIMER` 驱动，16ms 合并重绘，60fps 级跟手体验。
- **智能区域识别**：按 z-order 枚举窗口并结合 UIA 网页块候选，带容差与迟滞，避免鼠标移动时压暗范围跳变造成闪屏。
- **贴图窗口**：`CreateDIBSection` + `UpdateLayeredWindow` 的独立分层窗口；各模块使用私有 `ctypes.WinDLL` 句柄，避免 `argtypes` 被互相覆盖。
- **双语**：前端中文源字符串经 `MutationObserver` + 占位符匹配实时替换，原生托盘菜单与 `t()` 同步热刷新，切换后立即生效、重启保持。
- **首帧与稳定性**：图片解码完成后双 rAF 才显示编辑器；原生侧有首帧确认、看门狗超时取消、Esc 三层兜底与桥失效重导航，避免白屏卡死。

## ⚠️ 已知边界

- 仅支持 **Windows x64**（依赖 WebView2 与 Win32 分层窗口）。
- **OCR** 与**在线更新**目前未接入真实引擎/服务，界面会明确提示"尚未配置"，不会返回伪造结果。
- 少数机器上 `pywebview` 的 WebView2 SDK 与 Runtime 组合可能不兼容，表现为偶发"JS 桥未就绪，取消本次截图"；重启程序或修复 Microsoft Edge WebView2 Runtime 后可恢复。
- 早期 Rust/Tauri 实验源码仅在本地保留，未编译，也不属于本仓库与交付版本。

## 📚 文档

| 文档 | 内容 |
|---|---|
| [使用教程](docs/06-使用教程.md) / [User Guide](docs/06-User-Guide.md) | 安装、截图、标注、贴图、设置、快捷键、FAQ |
| [单页产品介绍 + 教程](site/index.html) | 可离线打开的中英双语页面，适合 GitHub Pages / 官网 |
| [功能测试记录](docs/04-测试记录.md) | 逐项实测结果 |
| [开源发布清单](docs/07-开源发布清单.md) | 发布前步骤与后续操作 |
| [贡献指南](CONTRIBUTING.md)、[安全政策](SECURITY.md)、[第三方声明](THIRD_PARTY_NOTICES.md) | 开源协作 |

## 📄 许可证

本项目源码与文档采用 [MIT License](LICENSE)。第三方组件许可证见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

> 商标声明：MIT 授权不覆盖 LaputaSnap 名称、Logo（三片石墨蓝灰叶片 + 三枚工业橙三角形）、产品图标与 `laputa.icu` 网站，请勿用于暗示官方背书。

Copyright (c) 2026 Laputa · https://www.laputa.icu
