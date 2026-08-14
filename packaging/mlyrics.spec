# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for mlyrics. Builds a one-file, GUI (console-less) binary.

The app icon (packaging/mlyrics.png) is bundled as a data file so the window
icon can be set at runtime on both frozen and source installs.
"""

import os

PROJECT = os.path.abspath(os.path.join(SPECPATH, '..'))
ICON = os.path.join(PROJECT, 'packaging', 'mlyrics.png')
COLORSCHEMES = os.path.join(PROJECT, 'colorschemes')

a = Analysis(
    [os.path.join(PROJECT, 'main.py')],
    pathex=[PROJECT],
    binaries=[],
    datas=[(ICON, '.'), (COLORSCHEMES, 'colorschemes')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'PyQt5', 'PyQt6'],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='mlyrics',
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
)
