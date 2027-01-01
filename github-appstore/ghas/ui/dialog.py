"""轻量确认对话框（跟随主题）。

为什么不再用「无边框 + 透明底」：
    v1.2.2 之前这几个对话框是 FramelessWindowHint + WA_TranslucentBackground，
    卡片背景完全依赖全局 QSS 的 `QFrame#dialogCard`。一旦首帧绘制/换肤时序没赶上，
    Windows 上就露出一张**带标题栏、正文全空**的窗（用户反馈「为什么总是出现这个」），
    看起来像程序卡死。

现在的规矩：
    1. 用系统原生标题栏（能拖、能关、Esc 有反应），不再跟 DWM 较劲；
    2. 卡片背景 / 文字颜色就地写死一份，不再指望全局 QSS 一定覆盖到；
    3. 能不弹就不弹 —— 见 main_window 里被去掉的「启动弹模型下载」。
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFrame, QPushButton, QVBoxLayout, QWidget

from ..context import ctx
from ..theme import make_palette
from .base import hbox, label, vbox


def dialog_palette() -> dict:
    """当前主题的调色板；拿不到就退化成浅色默认值。"""
    try:
        window = ctx().window
        tokens = getattr(window, "palette_tokens", None)
        if tokens:
            return tokens
        return make_palette(ctx().settings.theme)
    except Exception:  # noqa: BLE001 - 主题拿不到也必须能弹出来
        return make_palette("light")


def style_card(card: QFrame, palette: dict) -> None:
    """给对话框卡片铺一层「不依赖全局 QSS」的底色与边框。"""
    card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    card.setStyleSheet(
        f"QFrame#dialogCard {{ background: {palette['surface']};"
        f" border: 1px solid {palette['border']}; border-radius: 14px; }}"
        "QFrame#dialogCard QLabel { background: transparent; }"
    )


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
        palette = dialog_palette()
        # 原生标题栏 + 关闭按钮：不再透明、不再无边框
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowCloseButtonHint)
        self.setModal(True)
        self.setMinimumWidth(470)
        self.setStyleSheet(f"QDialog {{ background: {palette['bg']}; }}")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        card = QFrame()
        card.setObjectName("dialogCard")
        style_card(card, palette)
        outer.addWidget(card)

        body = vbox(card, (24, 22, 24, 18), 0)
        title_label = label(title, "dialogTitle")
        title_label.setWordWrap(True)
        title_label.setStyleSheet(f"color: {palette['text']}; font-weight: 600; font-size: 15px;")
        body.addWidget(title_label)
        body.addSpacing(10)

        text = label(message, "dialogText")
        text.setWordWrap(True)
        text.setStyleSheet(f"color: {palette['dim']}; font-size: 13px;")
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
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
        confirm.setDefault(True)
        confirm.clicked.connect(self.accept)
        buttons.addWidget(confirm)
        body.addLayout(buttons)

        self.adjustSize()

    def center_on(self, widget: QWidget) -> None:
        self.adjustSize()
        target = widget.window() if widget is not None else None
        if target is None:
            return
        geo = target.geometry()
        self.move(geo.center().x() - self.width() // 2, geo.center().y() - self.height() // 2)


__all__ = ["ConfirmDialog", "dialog_palette", "style_card"]
