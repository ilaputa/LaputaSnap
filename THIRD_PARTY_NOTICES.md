# Third-Party Notices

LaputaSnap is distributed under the MIT License (see `LICENSE`). The project
depends on, and the Windows binaries bundle, third-party components that remain
under their own licenses. This notice is provided for convenience only; the
authoritative terms are the license files shipped with each upstream project.

## Python runtime dependencies

| Component | Used for | Upstream license |
|---|---|---|
| [pywebview](https://github.com/r0x0r/pywebview) | Native window / WebView2 bridge | BSD 3-Clause |
| [mss](https://github.com/BoboTiG/python-mss) | Screen capture | MIT |
| [Pillow](https://python-pillow.github.io/) | Image encode / decode / clipboard | HPND (PIL Software License) |
| [pystray](https://github.com/moses-palmer/pystray) | System tray icon and menu | LGPL-3.0 |
| [keyboard](https://github.com/boppreh/keyboard) | Global hotkeys | MIT |
| [PyInstaller](https://www.pyinstaller.org/) | Freezing the app into an exe | GPL-2.0 with bootloader exception |
| CPython / standard library | Runtime | Python Software Foundation License |

## Front-end

| Component | Used for | Upstream license |
|---|---|---|
| [Tailwind CSS](https://tailwindcss.com/) (vendored as `frontend/assets/vendor/tailwind.js`) | Editor styles | MIT |

## Platform components (not redistributed by this repository)

- **Microsoft Edge WebView2 Runtime** — part of Windows / installed by the user;
  governed by Microsoft's terms. LaputaSnap only calls its API.
- **Windows SDK / system DLLs** — provided by the operating system.

## Trademark and branding

The MIT License grants rights to the **source code and documentation**. The
LaputaSnap name, logo (three slate blades + three industrial-orange triangles),
product icons and the `laputa.icu` website are not licensed under MIT. Please do
not use them to imply official endorsement of a fork or derivative product.

Copyright (c) 2026 Laputa.
