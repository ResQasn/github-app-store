# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置（Windows / macOS / Linux 通用）。

    pyinstaller ghas.spec            # 出 dist/GitHubAppStore/
    pyinstaller ghas.spec --noconfirm

要点：
- 内置应用目录 ghas/data/catalog.json 必须进包，否则首屏没有内容；
- 内置翻译模型（601 MB）**不进安装包**，运行时按需下载，装完提示用户点一次下载；
- ctranslate2 / sentencepiece 若已安装则一并打包（翻译才能用），没装也能跑（退回词表）；
- 跑一次的产物是「目录版」，比 onefile 启动快 2～3 倍，也更适合安装包。
"""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH)
ICON = ROOT / "assets" / ("app.ico" if sys.platform.startswith("win") else "app-1024.png")

datas = [(str(ROOT / "ghas" / "data" / "catalog.json"), "ghas/data")]

hiddenimports = [
    "markdown.extensions.fenced_code",
    "markdown.extensions.tables",
    "markdown.extensions.sane_lists",
]
for module in ("ctranslate2", "sentencepiece"):
    try:
        __import__(module)
        hiddenimports += collect_submodules(module)
    except Exception:  # 没装就不带，程序会退回词表翻译
        pass

excludes = [
    "tkinter",
    "torch",
    "numpy.testing",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.Qt3DCore",
    "PySide6.QtMultimedia",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtPdf",
    "PySide6.QtDesigner",
]

a = Analysis(
    [str(ROOT / "run.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GitHubAppStore",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # 窗口版：不弹黑框
    disable_windowed_traceback=False,
    icon=str(ICON) if ICON.exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="GitHubAppStore",
)
