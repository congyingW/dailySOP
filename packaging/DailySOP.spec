# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：onedir + 启动即便携模式。

产物：dist/DailySOP/DailySOP.exe（整个 DailySOP 目录就是便携包，拷到 U 盘即可用）
数据：exe 同级的 data/ 目录（portable.txt 让程序一启动就进便携模式）。
"""
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent          # .../DailySOP
RES = ROOT / "resources"

block_cipher = None

hiddenimports = collect_submodules("PySide6")
hiddenimports += ["openpyxl", "sqlite3"]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[(str(RES), "resources")],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "unittest",
        "pytest",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtQuick3D",
        "PySide6.QtMultimedia",
        "PySide6.QtPdf",
        "PySide6.QtQml",
        "PySide6.Qt3DCore",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DailySOP",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(RES / "app.ico") if (RES / "app.ico").exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="DailySOP",
)
