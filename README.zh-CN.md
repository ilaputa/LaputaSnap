# LaputaSnap

<p align="center">
  <img src="frontend/assets/logo.svg" alt="LaputaSnap" width="120" height="120" />
</p>

<p align="center">
  <strong>为标注而生的轻量 Windows 截图工具。</strong><br />
  [English](README.md) | [简体中文](README.zh-CN.md) · [使用教程](docs/06-使用教程.md) · [官网](https://tools.laputa.icu/snap/) · https://www.laputa.icu
</p>

**LaputaSnap** 是一款 Windows 桌面截图与标注工具：按下全局快捷键，拖出选区
（或让它自动识别窗口与网页区块），然后标注、打码、贴图、保存或复制 —— 全部在
本机完成，不上传任何内容。

当前版本 **v3.0.1**，已从 Python + pywebview 重写为 **C#（WinForms）+
.NET Framework 4.8，界面仍由内嵌 WebView2 渲染**。旧的 Python 实现保留在
`v2.x` 的 tag 与 Release 中。

---

## ✨ 功能

| 模块 | 能力 |
|---|---|
| **截图** | 全局快捷键、全屏 / 区域 / 窗口截图、冻结画面遮罩、自动识别窗口与网页区块（UIA）、尺寸标签、放大镜与像素提示、多显示器、高 DPI、可选鼠标指针、延时截图、双击截图画布即完成并复制 |
| **标注** | 箭头、带可拖动尾巴的气泡、序号、矩形 / 椭圆 / 圆角矩形、弧形箭头、折线、画笔、荧光笔、橡皮擦、马赛克 / 高斯模糊 / 色块；颜色、线宽、字号、字体、填充与描边均可调；撤销 / 重做 / 删除 / 清空 |
| **输出** | PNG / JPG / WebP、以 PNG 复制到剪贴板、文件名模板 `{prefix} {time} {date}`、同名自动加 `(1)(2)(3)`、按日期建文件夹、导出预览、导出后自动复制 / 打开目录、保持原始分辨率 |
| **贴图** | 独立置顶无边框分层窗口、拖动、滚轮缩放、双击还原 100%、多张贴图、边框 / 阴影 / 位置记忆、关闭确认 |
| **OCR** | 内置离线识别，走 Windows.Media.Ocr，无需联网、无需下载模型；识别结果在截图旁以可选中面板显示 |
| **设置** | 八大分区：常规、界面、截图、贴图、输出、控制、更新、关于；即时生效并持久保存 |
| **多语言与主题** | **16 种界面语言**，一键切换（默认跟随系统），浅色 / 深色 / 跟随系统主题，界面缩放、工具栏尺寸与图标尺寸、主副工具栏智能居中，主题强调色（8 种预设 + 自定义取色）同步到编辑器、截图框与 F1 选区框 |
| **系统集成** | 系统托盘、关闭即最小化到托盘、开机自启、可自定义全局快捷键并检测冲突、最近截图历史、从 GitHub Releases 检查更新（启动自动检查 + 缓存） |

16 种界面语言：简体中文、繁體中文、English、日本語、한국어、Deutsch、Français、
Español、Italiano、Português、Nederlands、Polski、Русский、Türkçe、
Tiếng Việt、Bahasa Indonesia。

默认全局快捷键：

| 功能 | 快捷键 |
|---|---|
| 区域截图 | `F1` |
| 全屏截图 | `Ctrl+Shift+F` |
| 窗口截图 | `Ctrl+Shift+W` |
| 显示主窗口 | `Ctrl+Shift+L` |
| 贴出最近一次截图 | `Ctrl+Shift+P` |
| 取消 | `Esc` |

标注快捷键：`V` 选择、`A` 箭头、`C` 弧形箭头、`B` 气泡、`T` 文字、`N` 序号、
`R` 矩形、`O` 椭圆、`L` 折线、`P` 画笔、`H` 荧光笔、`E` 橡皮擦、`M` 马赛克；
`Ctrl+Z` 撤销、`Ctrl+Y` 重做、`Delete` 删除选中、`Enter` 完成并复制；
双击截图画布效果相同。

> 完整说明见 [使用教程](docs/06-使用教程.md)，或直接打开
> [产品页](https://tools.laputa.icu/snap/)。

---

## 📦 下载与安装

可执行文件发布在 **GitHub Releases**（仓库里只有源码）：

- `LaputaSnap-Setup-x64-v3.0.1.exe` —— 安装版，**约 1.1 MB**
- `LaputaSnap-Portable-x64-v3.0.1.zip` —— 便携版，**约 1.0 MB**，配置写在
  程序旁的 `data/` 目录

为什么这么小：程序本体只是一个约 180 KB 的原生 exe 加前端资源，既没有打包运行时，
也没有 Python 解释器。

**运行要求**

| | |
|---|---|
| 系统 | Windows 10（1903 及以上）/ Windows 11，64 位 |
| 框架 | .NET Framework 4.8 —— Windows 10 1903+ 与 Windows 11 已内置 |
| WebView2 | Microsoft Edge WebView2 运行时（Windows 11 与大多数已更新的 Windows 10 已内置）。若缺失，程序会给出提示并指向官方安装包 |

安装版默认安装到 `D:\Program Files\LaputaSnap`，安装界面默认英文；也可以在
第一页自行选择目录。便携版免安装，解压即用。

**安装** —— 运行安装包，确认目录，完成，然后按下 `F1`。
**更新** —— 设置 → 更新，启动时自动查询 GitHub Releases，有新版本时显示下载按钮。

---

## 🏗 从源码构建

不需要 Visual Studio，也不需要 .NET SDK：直接用 .NET Framework 自带的 C# 编译器。

```powershell
# 1) 编译并组装便携目录（out\LaputaSnap）
powershell -NoProfile -ExecutionPolicy Bypass -File build\build.ps1

# 2) 生成便携 zip 与安装版 exe（dist\）
powershell -NoProfile -ExecutionPolicy Bypass -File build\package.ps1
```

`build.ps1` 调用
`C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe`，参数为
`/langversion:5 /platform:x64 /target:winexe`；`package.ps1` 把便携目录打成
zip，并把同一份内容嵌入到自解压安装程序（`build\installer\Setup.cs`）中。

```
LaputaSnap/
├── src/                        # C# 原生层（WinForms，无设计器文件）
│   ├── Program.cs              # 入口、单实例、运行时引导
│   ├── MainForm.cs             # 承载 WebView2 的主窗口、设置页、托盘
│   ├── RegionSelect.cs         # 冻结画面遮罩、UIA 识别、选区交互
│   ├── PinForm.cs              # 置顶分层贴图窗口
│   ├── Api.cs                  # 暴露给前端调用的原生 API（JSON 桥）
│   ├── Bridge.cs               # window.__TAURI_INTERNALS__ 兼容桥
│   ├── ScreenCapture.cs        # 高 DPI GDI 截图、鼠标指针、显示器信息
│   ├── OutputService.cs        # PNG/JPG/WebP 编码、文件名模板、剪贴板
│   ├── OcrService.cs           # Windows.Media.Ocr 封装
│   ├── HotkeyHook.cs/Hotkeys.cs# WH_KEYBOARD_LL 全局快捷键
│   ├── Config.cs/AppPaths.cs   # 配置持久化、便携/安装路径区分
│   ├── I18n.cs/Json.cs/Logger.cs/Native.cs/PinIcons.cs/PinShadow.cs
│   └── res/                    # app.ico、原生多语言表、OCR 辅助脚本
├── frontend/                   # 界面（HTML/CSS/JS，运行在 WebView2 内）
│   ├── index.html              # 编辑器 + 设置中心 + 原生桥
│   ├── pin.html                # 贴图窗口页面
│   ├── i18n/                   # 运行时与 16 份语言包
│   └── assets/                 # Logo、托盘图标、字体、内置 Tailwind
├── lib/                        # Microsoft.Web.WebView2 SDK 程序集
├── build/                      # build.ps1、package.ps1、安装程序源码、图标
└── docs/                       # 使用教程
```

## 🔧 实现要点

- **界面在 WebView2，逻辑在 C#**：界面仍是 v2 那套 HTML/CSS/JS，原生层换成 C#。
  通过伪造 `window.__TAURI_INTERNALS__`，前端原有代码即可经 WebView2 的
  `postMessage` / `WebMessageReceived` 通道调用原生方法。
- **单文件小体积**：`/target:winexe /platform:x64`，图标作为资源嵌入；快捷键走低级
  键盘钩子（`WH_KEYBOARD_LL`），因此能独占 `F1` 而不影响其它程序。
- **冻结遮罩**：整屏一次性抓到内存位图后画在无边框全屏窗口上；UIA 给出的窗口 /
  网页区块候选会做容差与滞回过滤，鼠标移动时高亮框不会跳动。
- **贴图窗口**：每张图各自 `CreateDIBSection` + `UpdateLayeredWindow`，配 GDI 柔和
  投影；缩放与位置分别记忆。
- **离线 OCR**：通过 WinRT 调用 Windows.Media.Ocr，不联网、不下模型；缺少对应
  OCR 语言包时面板给出明确提示而不是假数据。
- **16 语言界面**：以中文为源串，运行时按所选语言包替换；原生托盘菜单与系统提示
  同步跟随。语言名称使用该语言自身的写法。
- **更新检查**：读取 GitHub Releases（`api.github.com/.../releases/latest`），
  被限流时回退到 `releases/latest` 跳转解析 tag；结果缓存（成功 6 小时、失败
  2 分钟），不会频繁请求 GitHub。

## ⚠️ 已知限制

- **仅支持 Windows x64**（依赖 WebView2 与 Win32 分层窗口）。
- **需要 WebView2 运行时**：Windows 11 与已更新的 Windows 10 自带；个别离线老系统
  需手动装一次 Evergreen 运行时。
- OCR 识别质量取决于系统已安装的 OCR 语言包。

## 📚 文档

| 文档 | 内容 |
|---|---|
| [User Guide](docs/06-User-Guide.md) / [使用教程](docs/06-使用教程.md) | 安装、截图、标注、贴图、设置、快捷键、常见问题 |
| [v3.0.1 更新说明](RELEASE_NOTES_v3.0.1.md) | 这一版修了什么（中英双语） |
| [v3.0.0 更新说明](RELEASE_NOTES_v3.0.0.md) | 原生重写这一版改了什么（中英双语） |
| [产品页与指南](https://tools.laputa.icu/snap/) | 官方中文页面，含完整教程与 FAQ |
| [贡献指南](CONTRIBUTING.md)、[安全策略](SECURITY.md)、[第三方声明](THIRD_PARTY_NOTICES.md) | 协作相关 |

## 📄 许可

源码与文档采用 [MIT License](LICENSE)。随附组件见
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

> 商标：MIT 许可不授予 LaputaSnap 名称、Logo（三片石板刀锋 + 三枚工业橙三角）、
> 产品图标以及 `laputa.icu` 站点的使用权，请勿暗示官方背书。

Copyright (c) 2026 Laputa · https://www.laputa.icu
