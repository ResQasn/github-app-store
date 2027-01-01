"""轻量确认对话框（无边框圆角，跟随主题）。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFrame, QPushButton, QVBoxLayout, QWidget

from .base import hbox, label, vbox


class ConfirmDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        message: str,
        ok_text: str = "确定",
        cancel_text: str = "取消",
        danger: bool = False,
        show_cancel: bool = True,
    ):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setMinimumWidth(460)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("dialogCard")
        # 透明窗口里靠 QSS 画卡片底：必须显式打开 styled background，否则整窗透明
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer.addWidget(card)

        body = vbox(card, (24, 22, 24, 18), 0)
        title_label = label(title, "dialogTitle")
        title_label.setWordWrap(True)
        body.addWidget(title_label)
        body.addSpacing(10)

        text = label(message, "dialogText")
        text.setWordWrap(True)
        body.addWidget(text)
        body.addSpacing(22)

        buttons = hbox(spacing=10)
        buttons.addStretch(1)
        if show_cancel:
            cancel = QPushButton(cancel_text)
            cancel.setObjectName("ghostBtn")
            cancel.setCursor(Qt.CursorShape.PointingHandCursor)
            cancel.clicked.connect(self.reject)
            buttons.addWidget(cancel)
        confirm = QPushButton(ok_text)
        confirm.setObjectName("primaryBtn")
        if danger:
            confirm.setStyleSheet("background-color: #DA3633; color: #FFFFFF;")
        confirm.setCursor(Qt.CursorShape.PointingHandCursor)
        confirm.clicked.connect(self.accept)
        buttons.addWidget(confirm)
        body.addLayout(buttons)

    def center_on(self, widget: QWidget) -> None:
        self.adjustSize()
        geo = widget.window().geometry()
        self.move(geo.center().x() - self.width() // 2, geo.center().y() - self.height() // 2)
