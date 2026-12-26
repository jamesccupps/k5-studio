# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build: one folder.

    python packaging/build_windows.py      (runs this, then makes the zip and the installer)

A folder rather than a single file: a single-file build unpacks itself to %TEMP% on every start,
which is slower and what antivirus engines dislike most about PyInstaller.
"""
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, "k5studio", "effects.bin"), "k5studio")],
    excludes=["pytest", "numpy", "PIL", "setuptools", "pip", "pkg_resources"],
)
exe = EXE(
    PYZ(a.pure), a.scripts, [],
    name="K5Studio",
    exclude_binaries=True,
    console=False,
    upx=False,                          # UPX packing is a large share of AV false positives
    disable_windowed_traceback=False,   # a crash should say so, not vanish
    icon=os.path.join(ROOT, "k5studio", "k5studio.ico"),
    version=os.path.join(ROOT, "build", "version_info.txt"),
)
COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="K5Studio")
