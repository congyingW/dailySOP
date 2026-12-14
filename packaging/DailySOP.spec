# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：onedir，产物只有 DailySOP.exe + portable.txt。

要点：
* 除 PySide6 外没有第三方依赖（Excel 导出用内置的 services/xlsx_writer.py），
  所以 PyInstaller 会把全部 Python 代码、图标等打进 exe 自身；
* 只收集真正用到的 Qt 模块，不再全量收集 PySide6 子模块。
"""
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent          # .../DailySOP
RES = ROOT / "resources"

# 项目代码里用到的 Qt 模块 + 图标插件（.png/.ico 加载时需要）
QT_MODULES = [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
]
hiddenimports = collect_submodules("PySide6.QtCore")
hiddenimports += collect_submodules("PySide6.QtGui")
hiddenimports += collect_submodules("PySide6.QtWidgets")
hiddenimports += [
    "PySide6.plugins.imageformats",
    "PySide6.plugins.iconengines",
    "PySide6.plugins.platforms",
    "PySide6.plugins.styles",
]
hiddenimports = sorted(set(hiddenimports))

EXCLUDES = [
    "tkinter", "unittest", "pytest", "openpyxl",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtQuick3D", "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtQml",
    "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtNetwork", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtOpenGL",
    "PySide6.QtDBus", "PySide6.QtHelp", "PySide6.QtDesigner", "PySide6.QtUiTools",
    "PySide6.QtAxContainer", "PySide6.QtRemoteObjects", "PySide6.QtSerialPort",
    "PySide6.QtBluetooth", "PySide6.QtXml", "PySide6.QtSvg", "PySide6.QtQuick",
    "PySide6.QtStateMachine", "PySide6.QtConcurrent",
]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[(str(RES / "app.ico"), "resources"), (str(RES / "app.png"), "resources")],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=True,          # 代码进 exe 内部归档，不再单独生成文件
)
pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="DailySOP",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(RES / "app.ico") if (RES / "app.ico").exists() else None,
    exclude_binaries=False,
)
