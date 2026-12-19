# LaputaSnap

<p align="center">
  <img src="frontend/assets/logo.svg" alt="LaputaSnap" width="120" height="120" />
</p>

<p align="center">
  <strong>A lightweight Windows screenshot tool built for annotation.</strong><br />
  [English](README.md) | [简体中文](README.zh-CN.md) · [User Guide](docs/06-User-Guide.md) · [Landing page](https://tools.laputa.icu/snap/) · https://www.laputa.icu
</p>

**LaputaSnap** is a desktop screenshot and annotation tool for Windows: hit a
global hotkey, drag a region (or let it detect windows and web-page blocks),
then annotate, pixelate, pin to screen, save or copy — without uploading
anything.

Current version: **v2.3.0**, built with Python + pywebview (Edge WebView2),
packaged and tested on Windows x64.

---

## ✨ Features

| Area | Capabilities |
|---|---|
| **Capture** | Global hotkeys, fullscreen / region / window capture, frozen-screen overlay, automatic window & web-content region detection (UIA), size labels, magnifier and pixel hints, multi-monitor, high-DPI, optional mouse pointer, delayed capture, double-click the capture to finish and copy |
| **Annotation** | Arrow, speech bubble with draggable tail, step numbers, rectangle / ellipse / rounded square, curved arrow, polyline, pen, highlighter, eraser, mosaic / Gaussian blur / solid block; configurable color, stroke width, font size, font family, fill & outline; undo / redo / delete / clear |
| **Output** | PNG / JPG / WebP, clipboard as PNG, filename templates `{prefix} {time} {date}`, automatic `(1)(2)(3)` collision suffixes, date folders, export preview, auto-copy / open folder after export, original resolution |
| **Pin to screen** | Independent always-on-top borderless layered windows, drag, wheel zoom, double-click to restore 100%, multiple pins, border / shadow / position memory, close confirmation |
| **Settings** | Eight sections — General, Interface, Screenshot, Pin, Output, Control, Update, About; applied instantly and persisted |
| **Language & theme** | 16 interface languages with one-click switch (auto by system), light / dark / system theme, UI scaling, toolbar size and icon size, smart centred main & secondary toolbars, theme accent colour (8 presets + custom picker) synced across the editor, screenshot box and F1 selection box |
| **OS integration** | System tray, minimize-to-tray on close, launch at startup, customizable global hotkeys with conflict detection, recent capture history |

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

- `LaputaSnap-Setup-x64.exe` — installer, ~28 MB
- `LaputaSnap-Portable-x64.zip` — portable build, ~20 MB, settings written to
  `data/` next to the executable

Requirements: Windows 10/11 x64 and **Microsoft Edge WebView2 Runtime**
(usually preinstalled on Windows 11).

Build from source:

```powershell
python -m pip install pywebview mss pillow pystray keyboard pyinstaller
python scripts\build_python.py    # portable build + zip
python scripts\build_setup.py     # installer exe
```

---

## 🏗 Project Structure

```
LaputaSnap/
├── frontend/
│   ├── index.html              # Editor, Settings, native bridge
│   ├── pin.html               # Pinned-image window page
│   ├── i18n/                  # i18n runtime + en-US dictionary (~420 entries)
│   └── assets/                # Logo, tray icons, vendored Tailwind
├── desktop/
│   ├── run.py                 # Entry point
│   └── app/                   # Native layer
│       ├── main.py            # Window lifecycle, taskbar/tray, first-frame guards
│       ├── api.py             # Native API exposed to the front end
│       ├── region_overlay.py  # Frozen-screen overlay, UIA detection, merged repaint
│       ├── pin_window.py      # GDI layered pin window
│       ├── capture.py / output.py / config.py / paths.py
│       ├── input_sys.py       # Global hotkeys, tray
│       └── i18n.py / ocr.py
├── installer/                 # Installer build sources
├── scripts/                   # Build, icon and i18n extraction scripts
└── docs/                      # Guides and release checklist
```

## 🔧 Implementation Notes

- **Frozen overlay**: `mss` grabs BGRA frames drawn through
  `UpdateLayeredWindow`; `WM_MOUSEMOVE` / `WM_TIMER` drive a 16 ms merged
  repaint for smooth ~60 fps feedback.
- **Region detection**: z-order window enumeration plus UIA web-content
  candidates, with tolerance and hysteresis so moving the mouse never makes
  the dimming area jump.
- **Pin windows**: independent layered windows via `CreateDIBSection` +
  `UpdateLayeredWindow`; each module uses private `ctypes.WinDLL` handles to
  avoid shared `argtypes` collisions.
- **16-language UI**: Chinese source strings in the front end are replaced at
  runtime by a `MutationObserver` with placeholder matching; the native tray
  menu and system messages refresh in sync. Language names are shown in their
  own language, without country labels. Switching takes effect immediately and
  persists.
- **Startup robustness**: the editor is shown only after image decode + double
  rAF; native side adds first-frame confirmation, watchdog cancellation,
  three-layer Esc fallback and bridge re-navigation to avoid a stuck white screen.

## ⚠️ Known Limitations

- **Windows x64 only** (depends on WebView2 and Win32 layered windows).
- **OCR** is still not bundled; the UI clearly says "not configured" and never
  returns fake results. The **update checker** now reads the latest GitHub
  Release and links to the download page.
- On a few machines, an incompatible pywebview WebView2 SDK / Runtime pair may
  occasionally report "JS bridge not ready, capture cancelled". Restarting the
  app or repairing the Microsoft Edge WebView2 Runtime resolves it.
- An early experimental Rust/Tauri implementation is kept locally; it is
  unbuilt and is not part of this repository or the shipped application.

## 📚 Documentation

| Document | Contents |
|---|---|
| [User Guide](docs/06-User-Guide.md) / [使用教程](docs/06-使用教程.md) | Install, capture, annotate, pin, settings, hotkeys, FAQ |
| [Product page & guide](https://tools.laputa.icu/snap/) | Official bilingual page with full guide and FAQ |
| [Contributing](CONTRIBUTING.md), [Security](SECURITY.md), [Third-party notices](THIRD_PARTY_NOTICES.md) | Collaboration |

## 📄 License

Source code and documentation are licensed under the [MIT License](LICENSE).
See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for bundled components.

> Trademark: the MIT License does not grant rights to the LaputaSnap name, the
> logo (three slate blades + three industrial-orange triangles), product icons
> or the `laputa.icu` website. Please do not imply official endorsement.

Copyright (c) 2026 Laputa · https://www.laputa.icu
