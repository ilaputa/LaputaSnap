# Third-Party Notices

LaputaSnap is distributed under the MIT License (see `LICENSE`). The project
depends on, and the Windows binaries bundle, third-party components that remain
under their own licenses. This notice is provided for convenience only; the
authoritative terms are the license files shipped with each upstream project.

## .NET / Windows components

| Component | Used for | Upstream license |
|---|---|---|
| .NET Framework 4.8 (`System.*`, `System.Windows.Forms`, `System.Drawing`) | Application framework, compiled with the in-box `csc.exe` | .NET Framework is part of Windows; Microsoft terms apply |
| [Microsoft.Web.WebView2](https://learn.microsoft.com/microsoft-edge/webview2/) SDK (`lib/Microsoft.Web.WebView2.Core.dll`, `Microsoft.Web.WebView2.WinForms.dll`, `WebView2Loader.dll`) | Embedded browser hosting the UI | BSD-style / Microsoft redistributable terms (see the `LICENSE.txt` shipped with the SDK) |
| Windows.Media.Ocr (WinRT) | Offline OCR | Part of Windows; Microsoft terms apply |

## Front-end

| Component | Used for | Upstream license |
|---|---|---|
| [Tailwind CSS](https://tailwindcss.com/) (vendored as `frontend/assets/vendor/tailwind.js`) | Editor styles | MIT |
| [Inter](https://github.com/rsms/inter) (`frontend/assets/fonts/inter-*.woff2`) | UI typeface | SIL Open Font License 1.1 |
| [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) (`frontend/assets/fonts/jbmono-*.woff2`) | Numeric / monospace typeface | SIL Open Font License 1.1 |

## Platform components (not redistributed by this repository)

- **Microsoft Edge WebView2 Runtime** — part of Windows / installed by the user;
  governed by Microsoft's terms. LaputaSnap only calls its API and never bundles
  the runtime.
- **Windows SDK / system DLLs** — provided by the operating system.

## Historical note

Releases **v2.3.2 and earlier** were built with Python + pywebview and bundled
additional components (pywebview, mss, Pillow, pystray, keyboard, PyInstaller,
CPython). Those components are **no longer used since v3.0.0**. The binaries of
the old releases remain available unchanged, and their notices are recorded in
the corresponding tags.

## Trademark and branding

The MIT License grants rights to the **source code and documentation**. The
LaputaSnap name, logo (three slate blades + three industrial-orange triangles),
product icons and the `laputa.icu` website are not licensed under MIT. Please do
not use them to imply official endorsement of a fork or derivative product.

Copyright (c) 2026 Laputa.
