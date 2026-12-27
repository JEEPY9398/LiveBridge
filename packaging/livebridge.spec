# -*- mode: python ; coding: utf-8 -*-
"""Cross-platform PyInstaller spec for LiveBridge (Linux, Windows, macOS)."""

import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent

hiddenimports = [
    "keyring.backends.SecretService",
    "keyring.backends.kwallet",
    "keyring.backends.Windows",
    "keyring.backends.macOS",
    "keyring.backends.fail",
    "scipy.signal",
    "scipy.special._ufuncs",
] + collect_submodules("google.genai")

a = Analysis(
    [str(ROOT / "livebridge" / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        (str(ROOT / "assets"), "assets"),
        (str(ROOT / "LICENSE"), "."),
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "PySide6.QtWebEngine", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LiveBridge",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="LiveBridge",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="LiveBridge.app",
        bundle_identifier="org.livebridge.interpreter",
        info_plist={
            "NSMicrophoneUsageDescription": "LiveBridge requires microphone access for real-time speech translation.",
            "CFBundleShortVersionString": "1.0.0",
        },
    )
