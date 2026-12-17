# Contributing / 贡献指南

Thanks for your interest in improving LaputaSnap.

## Ways to help

- Report a bug or suggest a feature in **Issues**. Please include the Windows
  version, app version (`v2.1.6` or later), reproduction steps, and a screenshot
  or log excerpt where possible.
- Improve documentation or translations (`frontend/i18n/`). The product
  landing page is maintained on the project website, not in this repository.
- Submit a pull request for a focused fix. Keep changes small and explain the
  motivation.

## Development setup

LaputaSnap is a Python + pywebview app with a single-page HTML front end.

```powershell
python -m pip install pywebview mss pillow pystray keyboard pyinstaller
python scripts\build_python.py    # portable build + zip
python scripts\build_setup.py     # installer exe
```

The front end can be opened directly in a browser for UI regression testing;
native bridges only activate inside the desktop shell.

## Conventions

- UI strings in `frontend/index.html` are Chinese source strings. Translations
  live in `frontend/i18n/en-US.js` and are applied at runtime by
  `frontend/i18n/i18n.js` (uses `{0}`, `{1}` placeholders and
  `data-i18n-ignore`). When adding a string, run `python scripts/i18n_extract.py`.
- Keep the native API in `desktop/app/api.py` in sync with the JS bridge.
- Build artefacts (`dist/`, `release/`, `build*`) must not be committed.
- By contributing you agree that your work is licensed under the project's MIT
  License.

## Note on the Rust tree

An early experimental Rust/Tauri tree is kept locally and is not part of this
repository. It is not the shipped application; please do not open pull requests
against it.
