"""点「更新」之后：写好作业文件，叫起 update.exe，然后自己退出。

为什么不在进程里下载再覆盖安装：
    安装包会把 $INSTDIR\\app 与 runtime 删掉重铺，而"正在运行的自己"就在这两个目录里，
    Windows 不允许删除正被占用的 exe/dll。所以更新的活交给安装目录里的 update.exe：
    主程序只负责把「更新到哪个版本、从哪几条线路下、装在哪」写成一份 JSON 就退出，
    由 update.exe 弹窗、测速、下载、静默安装，装完再把程序拉起来。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

JOB_DIR = Path(tempfile.gettempdir()) / "github-appstore"
JOB_FILE = JOB_DIR / "update-job.json"


def install_dir() -> Path:
    """程序本体所在目录（安装版就是 $LOCALAPPDATA\\Programs\\GitHub App Store）。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    # 打包后 ghas/ 在 <INSTDIR>\app\ghas，安装根目录是再往上一级（update.exe 与 runtime 在那）
    app_dir = Path(__file__).resolve().parent.parent
    for candidate in (app_dir, app_dir.parent):
        if (candidate / "runtime").is_dir() or (candidate / "update.exe").is_file():
            return candidate
    return app_dir  # 开发环境：项目根


def updater_script() -> Path:
    for base in (install_dir(), install_dir() / "app"):
        candidate = base / "updater" / "main.pyw"
        if candidate.is_file():
            return candidate
    return install_dir() / "updater" / "main.pyw"


def available() -> bool:
    """这台机器上有没有更新器：安装版有 update.exe，开发环境有 updater/main.pyw。"""
    if (install_dir() / "update.exe").is_file():
        return True
    return updater_script().is_file()


def write_job(info, assets: list[dict] | None = None, dark: bool = True,
              accent: str = "#2F81F7", parent_pid: int | None = None) -> Path:
    """把更新任务写成 JSON，update.exe 起来后自己读。"""
    from .constants import DOWNLOAD_MIRRORS

    root = install_dir()
    job = {
        "from": getattr(info, "current", ""),
        "to": getattr(info, "latest", ""),
        "install_dir": str(root),
        "pythonw": str(root / "runtime" / "pythonw.exe"),
        "entry": str(root / "app" / "run.py"),
        "assets": assets or _assets_of(info),
        # 六条加速线路 + 直连兜底：更新器会并发测速，自己挑最快的那条
        "mirrors": [list(pair) for pair in DOWNLOAD_MIRRORS],
        "parent_pid": parent_pid if parent_pid is not None else os.getpid(),
        "flavor": current_flavor(),
        "dark": bool(dark),
        "accent": accent,
        "created": time.time(),
    }
    JOB_DIR.mkdir(parents=True, exist_ok=True)
    JOB_FILE.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
    return JOB_FILE


def current_flavor() -> str:
    """当前装的是哪一族：ps6（Python 3.12 + PySide6）/ qt5（Python 3.8 + PyQt5）。

    更新器靠它挑包 —— 按已装的运行时挑，而不是按系统版本（兼容模式会把
    Win10 报成 6.1，导致误拿 for_Win7 包，装完两套运行时混在一起就打不开）。
    """
    runtime = install_dir() / "runtime"
    if (runtime / "python312.dll").is_file():
        return "ps6"
    if (runtime / "python38.dll").is_file():
        return "qt5"
    return ""


def _assets_of(info) -> list[dict]:
    """把发行版附件转成更新器认的格式（带 win7 标记，让它自己按系统挑）。"""
    items = getattr(info, "all_assets", None) or []
    if items:
        return [{"name": name, "size": size, "url": url} for name, size, url in items]
    if getattr(info, "url", ""):
        return [{"name": info.asset_name, "size": info.asset_size, "url": info.url}]
    return []


def launch(info, dark: bool = True, accent: str = "#2F81F7",
           assets: list[dict] | None = None) -> tuple[bool, str]:
    """叫起更新器。返回 (是否成功叫起, 说明)。"""
    job = write_job(info, assets=assets, dark=dark, accent=accent)
    root = install_dir()
    exe = root / "update.exe"
    try:
        if sys.platform.startswith("win") and exe.is_file():
            flags = 0
            if hasattr(subprocess, "DETACHED_PROCESS"):
                flags |= subprocess.DETACHED_PROCESS  # 别跟着主程序一起被关掉
            if hasattr(subprocess, "CREATE_NO_WINDOW"):
                flags |= subprocess.CREATE_NO_WINDOW
            subprocess.Popen([str(exe)], cwd=str(root), close_fds=True,
                             creationflags=flags)
            return True, str(job)
        script = updater_script()
        if sys.platform.startswith("win"):
            python = root / "runtime" / "pythonw.exe"
            if not python.is_file():
                python = Path(sys.executable)
            subprocess.Popen([str(python), str(script)], cwd=str(root), close_fds=True)
            return True, str(job)
        # 非 Windows（开发自测）：用当前解释器把窗口拉起来
        subprocess.Popen([sys.executable, str(script)], cwd=str(root), close_fds=True)
        return True, str(job)
    except Exception as exc:  # noqa: BLE001
        return False, f"{exc}"


__all__ = ["available", "current_flavor", "install_dir", "launch", "updater_script", "write_job"]
