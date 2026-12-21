# LaputaSnap

<p align="center">
  <img src="frontend/assets/logo.svg" alt="LaputaSnap" width="120" height="120" />
</p>

<p align="center">
  <strong>A lightweight Windows screenshot tool built for annotation.</strong><br />
  [English](README.md) | [简体中文](README.zh-CN.md) · [User Guide](docs/06-User-Guide.md) · [Landing page](https://tools.laputa.icu/snap/) · https://www.laputa.icu
</p>

**LaputaSnap** is a desktop screenshot and annotation tool for Windows: press a
global hotkey, drag a region (or let it detect windows and web-page blocks),
then annotate, pixelate, pin to screen, save or copy — everything stays on your
machine, nothing is uploaded.

Current version: **v3.0.0**, rewritten in **C# (WinForms) on .NET Framework
4.8 with an embedded WebView2 user interface**. The previous Python + pywebview
implementation lives in `v2.x` tags and releases.

---

## ✨ Features

| Area | Capabilities |
|---|---|
| **Capture** | Global hotkeys, fullscreen / region / window capture, frozen-screen overlay, automatic window & web-content region detection (UIA), size labels, magnifier and pixel hints, multi-monitor, high-DPI, optional mouse pointer, delayed capture, double-click the capture to finish and copy |
| **Annotation** | Arrow, speech bubble with a draggable tail, step numbers, rectangle / ellipse / rounded square, curved arrow, polyline, pen, highlighter, eraser, mosaic / Gaussian blur / solid block; configurable color, stroke width, font size, font family, fill & outline; undo / redo / delete / clear |
| **Output** | PNG / JPG / WebP, clipboard as PNG, filename templates `{prefix} {time} {date}`, automatic `(1)(2)(3)` collision suffixes, date folders, export preview, auto-copy / open folder after export, original resolution |
| **Pin to screen** | Independent always-on-top borderless layered windows, drag, wheel zoom, double-click to restore 100%, multiple pins, border / shadow / position memory, close confirmation |
| **OCR** | Built-in offline OCR through Windows.Media.Ocr — no network, no extra download; detected text is shown as a selectable panel next to the capture |
| **Settings** | Eight sections — General, Interface, Screenshot, Pin, Output, Control, Update, About; applied instantly and persisted |
| **Language & theme** | **16 interface languages** with one-click switch (auto by system language), light / dark / system theme, UI scaling, toolbar size and icon size, smart centred main & secondary toolbars, theme accent colour (8 presets + custom picker) synced across the editor, screenshot box and F1 selection box |
| **OS integration** | System tray, minimize-to-tray on close, launch at startup, customizable global hotkeys with conflict detection, recent capture history, update check against GitHub Releases (automatic on startup, cached) |

The 16 interface languages: 简体中文, 繁體中文, English, 日本語, 한국어, Deutsch,
Français, Español, Italiano, Português, Nederlands, Polski, Русский, Türkçe,
Tiếng Việt, Bahasa Indonesia.

Default global hotkeys:

| Action | Hotkey |
|---|---|
| Region capture | `F1` |
| Fullscreen capture | `Ctrl+Shift+F` |
| Window capture | `Ctrl+Shift+W` |
| Show main window | `Ctrl+Shift+L` |
| Pin last capture | `Ctrl+Shift+P` |
| Cancel | `Esc` |

Annotation keys: `V` Select, `A` Arrow, `B` Bubble, `N` Step, `R` Rectangle,
`O` Ellipse, `C` Curved arrow, `L` Polyline, `P` Pen, `H` Highlighter,
`E` Eraser, `M` Mosaic; `Ctrl+Z` Undo, `Ctrl+Y` Redo, `Delete` Remove selected,
`Enter` Done and copy; double-clicking the capture does the same.

> Full instructions: [User Guide](docs/06-User-Guide.md), or open the
> [product page](https://tools.laputa.icu/snap/).

---

## 📦 Download & Install

Prebuilt binaries are published on **GitHub Releases** (only source lives in
Git):

- `LaputaSnap-Setup-x64-v3.0.0.exe` — installer, **~1.1 MB**
- `LaputaSnap-Portable-x64-v3.0.0.zip` — portable build, **~1.0 MB**, settings
  written to `data/` next to the executable

Why so small: the application is a single ~180 KB native executable plus the
front-end assets; there is no bundled runtime and no Python interpreter.

**Requirements**

| | |
|---|---|
| OS | Windows 10 (1809 or later) / Windows 11, x64 |
| Framework | .NET Framework 4.8 — built into Windows 10 1903+ and Windows 11 |
| WebView2 | Microsoft Edge WebView2 Runtime (preinstalled on Windows 11 and most updated Windows 10 machines). If it is missing, the app tells you and links to the official installer |

The installer defaults to `D:\Program Files\LaputaSnap` and its interface is in
English. Choose your own directory on the first page if you prefer; the portable
build needs no installation at all.

**Install** — run the setup, confirm the directory, done. Then press `F1`.
**Update** — Settings → Update checks GitHub Releases automatically on startup
and shows a download button when a newer tag exists.

---

## 🏗 Build from Source

No Visual Studio and no .NET SDK are required: the project is compiled with the
C# compiler that ships inside .NET Framework.

```powershell
# 1) compile + assemble the portable folder (out\LaputaSnap)
powershell -NoProfile -ExecutionPolicy Bypass -File build\build.ps1

# 2) build the portable zip and the setup exe (dist\)
powershell -NoProfile -ExecutionPolicy Bypass -File build\package.ps1
```

`build.ps1` calls
`C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe` with
`/langversion:5 /platform:x64 /target:winexe`; `package.ps1` zips the portable
folder and embeds the same payload into a self-contained installer
(`build\installer\Setup.cs`).

```
LaputaSnap/
├── src/                        # C# native layer (WinForms, no designer files)
│   ├── Program.cs              # Entry point, single instance, runtime bootstrap
│   ├── MainForm.cs             # Main window hosting WebView2, settings page, tray
│   ├── RegionSelect.cs         # Frozen-screen overlay, UIA detection, selection
│   ├── PinForm.cs              # Layered always-on-top pin windows
│   ├── Api.cs                  # Native API exposed to the front end (JSON bridge)
│   ├── Bridge.cs               # window.__TAURI_INTERNALS__ compatibility bridge
│   ├── ScreenCapture.cs        # DPI-aware GDI capture, cursor, monitor info
│   ├── OutputService.cs        # PNG/JPG/WebP encode, templates, clipboard
│   ├── OcrService.cs           # Windows.Media.Ocr wrapper
│   ├── HotkeyHook.cs/Hotkeys.cs# WH_KEYBOARD_LL global hotkeys
│   ├── Config.cs/AppPaths.cs   # Settings persistence, portable vs installed paths
│   ├── I18n.cs/Json.cs/Logger.cs/Native.cs/PinIcons.cs/PinShadow.cs
│   └── res/                    # app.ico, native i18n table, OCR helper script
├── frontend/                   # UI (HTML/CSS/JS, runs inside WebView2)
│   ├── index.html              # Editor + settings centre + native bridge
│   ├── pin.html                # Pinned-image window page
│   ├── i18n/                   # Runtime + 16 language dictionaries
│   └── assets/                 # Logo, tray icons, fonts, vendored Tailwind
├── lib/                        # Microsoft.Web.WebView2 SDK assemblies
├── build/                      # build.ps1, package.ps1, installer sources, icons
└── docs/                       # User guides
```

## 🔧 Implementation Notes

- **UI in WebView2, logic in C#**: the whole interface is the same HTML/CSS/JS
  front end as v2, but the native layer is now C#. A small bridge fakes
  `window.__TAURI_INTERNALS__` so the existing front-end code calls native
  methods through the WebView2 `postMessage`/`WebMessageReceived` channel.
- **Single small executable**: `/target:winexe` with `/platform:x64`; icons are
  embedded as a resource, hotkeys use a low-level keyboard hook
  (`WH_KEYBOARD_LL`) so `F1` is captured without stealing it system-wide.
- **Frozen overlay**: the screen is grabbed once into a bitmap and painted on a
  borderless full-screen window; UIA window/web-content candidates are filtered
  with tolerance and hysteresis so the highlighted box never flickers.
- **Pin windows**: per-window `CreateDIBSection` + `UpdateLayeredWindow` with a
  soft GDI shadow; each pin keeps its own zoom and position.
- **Offline OCR**: Windows.Media.Ocr through WinRT, no model download; the panel
  stays empty with an explicit message when the OCR language pack is missing.
- **16-language UI**: Chinese source strings are replaced at runtime from the
  selected dictionary; the native tray menu and system messages follow the same
  setting. Language names are shown in their own language.
- **Update check**: reads `api.github.com/repos/ilaputa/LaputaSnap/releases/latest`
  and, when the API is rate-limited, falls back to the
  `releases/latest` redirect. Results are cached (6 h on success, 2 min on
  failure) so the app never hammers GitHub.

## ⚠️ Known Limitations

- **Windows x64 only** (depends on WebView2 and Win32 layered windows).
- **WebView2 Runtime required**: it ships with Windows 11 and updated Windows 10,
  but a clean offline install of an old Windows 10 build may need the Evergreen
  runtime installed once.
- OCR quality depends on the OCR language packs installed in Windows.
- An early experimental Rust/Tauri implementation and an earlier WinUI 3
  prototype are kept locally; neither is part of this repository or the shipped
  application.

## 📚 Documentation

| Document | Contents |
|---|---|
| [User Guide](docs/06-User-Guide.md) / [使用教程](docs/06-使用教程.md) | Install, capture, annotate, pin, settings, hotkeys, FAQ |
| [Release notes v3.0.0](RELEASE_NOTES_v3.0.0.md) | What changed in the rewrite (English + 中文) |
| [Product page & guide](https://tools.laputa.icu/snap/) | Official bilingual page with full guide and FAQ |
| [Contributing](CONTRIBUTING.md), [Security](SECURITY.md), [Third-party notices](THIRD_PARTY_NOTICES.md) | Collaboration |

## 📄 License

Source code and documentation are licensed under the [MIT License](LICENSE).
See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for bundled components.

> Trademark: the MIT License does not grant rights to the LaputaSnap name, the
> logo (three slate blades + three industrial-orange triangles), product icons
> or the `laputa.icu` website. Please do not imply official endorsement.

Copyright (c) 2026 Laputa · https://www.laputa.icu
