"""GitHub App Store 启动入口。

    python run.py                    正常启动
    python run.py --download-model    只下载内置翻译模型（带进度窗口，装完可用）
    python run.py --model-status      打印模型状态（无界面）

打包成 exe 后同样可用，安装器最后一步就是调 `GitHubAppStore.exe --download-model`。
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path


# ---------------------------------------------------------------- 崩溃可见化
# pythonw.exe 下 sys.stdout / sys.stderr 都是 None：任何 print 或者未捕获异常都会
# 直接消失，用户看到的就是「双击没反应」。所以第一件事是把这两个口接到日志文件，
# 并把未捕获异常写盘 + 弹窗（Windows 上），下次报「打不开」就能直接看出原因。
def _crash_log_path() -> Path:
    base = os.environ.get("GHAS_HOME")
    root = Path(base) if base else Path.home() / ".github-appstore"
    return root / "startup.log"


def _install_crash_reporting() -> None:
    try:
        log = _crash_log_path()
        log.parent.mkdir(parents=True, exist_ok=True)
    except Exception:  # noqa: BLE001 - 目录建不出来也不能挡启动
        return

    if sys.stdout is None or sys.stderr is None:
        try:
            handle = open(log, "a", encoding="utf-8", buffering=1)  # noqa: SIM115
            if sys.stdout is None:
                sys.stdout = handle
            if sys.stderr is None:
                sys.stderr = handle
        except Exception:  # noqa: BLE001
            pass

    def hook(exc_type, exc, tb) -> None:
        import datetime
        import traceback

        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            with open(log, "a", encoding="utf-8") as handle:
                handle.write(f"\n[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] 启动失败\n{text}\n")
        except Exception:  # noqa: BLE001
            pass
        if sys.platform.startswith("win"):
            try:
                import ctypes

                ctypes.windll.user32.MessageBoxW(
                    None,
                    f"GitHub App Store 起不来：\n\n{exc_type.__name__}: {exc}\n\n"
                    f"详细信息已写入：\n{log}",
                    "GitHub App Store",
                    0x10,
                )
            except Exception:  # noqa: BLE001
                pass

    sys.excepthook = hook


_install_crash_reporting()

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import QApplication

from ghas import icons
from ghas.constants import APP_NAME, APP_VERSION
from ghas.ui.main_window import MainWindow


def _make_app(argv: list[str]) -> QApplication:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName("GHAS")
    app.setWindowIcon(QIcon(icons.pixmap("package", "#2EA043", 96)))
    return app


def _model_cli(args: list[str]) -> int:
    """--download-model / --model-status：不需要主界面。"""
    from ghas import nmt

    if "--model-status" in args:
        return nmt._cli(["--status"])
    if nmt.status()["ready"]:
        return 0  # 已经下过了，直接退出（安装器重复调用也安全）

    from PySide6.QtWidgets import QProgressDialog

    app = _make_app(sys.argv[:1])  # noqa: F841 - 进度窗口需要 QApplication
    dialog = QProgressDialog(f"正在下载内置翻译模型（约 {nmt.MODEL_MB:.0f} MB，支持断点续传）…", "取消", 0, 1000)
    dialog.setWindowTitle(f"{APP_NAME} · 翻译模型")
    dialog.setWindowIcon(QIcon(icons.pixmap("package", "#2EA043", 96)))
    dialog.setMinimumDuration(0)
    dialog.setAutoClose(False)
    dialog.setAutoReset(False)
    dialog.resize(460, dialog.sizeHint().height())

    def on_progress(done: int, total: int, label: str) -> None:
        # 第三个参数是「当前文件名」，不是速度
        percent = int(done * 1000 / total) if total else 0
        dialog.setValue(min(999, percent))
        speed = ""
        now = time.time()
        if last[0] and now - last[0] > 0.6:
            rate = (done - last[1]) / (now - last[0])
            if rate > 0:
                speed = f" · {rate / 1024 / 1024:.1f} MB/s"
            last[0], last[1] = now, done
        elif not last[0]:
            last[0], last[1] = now, done
        dialog.setLabelText(
            f"正在下载内置翻译模型 {done / 1024 / 1024:.0f} / {total / 1024 / 1024:.0f} MB{speed}\n"
            f"当前文件：{label}\n下载完就永久离线，不联网、不要 Key。"
        )
        QApplication.processEvents()

    result: dict[str, object] = {}
    last: list[float] = [0.0, 0]

    def worker() -> None:
        try:
            result["ok"] = nmt.download(
                progress=on_progress,
                cancelled=lambda: dialog.wasCanceled(),
            )
        except Exception as exc:  # noqa: BLE001 - 失败也要把窗口收掉
            result["err"] = exc
        finally:
            dialog.setValue(1000 if result.get("ok") else dialog.value())
            QApplication.quit()

    from PySide6.QtCore import QTimer

    dialog.canceled.connect(app.quit)
    QTimer.singleShot(0, worker)
    dialog.show()
    app.exec()

    quiet = bool(os.environ.get("GHAS_NO_PROMPT")) or QGuiApplication.platformName() == "offscreen"
    if "err" in result:
        print(f"下载失败：{result['err']}", file=sys.stderr)
        if not quiet:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.warning(None, "下载失败", f"{result['err']}\n\n可以稍后在「设置 → 翻译」里重试。")
        return 1
    if not result.get("ok"):
        return 2
    dialog.setValue(1000)
    print(f"模型已就绪：{nmt.model_dir()}", file=sys.stderr)
    if not quiet:
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.information(None, "模型已就绪", "内置翻译模型下载完成，现在可以离线把 README 译成中文了。")
    return 0


def main() -> int:
    args = sys.argv[1:]
    if "--download-model" in args or "--model-status" in args:
        return _model_cli(args)

    app = _make_app(sys.argv)
    window = MainWindow()
    window.show()
    window.raise_()
    window.activateWindow()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
