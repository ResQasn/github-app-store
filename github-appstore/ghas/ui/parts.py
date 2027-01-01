"""页面骨架与共用片段：滚动容器、空状态、分区标题、下拉按钮、统计块。"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import icons
from .base import hbox, label, vbox


class ScrollPage(QWidget):
    """带竖向滚动的页面容器，内容放在 self.content 里。"""

    def __init__(self, margins=(28, 18, 24, 30), spacing: int = 0, parent=None):
        super().__init__(parent)
        outer = vbox(self, (0, 0, 0, 0), 0)
        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.verticalScrollBar().setSingleStep(34)
        self.body = QWidget()
        self.content = QVBoxLayout(self.body)
        self.content.setContentsMargins(*margins)
        self.content.setSpacing(spacing)
        self.scroll.setWidget(self.body)
        outer.addWidget(self.scroll)

    def scroll_to_top(self) -> None:
        self.scroll.verticalScrollBar().setValue(0)


class EmptyState(QWidget):
    """空 / 错误状态。"""

    action_clicked = Signal()

    def __init__(
        self,
        icon_name: str = "info",
        title: str = "这里空空如也",
        desc: str = "",
        action_text: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self._icon_name = icon_name
        self._icon_color = "#8B949E"
        root = vbox(self, (20, 46, 20, 46), 0)
        root.addStretch(1)

        self.badge = QLabel()
        self.badge.setFixedSize(64, 64)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge.setStyleSheet("background-color: rgba(139, 148, 158, 0.12); border-radius: 32px;")
        self.badge.setPixmap(icons.pixmap(icon_name, self._icon_color, 28))
        holder = hbox()
        holder.addStretch(1)
        holder.addWidget(self.badge)
        holder.addStretch(1)
        root.addLayout(holder)
        root.addSpacing(16)

        self.title = label(title, "emptyTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setWordWrap(True)
        root.addWidget(self.title)

        self.desc = label(desc, "hint")
        self.desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.desc.setWordWrap(True)
        self.desc.setMinimumWidth(380)
        self.desc.setMaximumWidth(520)
        root.addSpacing(8)
        holder2 = hbox(spacing=0)
        holder2.addStretch(1)
        holder2.addWidget(self.desc, 0, Qt.AlignmentFlag.AlignHCenter)
        holder2.addStretch(1)
        root.addLayout(holder2)

        self.action: QPushButton | None = None
        if action_text:
            self.action = QPushButton(action_text)
            self.action.setObjectName("ghostBtn")
            self.action.setCursor(Qt.CursorShape.PointingHandCursor)
            self.action.clicked.connect(self.action_clicked.emit)
            row = hbox()
            row.addStretch(1)
            row.addWidget(self.action)
            row.addStretch(1)
            root.addSpacing(18)
            root.addLayout(row)
        root.addStretch(1)

    def set_text(self, title: str, desc: str = "") -> None:
        self.title.setText(title)
        self.desc.setText(desc)
        self.desc.setVisible(bool(desc))

    def set_icon(self, name: str, color: str = "#8B949E") -> None:
        self._icon_name = name
        self._icon_color = color
        self.badge.setPixmap(icons.pixmap(name, color, 28))

    def apply_theme(self, palette: dict) -> None:
        self.set_icon(self._icon_name, palette.get("muted", "#8B949E"))


class SectionHeader(QWidget):
    """区块标题：左标题 + 右操作区。"""

    def __init__(self, title: str, sub: str = "", parent=None):
        super().__init__(parent)
        row = hbox(self, (0, 0, 0, 0), 12)
        left = vbox(spacing=2)
        self.title = label(title, "sectionTitle")
        left.addWidget(self.title)
        self.sub = label(sub, "sectionSub")
        self.sub.setVisible(bool(sub))
        left.addWidget(self.sub)
        row.addLayout(left)
        row.addStretch(1)
        self.right = hbox(spacing=8)
        row.addLayout(self.right)

    def add_right(self, widget: QWidget) -> None:
        self.right.addWidget(widget)

    def set_title(self, text: str) -> None:
        self.title.setText(text)

    def set_sub(self, text: str) -> None:
        self.sub.setText(text)
        self.sub.setVisible(bool(text))


class DropdownButton(QPushButton):
    """下拉选择（替代 QComboBox，样式更统一）。"""

    changed = Signal(str)

    def __init__(self, items: list[tuple[str, str]], current: str | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("dropdownBtn")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(32)
        self._items = items
        self._current = current or (items[0][0] if items else "")
        self._menu = QMenu(self)
        self._menu.setObjectName("dropdownMenu")
        for key, text in items:
            action = self._menu.addAction(text)
            action.setData(key)
            action.triggered.connect(lambda _checked=False, k=key: self.set_current(k, notify=True))
        self.setText(self._label_for(self._current))
        self.clicked.connect(self._popup)

    def _label_for(self, key: str) -> str:
        for item_key, text in self._items:
            if item_key == key:
                return text
        return key

    def _popup(self) -> None:
        self._menu.setMinimumWidth(self.width())
        self._menu.exec(self.mapToGlobal(QPoint(0, self.height() + 6)))

    def current(self) -> str:
        return self._current

    def set_current(self, key: str, notify: bool = False) -> None:
        self._current = key
        self.setText(self._label_for(key))
        if notify:
            self.changed.emit(key)


class StatBlock(QWidget):
    """详情页的一个统计项。"""

    def __init__(self, value: str, caption: str, parent=None):
        super().__init__(parent)
        root = vbox(self, spacing=1)
        self.value = label(value, "statValue")
        self.caption = label(caption, "statLabel")
        root.addWidget(self.value)
        root.addWidget(self.caption)

    def set_value(self, value: str) -> None:
        self.value.setText(value)


class LoadingHint(QWidget):
    """一行「正在加载」提示。"""

    def __init__(self, text: str = "正在从 GitHub 拉取…", parent=None):
        super().__init__(parent)
        row = hbox(self, (0, 22, 0, 22), 8)
        row.addStretch(1)
        self.label = label(text, "hint")
        row.addWidget(self.label)
        row.addStretch(1)

    def set_text(self, text: str) -> None:
        self.label.setText(text)
