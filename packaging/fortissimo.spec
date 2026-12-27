# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for a one-folder macOS fortissimo kernel."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent
ENTRY = ROOT / "src" / "fortissimo" / "__main__.py"

PLOT_MODULES = {
    "fortissimo.plot",
    "fortissimo.plot_cli",
}
DEV_MODULES = {
    "fortissimo.devclient",
    "fortissimo.devserver",
}
hiddenimports = [
    name
    for name in collect_submodules("fortissimo")
    if name not in PLOT_MODULES and name not in DEV_MODULES
]

a = Analysis(
    [str(ENTRY)],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "PyQt5",
        "PyQt6",
        "PySide2",
        "PySide6",
        "IPython",
        "pytest",
        "matplotlib",
        "fortissimo.plot",
        "fortissimo.plot_cli",
        "fortissimo.devclient",
        "fortissimo.devserver",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="fortissimo",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch="universal2",
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="fortissimo",
)
