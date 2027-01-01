"""检查更新对话框：显示新版本、更新了什么，并一键用加速链接下载安装包。"""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QFrame, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from ..api import markdown_to_html
from ..constants import fmt_size
from ..theme import make_palette
from ..context import ctx
from .base import hbox, label, vbox  # noqa: F401
from .dialog import style_card


class UpdateDialog(QDialog):
    """有新版本时弹出来：看更新内容 → 加速下载。"""

    def __init__(self, info, parent: QWidget | None = None):
        super().__init__(parent)
        self.info = info
        self.download_requested = False

        palette = make_palette(ctx().settings.theme, ctx().settings.accent)
        self.setWindowTitle("检查更新")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowCloseButtonHint)
        self.setModal(True)
        self.setMinimumWidth(620)
        self.setStyleSheet(f"QDialog {{ background: {palette['bg']}; }}")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("dialogCard")
        style_card(card, palette)
        outer.addWidget(card)

        body = vbox(card, (24, 22, 24, 18), 0)
        body.addWidget(label("有新版本", "updateTag"))
        body.addSpacing(6)
        title = label(f"GitHub App Store {info.latest}", "dialogTitle")
        title.setWordWrap(True)
        body.addWidget(title)
        body.addSpacing(8)

        size = f" · 安装包 {fmt_size(info.asset_size)}" if info.asset_size else ""
        body.addWidget(label(f"当前版本 {info.current} → 最新 {info.latest}{size}", "dialogText"))
        body.addSpacing(14)

        notes = QTextBrowser()
        notes.setObjectName("notesView")
        notes.setOpenExternalLinks(True)
        notes.setMinimumHeight(190)
        notes.setMaximumHeight(240)
        notes.setStyleSheet(
            f"QTextBrowser {{ background: {palette['surface_soft']}; color: {palette['dim']};"
            f" border: 1px solid {palette['border']}; border-radius: 10px; padding: 10px; }}"
        )
        notes.document().setDefaultStyleSheet(self._notes_css(palette))
        notes.setHtml(markdown_to_html(info.notes or "*这一版没有写更新说明。*",
                                      "ResQasn/github-app-store", "main", palette, allow_images=False))
        body.addWidget(notes)
        body.addSpacing(16)

        buttons = hbox(spacing=10)
        buttons.addStretch(1)
        later = QPushButton("稍后")
        later.setObjectName("ghostBtn")
        later.setCursor(Qt.CursorShape.PointingHandCursor)
        later.clicked.connect(self.reject)
        buttons.addWidget(later)

        page = QPushButton("去 GitHub 看")
        page.setObjectName("ghostBtn")
        page.setCursor(Qt.CursorShape.PointingHandCursor)
        page.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(info.page)))
        buttons.addWidget(page)

        go = QPushButton("用加速链接下载")
        go.setObjectName("primaryBtn")
        go.setCursor(Qt.CursorShape.PointingHandCursor)
        go.setEnabled(bool(info.url))
        go.clicked.connect(self._accept_download)
        buttons.addWidget(go)
        body.addLayout(buttons)

    def _notes_css(self, palette: dict) -> str:
        return (
            f"body {{ color: {palette['dim']}; font-size: 13px; }}"
            f"h1, h2, h3, h4 {{ color: {palette['text']}; }}"
            f"a {{ color: {palette['blue']}; }}"
            f"code {{ color: {palette['text']}; }}"
        )

    def _accept_download(self) -> None:
        self.download_requested = True
        self.accept()

    def center_on(self, widget: QWidget) -> None:
        self.adjustSize()
        geo = widget.window().geometry()
        self.move(geo.center().x() - self.width() // 2, max(0, geo.center().y() - self.height() // 2))


def _toast(text: str, kind: str = "info", timeout: int = 3000) -> None:
    from ..context import ctx

    window = ctx().window
    if window is not None and hasattr(window, "toast"):
        window.toast.show_message(text, kind, timeout)


def check_and_ask(parent: QWidget | None, api, silent: bool = False) -> None:
    """检查更新并按需弹窗（网络请求放后台，绝不在 UI 线程上等）。

    silent=True 用于启动后的静默检查：没更新就不打扰，出错也不提示。
    """
    from .. import update as update_mod
    from ..context import ctx

    def work():
        return update_mod.check(api)

    def ok(info) -> None:
        if info is None:
            if not silent:
                _toast("已经是最新版本了", "ok", 2400)
            return
        dialog = UpdateDialog(info, parent or ctx().window)
        dialog.center_on(parent or ctx().window)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        if not (accepted and dialog.download_requested):
            return

        # 主路径：交给独立更新器（update.exe）—— 它会结束主程序、弹自己的进度窗、
        # 六条线路并发测速、静默安装，装完再把程序拉回来。
        from .. import updater_launch

        if updater_launch.available():
            settings = ctx().settings
            try:
                from ..theme import make_palette

                accent = make_palette(settings.theme, settings.accent).get("blue", "#2F81F7")
            except Exception:  # noqa: BLE001
                accent = "#2F81F7"
            started, detail = updater_launch.launch(
                info, dark=(settings.theme == "dark"), accent=accent
            )
            if started:
                _toast("正在重启到更新窗口…", "info", 1500)
                from PySide6.QtCore import QTimer
                from PySide6.QtWidgets import QApplication

                app = QApplication.instance()
                if app is not None:
                    QTimer.singleShot(600, app.quit)
                return
            _toast(f"更新器没起来（{detail}），改用普通下载", "warn", 3600)

        if not info.url:
            return
        ctx().downloads.enqueue_update(info)
        sources = info.source_list()
        first = sources[0][0] if sources else "直连"
        _toast(f"开始下载 {info.latest}（走 {first}，失败自动换线路）", "ok", 3400)

    def fail(exc) -> None:
        if not silent:
            _toast(f"检查更新失败：{exc}", "warn", 3800)

    ctx().bg.submit(work, ok, fail)
