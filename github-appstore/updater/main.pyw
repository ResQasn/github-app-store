#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""GitHub App Store 独立更新器（update.exe 启动的就是这个）。

为什么要单独一个程序：
    「下载安装包 → 覆盖安装」这条老路要在运行中的进程里删除自己所在的目录，
    Windows 不允许；而且下载期间主程序退出后没人给用户任何反馈，看着就像卡死了。
    所以更新交给这个独立窗口：主程序把参数写成一个 job 文件就退出，这里负责
    等它退干净、挑最快的镜像、下新版本、静默安装、再把程序启动回来。

它不 import 主程序的任何模块（主程序可能正被替换掉），只依赖安装目录里的
runtime 与 assets。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request

APP_NAME = "GitHub App Store"
JOB_DIR = os.path.join(tempfile.gettempdir(), "github-appstore")
JOB_FILE = os.path.join(JOB_DIR, "update-job.json")
LOG_FILE = os.path.join(JOB_DIR, "updater.log")

SPEED_BYTES = 2 * 1024 * 1024   # 每条线路试下 2 MB，够看出快慢又不浪费时间
SPEED_TIMEOUT = 6.0
CHUNK = 256 * 1024


# ---------------------------------------------------------------- 基础设施
def log(message: str) -> None:
    try:
        os.makedirs(JOB_DIR, exist_ok=True)
        stamp = time.strftime("%m-%d %H:%M:%S")
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(f"[{stamp}] {message}\n")
    except OSError:
        pass


def read_job() -> dict:
    for _ in range(40):
        if os.path.isfile(JOB_FILE):
            try:
                with open(JOB_FILE, "r", encoding="utf-8") as fh:
                    return json.load(fh)
            except (OSError, ValueError):
                pass
        time.sleep(0.25)
    return {}


def is_win7() -> bool:
    """自动识别系统：Win7/8 要拿带 for_Win7 的那个包。"""
    if not sys.platform.startswith("win"):
        return False
    try:
        return sys.getwindowsversion().major == 6
    except Exception:  # noqa: BLE001
        return False


def system_label() -> str:
    if not sys.platform.startswith("win"):
        return "当前系统"
    try:
        info = sys.getwindowsversion()
        names = {6: "Windows 7 / 8", 10: "Windows 10 / 11"}
        return names.get(info.major, "Windows")
    except Exception:  # noqa: BLE001
        return "Windows"


def pick_asset(assets: list[dict]) -> dict | None:
    """按当前系统挑安装包：Win7 走 for_Win7 那颗，其它走常规包，都取体积最大的 exe。"""
    if not assets:
        return None
    win7 = is_win7()

    def score(asset: dict) -> tuple:
        name = (asset.get("name") or "").lower()
        win7_mark = 0
        if "win7" in name:
            win7_mark = 2 if win7 else -1
        elif win7:
            win7_mark = -2
        installer = 1 if name.endswith((".exe", ".msi")) else 0
        return (installer, win7_mark, int(asset.get("size") or 0))

    return sorted(assets, key=score)[-1]


def candidates_for(url: str, mirrors: list[list[str]]) -> list[tuple[str, str]]:
    out = []
    for pair in mirrors or []:
        try:
            label, prefix = pair[0], pair[1]
        except (IndexError, TypeError):
            continue
        out.append((label, f"{prefix}{url}" if prefix else url))
    # 加速节点优先，直连垫底
    out.sort(key=lambda item: 1 if item[0] == "直连" else 0)
    return out


def human_size(num: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024 or unit == "GB":
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} GB"


def probe_speed(url: str, timeout: float = SPEED_TIMEOUT) -> tuple[float, int]:
    """量一段真实下载速度：返回 (字节/秒, 已取到的字节)。失败返回 (-1, 0)。"""
    request = urllib.request.Request(
        url,
        headers={"Range": f"bytes=0-{SPEED_BYTES - 1}", "User-Agent": "GHAS-Updater"},
    )
    started = time.time()
    got = 0
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            while got < SPEED_BYTES:
                if time.time() - started > timeout:
                    break
                block = resp.read(CHUNK)
                if not block:
                    break
                got += len(block)
    except Exception:  # noqa: BLE001
        return (-1.0, got)
    elapsed = max(0.05, time.time() - started)
    if got == 0:
        return (-1.0, 0)
    return (got / elapsed, got)


# ---------------------------------------------------------------- 界面
def build_ui(job: dict):
    from PySide6.QtCore import QThread, Qt, Signal
    from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
    from PySide6.QtWidgets import (
        QDialog,
        QHBoxLayout,
        QLabel,
        QProgressBar,
        QPushButton,
        QVBoxLayout,
        QWidget,
    )

    install_dir = job.get("install_dir") or os.path.dirname(os.path.abspath(__file__))
    theme_dark = bool(job.get("dark", True))

    def _asset(name: str) -> str:
        for rel in (os.path.join("app", "assets", name), os.path.join("assets", name)):
            path = os.path.join(install_dir, rel)
            if os.path.isfile(path):
                return path
        return ""


    card_bg = "#161B22" if theme_dark else "#FFFFFF"
    text_main = "#E6EDF3" if theme_dark else "#1F2328"
    text_dim = "#8B949E" if theme_dark else "#656D76"
    accent = job.get("accent") or "#2F81F7"
    line = "#30363D" if theme_dark else "#D0D7DE"

    class Logo(QLabel):
        """上方那个方块 LOGO：找不到图就画一个渐变圆角块，别让窗口开天窗。"""

        def __init__(self, path: str, parent=None):
            super().__init__(parent)
            self._pix = QPixmap(path) if path and os.path.isfile(path) else QPixmap()
            self.setFixedSize(64, 64)

        def paintEvent(self, event):  # noqa: N802
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            rect = self.rect()
            if not self._pix.isNull():
                scaled = self._pix.scaled(
                    rect.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                painter.drawPixmap(
                    (rect.width() - scaled.width()) // 2,
                    (rect.height() - scaled.height()) // 2,
                    scaled,
                )
                return
            painter.setBrush(QColor(accent))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(rect, 16, 16)

    class Worker(QThread):
        """测速 → 下载 → 安装，全在后台线程，主界面只收信号。"""

        progress = Signal(int, str, str)   # 百分比、主文案、副文案
        failed = Signal(str)
        finished_ok = Signal(str)          # 传安装包路径

        def __init__(self, job: dict, asset: dict, mirrors: list):
            super().__init__()
            self.job = job
            self.asset = asset
            self.mirrors = mirrors
            self._cancel = threading.Event()

        def cancel(self) -> None:
            self._cancel.set()

        def run(self) -> None:  # noqa: C901
            try:
                self._run()
            except Exception as exc:  # noqa: BLE001
                log(traceback.format_exc())
                self.failed.emit(f"{exc}")

        def _run(self) -> None:
            # 1) 等主程序退干净：它占着 app 目录里的文件，安装会失败
            pid = int(self.job.get("parent_pid") or 0)
            if pid:
                self.progress.emit(2, "正在关闭旧版本…", "")
                deadline = time.time() + 20
                while time.time() < deadline and _pid_alive(pid):
                    if self._cancel.is_set():
                        return
                    time.sleep(0.25)

            # 2) 六条线路并发测速，挑最快的那条
            self.progress.emit(6, "正在挑最快的下载线路…", "gh-proxy / ghfast / moeyy 等 6 条")
            fastest = self._fastest()
            if not fastest:
                self.failed.emit("所有加速线路都连不上，请稍后重试或手动去 GitHub 下载。")
                return
            label, url = fastest
            log(f"选中线路 {label} → {url}")

            # 3) 下载（断点续传，落到临时目录，避免被安装过程删掉）
            target_dir = os.path.join(JOB_DIR, "dl")
            os.makedirs(target_dir, exist_ok=True)
            name = self.asset.get("name") or "GitHubAppStore_Setup.exe"
            part = os.path.join(target_dir, name + ".part")
            final = os.path.join(target_dir, name)
            total = int(self.asset.get("size") or 0)
            got = self._download(url, part, total)
            if got is None:
                return
            if os.path.isfile(final):
                try:
                    os.remove(final)
                except OSError:
                    pass
            os.replace(part, final)
            log(f"下载完成 {final} ({human_size(os.path.getsize(final))})")

            # 4) 大小校验：短包直接判失败，别去执行半截的安装程序
            size = os.path.getsize(final)
            if total and size < total * 0.98:
                self.failed.emit(f"下载不完整（{human_size(size)} / {human_size(total)}），请重试。")
                return

            self.progress.emit(100, "下载完成，正在安装…", "")
            self.finished_ok.emit(final)

        def _fastest(self) -> tuple[str, str] | None:
            url = self.asset.get("url") or ""
            pairs = candidates_for(url, self.mirrors)
            if not pairs:
                return None
            results: list[tuple[float, str, str]] = []
            lock = threading.Lock()

            def probe(label: str, link: str) -> None:
                speed, _got = probe_speed(link)
                with lock:
                    results.append((speed, label, link))
                    done = len(results)
                self.progress.emit(
                    6 + int(8 * done / max(1, len(pairs))),
                    "正在挑最快的下载线路…",
                    f"{label}：{'连不上' if speed < 0 else human_size(speed) + '/s'}",
                )

            threads = [threading.Thread(target=probe, args=(lab, link), daemon=True)
                       for lab, link in pairs]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(SPEED_TIMEOUT + 6)
            # 先把测出速度的挑出来，速度未知（但可能可用）的排后面兜底
            results.sort(key=lambda item: -item[0])
            for speed, label, link in results:
                if speed > 0:
                    return (label, link)
            for _speed, label, link in results:
                return (label, link)
            return None

        def _download(self, url: str, part: str, total: int) -> int | None:
            resume_from = 0
            if os.path.isfile(part):
                resume_from = os.path.getsize(part)
                if total and resume_from >= total:
                    return resume_from
            request = urllib.request.Request(url, headers={"User-Agent": "GHAS-Updater"})
            if resume_from:
                request.add_header("Range", f"bytes={resume_from}-")
            started = time.time()
            got = resume_from
            mode = "ab" if resume_from else "wb"
            try:
                with urllib.request.urlopen(request, timeout=30) as resp:
                    with open(part, mode) as fh:
                        while True:
                            if self._cancel.is_set():
                                log("用户取消了更新")
                                return None
                            block = resp.read(CHUNK)
                            if not block:
                                break
                            fh.write(block)
                            got += len(block)
                            speed = got / max(0.2, time.time() - started)
                            if total:
                                percent = min(99, int(got * 100 / total))
                                sub = f"{human_size(got)} / {human_size(total)} · {human_size(speed)}/s"
                            else:
                                percent = min(99, int(got / (8 * 1024 * 1024)))
                                sub = f"{human_size(got)} · {human_size(speed)}/s"
                            self.progress.emit(percent, f"正在下载 {self.asset.get('name')}", sub)
            except Exception as exc:  # noqa: BLE001
                log(traceback.format_exc())
                self.failed.emit(f"下载失败：{exc}")
                return None
            return got

    def _pid_alive(pid: int) -> bool:
        if pid <= 0:
            return False
        if sys.platform.startswith("win"):
            try:
                import ctypes

                handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
                if not handle:
                    return False
                code = ctypes.c_ulong()
                alive = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code)) and code.value == 259
                ctypes.windll.kernel32.CloseHandle(handle)
                return bool(alive)
            except Exception:  # noqa: BLE001
                return False
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False

    class UpdaterWindow(QDialog):
        def __init__(self):
            super().__init__()
            self.setWindowTitle(f"{APP_NAME} 更新程序")
            self.setFixedSize(560, 330)
            icon_path = _asset("ghas.ico")
            if os.path.isfile(icon_path):
                self.setWindowIcon(QIcon(icon_path))
            self.setStyleSheet(
                f"QDialog{{background:{card_bg};}}"
                f"QLabel{{color:{text_main};}}"
            )

            root = QVBoxLayout(self)
            root.setContentsMargins(28, 24, 28, 22)
            root.setSpacing(12)

            head = QHBoxLayout()
            head.setSpacing(16)
            self.logo = Logo(_asset("app-1024.png"))
            head.addWidget(self.logo, 0, Qt.AlignmentFlag.AlignTop)

            titles = QVBoxLayout()
            titles.setSpacing(2)
            self.title = QLabel("正在更新 GitHub App Store")
            font = QFont(self.title.font())
            font.setPointSize(font.pointSize() + 5)
            font.setBold(True)
            self.title.setFont(font)
            titles.addWidget(self.title)
            old = job.get("from") or ""
            new = job.get("to") or ""
            self.version = QLabel(f"v{old} → v{new} · {system_label()}")
            self.version.setStyleSheet(f"color:{text_dim};")
            titles.addWidget(self.version)
            head.addLayout(titles, 1)
            root.addLayout(head)

            self.status = QLabel("准备开始…")
            self.status.setWordWrap(True)
            root.addWidget(self.status)

            self.bar = QProgressBar()
            self.bar.setRange(0, 100)
            self.bar.setValue(0)
            self.bar.setTextVisible(False)
            self.bar.setFixedHeight(10)
            self.bar.setStyleSheet(
                "QProgressBar{border:none;border-radius:5px;background:%s;}"
                "QProgressBar::chunk{border-radius:5px;background:%s;}" % (line, accent)
            )
            root.addWidget(self.bar)

            self.sub = QLabel("")
            self.sub.setStyleSheet(f"color:{text_dim};")
            root.addWidget(self.sub)

            root.addStretch(1)

            foot = QHBoxLayout()
            foot.addStretch(1)
            self.close_btn = QPushButton("取消")
            self.close_btn.setFixedHeight(32)
            self.close_btn.setStyleSheet(
                "QPushButton{border:1px solid %s;border-radius:8px;padding:0 16px;"
                "background:transparent;color:%s;}"
                "QPushButton:hover{background:%s;}" % (line, text_main, line)
            )
            self.close_btn.clicked.connect(self._on_cancel)
            foot.addWidget(self.close_btn)
            root.addLayout(foot)

            self._asset = pick_asset(job.get("assets") or [])
            self._worker = None
            self._installing = False

        # ---------------------------------------------------------------- 流程
        def start(self) -> None:
            if not self._asset:
                self.status.setText("没找到适配当前系统的安装包。")
                self.close_btn.setText("关闭")
                return
            self._worker = Worker(job, self._asset, job.get("mirrors") or [])
            self._worker.progress.connect(self._on_progress)
            self._worker.failed.connect(self._on_failed)
            self._worker.finished_ok.connect(self._on_downloaded)
            self._worker.start()

        def _on_progress(self, percent: int, text: str, sub: str) -> None:
            self.bar.setValue(max(0, min(100, percent)))
            self.status.setText(text)
            self.sub.setText(sub)

        def _on_failed(self, message: str) -> None:
            self.bar.setStyleSheet(
                "QProgressBar{border:none;border-radius:5px;background:%s;}"
                "QProgressBar::chunk{border-radius:5px;background:#F85149;}" % line
            )
            self.status.setText(f"更新失败：{message}")
            self.close_btn.setText("关闭")
            log(f"失败：{message}")

        def _on_downloaded(self, setup_path: str) -> None:
            self._installing = True
            self.close_btn.setEnabled(False)
            self.status.setText("正在安装新版本，请稍候…")
            self.sub.setText("安装期间窗口会自动关闭，装好后程序会自己回来。")
            self.bar.setRange(0, 0)  # 安装阶段没有精确进度，走滚动条

            def install() -> None:
                try:
                    if job.get("dry_run"):
                        # 自测用：只走完下载链路，不真的跑安装程序
                        log("dry_run：跳过安装步骤")
                        self._relaunch()
                        return
                    log(f"执行安装 {setup_path}")
                    args = [setup_path, "/S"]
                    code = subprocess.call(args, close_fds=True)
                    log(f"安装退出码 {code}")
                    self._relaunch()
                except Exception as exc:  # noqa: BLE001
                    log(traceback.format_exc())
                    self.failed_prompt(str(exc))

            threading.Thread(target=install, daemon=True).start()

        def failed_prompt(self, message: str) -> None:
            from PySide6.QtCore import QMetaObject

            QMetaObject.invokeMethod(self, "_show_install_error", Qt.ConnectionType.QueuedConnection)

        def _show_install_error(self) -> None:
            self.bar.setRange(0, 100)
            self._on_failed("安装没有完成，请手动运行下载到的安装包。")

        def _relaunch(self) -> None:
            exe = job.get("pythonw") or os.path.join(install_dir, "runtime", "pythonw.exe")
            script = job.get("entry") or os.path.join(install_dir, "app", "run.py")
            try:
                if sys.platform.startswith("win"):
                    subprocess.Popen([exe, script], cwd=install_dir, close_fds=True)
                else:
                    subprocess.Popen([sys.executable, script], cwd=install_dir, close_fds=True)
                log("已启动新版本")
            except Exception:  # noqa: BLE001
                log(traceback.format_exc())
            self._cleanup()

        def _cleanup(self) -> None:
            try:
                if os.path.isfile(JOB_FILE):
                    os.remove(JOB_FILE)
                shutil.rmtree(os.path.join(JOB_DIR, "dl"), ignore_errors=True)
            except OSError:
                pass
            self.close()

        def _on_cancel(self) -> None:
            if self._worker is not None and self._worker.isRunning():
                self._worker.cancel()
            self._cleanup()

        def closeEvent(self, event):  # noqa: N802
            if self._installing:
                event.ignore()
                return
            if self._worker is not None and self._worker.isRunning():
                self._worker.cancel()
            event.accept()

    return UpdaterWindow


def main() -> int:
    job = read_job()
    log(f"更新器启动 job={job.get('from')} → {job.get('to')} install_dir={job.get('install_dir')}")
    if not job:
        log("没读到 job 文件，退出")
        return 2

    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    window = build_ui(job)()
    window.show()
    window.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
