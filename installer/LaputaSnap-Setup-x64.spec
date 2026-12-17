# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['F:/AI工作/2026-12-16-14-56-00/LaputaSnap/installer/setup.py'],
    pathex=[],
    binaries=[],
    datas=[('F:/AI工作/2026-12-16-14-56-00/LaputaSnap/installer/payload.zip', '.'), ('F:/AI工作/2026-12-16-14-56-00/LaputaSnap/installer/icon.ico', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='LaputaSnap-Setup-x64',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['F:/AI工作/2026-12-16-14-56-00/LaputaSnap/installer/icon.ico'],
)
