"""发布说明（更新日志）完整查看窗。

详情页的版本卡只放 180 字摘要，完整 body 点「完整更新说明」在这里读——
Markdown 照常渲染，标题、列表、代码块、链接链接都在，长的可以滚。
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import api as api_mod
from ..context import ctx
from ..theme import make_palette
from .base import hbox, label, vbox
from .dialog import style_card


class NotesDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        body: str,
        full_name: str,
        branch: str = "main",
        published: str = "",
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        # 原生标题栏即可：无边框 + 透明底在某些 Windows 上会露出一张空窗
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowCloseButtonHint)
        self.setModal(True)
        self.resize(760, 620)

        palette = make_palette(ctx().settings.theme)
        self.setStyleSheet(f"QDialog {{ background: {palette['bg']}; }}")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("dialogCard")
        style_card(card, palette)
        outer.addWidget(card)

        root = vbox(card, (22, 18, 22, 16), 0)
        head = hbox(spacing=10)
        head.addWidget(label(title or "更新说明", "dialogTitle"), 1)
        if published:
            head.addWidget(label(published, "cardMeta"))
        close = QPushButton("关闭")
        close.setObjectName("ghostBtn")
        close.setFixedSize(64, 30)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.accept)
        head.addWidget(close)
        root.addLayout(head)
        root.addSpacing(8)

        self.view = QTextBrowser(card)
        self.view.setObjectName("notesView")
        self.view.setOpenExternalLinks(True)
        self.view.setFrameShape(QFrame.Shape.NoFrame)
        html = api_mod.markdown_to_html(body or "*这个版本没有提供更新说明。*", full_name, branch, palette, allow_images=False)
        self.view.setHtml(html)
        self.view.setStyleSheet(
            f"""
            QTextBrowser#notesView {{
                background-color: {palette.get('surface_soft', '#11161D')};
                border: 1px solid {palette.get('border', '#30363D')};
                border-radius: 10px;
                color: {palette.get('text', '#E6EDF3')};
                padding: 14px 16px;
            }}
            """
        )
        root.addWidget(self.view, 1)

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key_Escape:
            self.accept()
            return
        super().keyPressEvent(event)


def show_notes(parent, release, full_name: str, branch: str = "main") -> None:
    """便捷入口：从 ReleaseCard 里一行调起。"""
    from .page_detail import _date  # 复用日期格式

    dialog = NotesDialog(
        parent,
        title=release.name or release.tag,
        body=release.body,
        full_name=full_name,
        branch=branch,
        published=_date(release.published_at),
    )
    dialog.exec()
