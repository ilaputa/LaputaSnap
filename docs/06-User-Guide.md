# LaputaSnap User Guide (v3.0.0)

> [中文版](06-使用教程.md) · [Back to README](../README.md) · [Product page](https://tools.laputa.icu/snap/)

This guide covers the Windows desktop build of LaputaSnap. Everything runs
**locally** — captures and settings are never uploaded to a server.

---

## 1. Install & First Run

**Requirements**: Windows 10/11 x64 with the **Microsoft Edge WebView2
Runtime** installed (usually preinstalled on Windows 11; if prompted at
startup, install the "WebView2 Runtime Evergreen" package from Microsoft).

Pick either build:

| Build | How to use | Data location |
|---|---|---|
| Installer `LaputaSnap-Setup-x64-v3.0.0.exe` | Run it and confirm the folder — the default is `D:\Program Files\LaputaSnap`, falling back to a per-user folder when `D:` is not writable | User directories such as `%APPDATA%\LaputaSnap` |
| Portable `LaputaSnap-Portable-x64-v3.0.0.zip` | Unzip anywhere and run `LaputaSnap.exe` | `data\` next to the executable |

The installer UI is English: it offers **Create a desktop shortcut**, **Create a
Start menu shortcut** and **Launch LaputaSnap after installation** (all on by
default), and registers the app under **Settings → Apps → Installed apps** for a
clean uninstall.

After launch the app lives in the **system tray** (dark icon at bottom right).
Left-click the tray icon to open the main window, right-click for capture,
settings and exit. Closing the main window only minimizes to the tray by
default; choose **Exit** from the tray menu to fully quit.

---

## 2. Your First Capture

1. Press **`F1`** from anywhere (no need to open the app first).
2. The screen freezes into a translucent overlay. Moving the mouse
   automatically highlights **windows and web-page content blocks** with a size
   label; you can also **left-drag** to draw a custom region.
   - A magnifier and pixel hints help align edges.
   - `Ctrl+Shift+F` captures the fullscreen, `Ctrl+Shift+W` the active window.
   - Changed your mind? `Esc` or right-click cancels.
3. Releasing the mouse opens the **annotation editor** with the capture ready.
4. Press `Enter` (or click "Done and copy") to put the result on the clipboard,
   then `Ctrl+V` anywhere. **Double-clicking the capture** does the same: it
   finishes the capture and copies it to the clipboard.

> The very first capture may take an extra fraction of a second while the UI
> warms up; subsequent captures respond immediately.

---

## 3. Annotation Editor

The top bar holds the tools; the second row holds style options for the active
tool. Every tool has a keyboard shortcut — `A` picks the arrow tool in whatever
variant is active, `C` switches it to the curved arrow:

| Key | Tool | Key | Tool |
|---|---|---|---|
| `V` | Select / move | `A` | Arrow (current variant) |
| `B` | Speech bubble | `C` | Arrow → curved variant |
| `T` | Text | `N` | Step number |
| `R` | Rectangle | `O` | Circle / ellipse |
| `L` | Polyline | `P` | Pen |
| `H` | Highlighter | `E` | Eraser |
| `M` | Mosaic | | |

General: `Ctrl+Z` undo, `Ctrl+Y` redo, `Delete` remove selected, `Esc` cancel
the current action, and "Clear all annotations" wipes them in one click.

Useful details:

- **Speech bubble**: after placing it, drag the **tail** to change direction and
  length; select it to edit text, background color, solid/transparent and corner
  style.
- **Step numbers**: consecutive clicks auto-increment from the configured start
  number — handy for step-by-step instructions.
- **Mosaic / privacy masking**: three modes — pixelate (samples the actual
  capture pixels), Gaussian blur (softer), and solid block (opaque color).
  Default strength and color live in the Interface section.
- **Polyline**: click point by point, finish with double-click or `Enter`.
- **Toolbar alignment**: when the capture sits in the centre of a monitor, the
  main toolbar and the secondary toolbar centre together on the same axis; near
  the left or right edge they align adaptively so nothing goes off screen.
  Settings → Interface → Menu bar alignment: Auto (default), Always centred,
  Always edge-aligned.
- Letter shortcuts are ignored while a text field has focus, so typing never
  switches tools.

---

## 4. Save, Copy & File Naming

- **Copy**: `Enter` / "Done and copy" / double-click the capture. General
  settings can close the editor and show a confirmation after copying.
- **Save**: click "Save image" — **PNG / JPG / WebP** with adjustable quality.
- **File name**: Settings → Output → filename template, supporting `{prefix}`,
  `{time}` and `{date}`; the extension follows the chosen format.
- **No overwrites**: collision numbering is on by default, so same-second
  duplicates become `(1)`, `(2)` and existing files are never replaced.
- **Folder**: `Pictures/LaputaSnap` by default; optional date subfolders, export
  preview, auto-copy and "open folder after export".
- **History**: kept separately from image files; clearing history does not
  delete exported pictures.

---

## 5. Pin to Screen

Click "Pin to screen" in the editor (tooltip `F3`), or use the global hotkey
`Ctrl+Shift+P` to pin the most recent capture.

- A pin is a separate borderless always-on-top window: **drag** it, **wheel to
  zoom**, **double-click to restore 100% scale**.
- Multiple pins are allowed by default — useful for comparing documents, code
  or prices.
- Settings → Pin controls default scale/opacity, border and shadow, size info,
  close button, close confirmation and position memory.

---

## 6. Settings

Open Settings from the main window or tray menu. **Eight sections**, applied
immediately and persisted:

| Section | What it controls |
|---|---|
| General | Launch at startup, start minimized to tray, minimize-to-tray on close, auto-enter editor / auto-copy after capture, remember last region, recent capture count |
| Interface | **UI language**, light/dark/system theme, UI scale, toolbar size & icon size, menu bar alignment (auto / centred / edge), default annotation color/width/font/bubble style, mosaic strength & color |
| Screenshot | Default mode, delay, include mouse pointer, multi-monitor policy, mask opacity, magnifier, aspect-ratio lock, OCR switches |
| Pin | Always-on-top, scale, opacity, border, dragging, multiple pins, position memory, close confirmation |
| Output | Save folder, filename template and time format, collision numbering, format & quality, export scale, post-export behavior, clipboard PNG |
| Control | Global hotkey customization (click to record, clear, conflict detection), annotation shortcut reference |
| Update | Check on startup, notification style, stable / beta channel |
| About | Version, brand and copyright information |

**Switch language**: Settings → Interface → UI language: Auto (follow system) or
one of 16 languages (简体中文, 繁體中文, English, 日本語, 한국어, Deutsch,
Français, Español, Italiano, Português, Nederlands, Polski, Русский, Türkçe,
Tiếng Việt, Bahasa Indonesia). Names are shown in their own language without
country labels. The main window, toolbar, Settings and the native tray menu all
refresh **immediately**, and the choice persists across restarts.

---

## 7. Hotkey Reference

| Action | Default |
|---|---|
| Region capture | `F1` |
| Fullscreen capture | `Ctrl+Shift+F` |
| Window capture | `Ctrl+Shift+W` |
| Show main window | `Ctrl+Shift+L` |
| Pin last capture | `Ctrl+Shift+P` |
| Cancel | `Esc` |
| Done and copy | `Enter` |

Global hotkeys are recorded one by one in Settings → Control. Conflicts with
other apps or with each other are flagged in red.

---

## 8. FAQ

**Q: F1 does nothing.**
Check that the tray icon is present (app still running), then verify in
Settings → Control that `F1` has not been cleared or conflicts with other
software. Some laptops require the `Fn` combination.

**Q: F1 leaves a white overlay, or startup reports "WebView2 initialization failed".**
The embedded browser component did not start, almost always because the
**Microsoft Edge WebView2 Runtime** is missing, outdated or damaged. Install or
repair the "Evergreen Runtime" from Microsoft (updating Edge also updates it),
restart the app, then press `F1` again. A white overlay is never fatal — press
`Esc` to leave it.

**Q: The OCR button produces nothing.**
OCR now runs offline through the Windows built-in Windows.Media.Ocr engine, so no
download is needed. If the panel says no OCR language is available, install the
matching OCR language pack in Windows settings (optional feature) and try again.

**Q: "Check for updates" says the service is not configured.**
That message is gone in v3.0.0: the app reads GitHub Releases directly, checks
silently once at startup, falls back to the releases/latest redirect when the
GitHub API is rate-limited, and never fakes "you're up to date".

**Q: The region box flickers or feels slow inside a browser.**
Detection uses UIA web-content candidates plus z-order enumeration with
tolerance and time hysteresis. If it still feels off, disable the relevant
auto-detection option in Settings → Screenshot, or simply drag a custom region.

**Q: The app briefly appears in the taskbar at startup.**
The main window is created hidden, so no taskbar entry is produced: the app
removes the startup entry through `ITaskbarList::DeleteTab` and
`WS_EX_TOOLWINDOW`, and watches window handles for late entries. If you still see
one, it is usually the Windows icon/taskbar cache — restart Explorer.

**Q: Where are images and settings stored? Are they uploaded?**
Installed builds use user directories; portable builds use `data/`. All
processing is local — the app does not transmit captures, annotations or
settings.

**Q: How do I exit or uninstall completely?**
Tray right-click → Exit. Installed builds uninstall through Windows "Apps &
features" (exported pictures are preserved). For the portable build, delete the
unzipped folder (back up `data/` first).

---

## 9. Feedback & Open Source

- Project site & docs: <https://www.laputa.icu>
- Issues & contributions: see `CONTRIBUTING.md` / `SECURITY.md`
- License: MIT for source and docs; logo and branding are not covered
