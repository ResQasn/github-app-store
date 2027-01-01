"""Ctrl+K 快速搜索面板。

对标 Jithub 的命令面板：一个浮层，敲几个字就能在 1007 个应用里跳转；
输入 `owner/repo` 或整条 GitHub 链接，回车直接打开那个仓库的详情页。

设计：
- 本地目录即时匹配（不花 API 额度），按相关度排序，最多 9 条；
- 支持中英文：敲「播放器」也能命中，分类名参与匹配；
- ↑↓ 选择、Enter 打开、Esc 关闭，鼠标点也行；
- 面板跟随主题，主窗切深浅色后下次唤起即为新配色。
"""

from __future__ import annotations

import re

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import icons
from ..constants import CATEGORY_MAP
from ..context import ctx
from ..theme import make_palette
from .base import hbox, label, vbox

_LINK_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?github\.com/([\w.\-]+/[\w.\-]+?)(?:\.git)?/?(?:[/?#].*)?$",
    re.I,
)
_BARE_RE = re.compile(r"^([\w.\-]+)/([\w.\-]+)$")
_ROW_H = 54
_MAX_ROWS = 9


def parse_repo_ref(text: str) -> str:
    """把「owner/repo」「github.com/owner/repo」「https://github.com/o/r/issues」归一成 owner/repo。"""
    raw = (text or "").strip()
    if not raw:
        return ""
    hit = _LINK_RE.match(raw)
    if hit:
        return hit.group(1)
    hit = _BARE_RE.match(raw)
    if hit:
        return f"{hit.group(1)}/{hit.group(2)}"
    return ""


class _HitRow(QWidget):
    """结果行：图标 + 名称/说明 + 右侧分类。"""

    def __init__(self, repo, category_text: str, palette: dict, parent=None):
        super().__init__(parent)
        self.setFixedHeight(_ROW_H)
        row = hbox(self, (10, 6, 12, 6), 10)
        icon = QLabel()
        icon.setFixedSize(28, 28)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setPixmap(icons.pixmap("package", palette.get("text", "#E6EDF3"), 18))
        icon.setStyleSheet(f"background-color: {palette.get('surface_soft', '#161B22')}; border-radius: 7px;")
        row.addWidget(icon)

        col = vbox(spacing=1)
        title = label(repo.full_name, "rowTitle")
        title.setTextInteractionFlags(Qt.NoTextInteraction)
        col.addWidget(title)
        desc = (repo.description or "").strip()
        if len(desc) > 78:
            desc = desc[:76] + "…"
        meta = label(desc or "（没有简介）", "rowSub")
        col.addWidget(meta)
        row.addLayout(col, 1)

        if category_text:
            chip = label(category_text, "pill")
            row.addWidget(chip)

        stars = label(f"{repo.stars / 1000:.1f}k ★" if repo.stars >= 1000 else f"{repo.stars} ★", "cardMeta")
        row.addWidget(stars)


class CommandPalette(QDialog):
    """浮层搜索。chosen_repo 打开本地条目，chosen_ref 打开任意 GitHub 仓库。"""

    chosen_repo = Signal(object)
    chosen_ref = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumWidth(640)
        self._palette: dict = make_palette(ctx().settings.theme)
        self._rows: list[tuple[str, object]] = []

        shell = vbox(self, (0, 0, 0, 0), 0)
        self.card = QFrame(self)
        self.card.setObjectName("paletteCard")
        shell.addWidget(self.card)

        root = vbox(self.card, (0, 0, 0, 8), 0)

        top = hbox(spacing=8)
        top.setContentsMargins(14, 12, 14, 10)
        self.glass = QLabel()
        self.glass.setFixedSize(18, 18)
        top.addWidget(self.glass)
        self.input = QLineEdit(self.card)
        self.input.setObjectName("paletteInput")
        self.input.setPlaceholderText("搜索 1007 个应用，或输入 owner/repo 直达…")
        self.input.setFrame(False)
        self.input.textChanged.connect(self._refresh)
        self.input.installEventFilter(self)
        top.addWidget(self.input, 1)
        self.esc_hint = label("Esc", "kbd")
        top.addWidget(self.esc_hint)
        root.addLayout(top)

        self.divider = QFrame(self.card)
        self.divider.setObjectName("rowDivider")
        self.divider.setFixedHeight(1)
        root.addWidget(self.divider)

        self.list = QListWidget(self.card)
        self.list.setObjectName("paletteList")
        self.list.setFrameShape(QFrame.Shape.NoFrame)
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setUniformItemSizes(True)
        self.list.itemActivated.connect(self._activate_item)
        self.list.itemClicked.connect(self._activate_item)
        root.addWidget(self.list)

        self.foot = label("↑↓ 选择　Enter 打开　本地目录不消耗接口额度", "hint")
        self.foot.setContentsMargins(16, 2, 16, 4)
        root.addWidget(self.foot)

        self._apply_style()

    # ------------------------------------------------------------------ 样式
    def _apply_style(self) -> None:
        p = make_palette(ctx().settings.theme)
        self._palette = p
        self.glass.setPixmap(icons.pixmap("search", p.get("muted", "#8B949E"), 17))
        self.card.setStyleSheet(
            f"""
            QFrame#paletteCard {{
                background-color: {p.get('surface', '#0D1117')};
                border: 1px solid {p.get('border_strong', '#30363D')};
                border-radius: 14px;
            }}
            QLineEdit#paletteInput {{
                background: transparent;
                border: none;
                color: {p.get('text', '#E6EDF3')};
                font-size: 15px;
                padding: 2px 0;
            }}
            QListWidget#paletteList {{
                background: transparent;
                border: none;
                outline: none;
                padding: 4px 6px;
            }}
            QListWidget#paletteList::item {{
                border-radius: 9px;
                margin: 1px 0;
            }}
            QListWidget#paletteList::item:selected {{
                background-color: {p.get('blue_soft', 'rgba(31,111,235,0.14)')};
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 8px;
                margin: 4px 2px;
            }}
            QLabel#rowTitle {{ color: {p.get('text', '#E6EDF3')}; font-size: 13px; font-weight: 600; }}
            QLabel#rowSub {{ color: {p.get('muted', '#8B949E')}; font-size: 12px; }}
            QLabel#kbd {{
                color: {p.get('muted', '#8B949E')};
                font-size: 11px;
                border: 1px solid {p.get('border', '#30363D')};
                border-radius: 5px;
                padding: 1px 6px;
            }}
            QScrollBar:vertical {{
                background: {p.get('scroll', '#3D444D')};
                border-radius: 4px;
                min-height: 24px;
            }}
            """
        )

    # ------------------------------------------------------------------ 弹出
    def popup_centered(self) -> None:
        self._apply_style()
        self.input.clear()
        self._refresh("")
        parent = self.parentWidget()
        if parent is not None:
            geo = parent.geometry()
            width = min(680, max(560, geo.width() - 160))
            self.setFixedWidth(width)
            origin = parent.mapToGlobal(QPoint(0, 0))
            x = origin.x() + (geo.width() - width) // 2
            y = origin.y() + 96
            self.move(x, y)
        self.show()
        self.input.setFocus()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(event)

    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self.input and event.type() == QEvent.KeyPress:
            key = event.key()
            if key in (Qt.Key_Down, Qt.Key_Up):
                self._move(1 if key == Qt.Key_Down else -1)
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter):
                self._accept_current()
                return True
            if key == Qt.Key_Escape:
                self.hide()
                return True
        return super().eventFilter(obj, event)

    # ------------------------------------------------------------------ 数据
    def _catalog(self):
        return ctx().catalog

    def _category_label(self, repo) -> str:
        try:
            cats = self._catalog().categories_of(repo)
        except Exception:  # noqa: BLE001
            return ""
        if not cats:
            return ""
        return CATEGORY_MAP.get(cats[0], ("",))[0]

    def _refresh(self, text: str) -> None:
        catalog = self._catalog()
        needle = (text or "").strip()
        lower = needle.lower()
        scored: list[tuple[int, object]] = []

        if needle:
            ref = parse_repo_ref(needle)
            if ref:
                scored.append((10_000, ref))

        if lower:
            for repo in catalog.entries:
                name = repo.name.lower()
                full = repo.full_name.lower()
                desc = (repo.description or "").lower()
                score = 0
                if full == lower or name == lower:
                    score = 900
                elif name.startswith(lower):
                    score = 700
                elif full.startswith(lower):
                    score = 600
                elif lower in name:
                    score = 450
                elif lower in full:
                    score = 380
                elif lower in desc:
                    score = 220
                else:
                    cats = self._category_label(repo)
                    if cats and lower in cats.lower():
                        score = 120
                if score:
                    scored.append((score + min(repo.stars // 4000, 60), repo))
            scored.sort(key=lambda pair: pair[0], reverse=True)
        else:
            for repo in catalog.featured()[:8]:
                scored.append((0, repo))

        self.list.clear()
        self._rows = []
        palette = self._palette
        shown = scored[:_MAX_ROWS] if needle else scored[:_MAX_ROWS]
        for _score, item in shown:
            entry = QListWidgetItem(self.list)
            entry.setSizeHint(QSize(0, _ROW_H))
            if isinstance(item, str):
                widget = self._ref_row(item, palette)
                self._rows.append(("ref", item))
            else:
                widget = _HitRow(item, self._category_label(item), palette)
                self._rows.append(("repo", item))
            self.list.addItem(entry)
            self.list.setItemWidget(entry, widget)

        if not shown:
            entry = QListWidgetItem(self.list)
            entry.setSizeHint(QSize(0, _ROW_H))
            holder = QWidget()
            row = hbox(holder, (12, 8, 12, 8), 8)
            row.addWidget(label("没有本地结果。" if needle else "试试输入名称、分类，或 owner/repo。", "hint"))
            row.addStretch(1)
            if needle:
                row.addWidget(label("按「搜索」页可查全站 GitHub", "cardMeta"))
            self.list.addItem(entry)
            self.list.setItemWidget(entry, holder)

        height = min(len(shown), _MAX_ROWS) * (_ROW_H + 2) + (0 if shown else _ROW_H)
        self.list.setFixedHeight(max(_ROW_H, height) + 8)
        if shown:
            self.list.setCurrentRow(0)
        else:
            self.list.setCurrentRow(-1)
        # 结果少的时候面板要跟着收，不然底下挂一大块空白
        self.layout().activate()
        if self.isVisible():
            self.resize(self.width(), self.layout().totalSizeHint().height())

    def _ref_row(self, ref: str, palette: dict) -> QWidget:
        holder = QWidget()
        holder.setFixedHeight(_ROW_H)
        row = hbox(holder, (10, 6, 12, 6), 10)
        icon = QLabel()
        icon.setFixedSize(28, 28)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setPixmap(icons.pixmap("logo", palette.get("text", "#E6EDF3"), 18))
        icon.setStyleSheet(f"background-color: {palette.get('blue_soft')}; border-radius: 7px;")
        row.addWidget(icon)
        col = vbox(spacing=1)
        col.addWidget(label(f"打开 GitHub 仓库 {ref}", "rowTitle"))
        col.addWidget(label("不在本地目录里也能看，会实时拉取仓库信息", "rowSub"))
        row.addLayout(col, 1)
        row.addWidget(label("Enter", "kbd"))
        return holder

    # ------------------------------------------------------------------ 交互
    def _move(self, delta: int) -> None:
        count = self.list.count()
        if not count:
            return
        row = (self.list.currentRow() + delta) % count
        self.list.setCurrentRow(row)

    def _accept_current(self) -> None:
        row = self.list.currentRow()
        if 0 <= row < len(self._rows):
            self._activate(row)

    def _activate_item(self, item: QListWidgetItem) -> None:
        self._activate(self.list.row(item))

    def _activate(self, row: int) -> None:
        if not (0 <= row < len(self._rows)):
            return
        kind, value = self._rows[row]
        self.hide()
        if kind == "ref":
            self.chosen_ref.emit(str(value))
        else:
            self.chosen_repo.emit(value)
