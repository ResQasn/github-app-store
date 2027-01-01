"""应用卡片：仓库 → 商店卡片。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QSizePolicy, QWidget

from ..api import Repo
from ..constants import PLATFORM_LABEL, current_platform, fmt_count
from ..context import ctx
from .base import Avatar, Pill, clamp_text, hbox, vbox


class ElidedLabel(QLabel):
    """单行文本，宽度变化时自动加省略号。"""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._full = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def setText(self, text: str) -> None:  # noqa: N802
        self._full = text
        self._refresh()

    def text(self) -> str:  # noqa: A003
        return self._full

    def _refresh(self) -> None:
        width = max(10, self.width() - 2)
        metrics = QFontMetrics(self.font())
        super().setText(metrics.elidedText(self._full, Qt.TextElideMode.ElideRight, width))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._refresh()


class RepoCard(QFrame):
    """商店里的应用卡片。

    卡片支持「复用」：搜下一次时不再销毁重建，只调 bind() 换数据。
    一次搜索重建 16 张卡在 Windows 上要 150 ms 以上，输入时就会顿；复用后降到个位毫秒。
    """

    clicked = Signal(object)
    action = Signal(object)

    PILL_SLOTS = 3

    def __init__(self, repo: Repo | None = None, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.setObjectName("card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(154)
        self.setMinimumWidth(280)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._platforms: list[str] = []

        root = vbox(self, (15, 13, 13, 12), 0)

        top = hbox(spacing=10)
        self.avatar = Avatar("", 46, 13, seed="", parent=self)
        top.addWidget(self.avatar, 0, Qt.AlignmentFlag.AlignTop)

        titles = vbox(spacing=2)
        self.title = ElidedLabel("")
        self.title.setObjectName("cardTitle")
        self.owner = ElidedLabel("")
        self.owner.setObjectName("cardOwner")
        titles.addWidget(self.title)
        titles.addWidget(self.owner)
        top.addLayout(titles, 1)

        self.button = QPushButton("获取")
        self.button.setObjectName("getBtn")
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setFixedHeight(28)
        self.button.clicked.connect(lambda: self.action.emit(self.repo))
        top.addWidget(self.button, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(top)

        self.desc = QLabel()
        self.desc.setObjectName("cardDesc")
        self.desc.setWordWrap(False)
        self.desc.setFixedHeight(36)
        self.desc.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.desc.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        root.addSpacing(6)
        root.addWidget(self.desc)

        root.addStretch(1)

        meta = hbox(spacing=14)
        self.star = QLabel()
        self.star.setObjectName("cardMeta")
        self.fork = QLabel()
        self.fork.setObjectName("cardMeta")
        meta.addWidget(self.star)
        meta.addWidget(self.fork)

        # 语言槽：一个圆点 + 文字，整体可隐藏（预建，避免每次搜索重造控件）
        self._lang_wrap = QWidget()
        lang_row = hbox(self._lang_wrap, (0, 0, 0, 0), 5)
        self._lang_dot = QLabel()
        self._lang_dot.setFixedSize(8, 8)
        self._lang_text = QLabel()
        self._lang_text.setObjectName("cardLang")
        lang_row.addWidget(self._lang_dot)
        lang_row.addWidget(self._lang_text)
        meta.addWidget(self._lang_wrap)

        meta.addStretch(1)

        self._pills = [Pill("") for _ in range(self.PILL_SLOTS)]
        for pill in self._pills:
            pill.hide()
            meta.addWidget(pill)
        root.addLayout(meta)

        if repo is not None:
            self.bind(repo)

    # ------------------------------------------------------------------
    def bind(self, repo: Repo) -> None:
        """换一张卡的数据（不重建控件）。"""
        same = self.repo is not None and self.repo.full_name == repo.full_name
        self.repo = repo
        self.title.setText(repo.name)
        self.owner.setText(repo.owner)

        if not same:
            self.avatar.set_image(repo.avatar, repo.owner or repo.name)

        self._refresh_text()

        lang = repo.language or ""
        self._lang_wrap.setVisible(bool(lang))
        if lang:
            self._lang_dot.setStyleSheet(f"background-color: {_lang_color(lang)}; border-radius: 4px;")
            self._lang_text.setText(lang)

        platforms = _guess_platforms(repo)
        keys = [p for p, _t in platforms]
        if keys != self._platforms:
            self._platforms = keys
            for index, pill in enumerate(self._pills):
                if index < len(platforms):
                    key, label_text = platforms[index]
                    pill.setText(label_text)
                    pill.setProperty("platform", key)
                    pill.style().unpolish(pill)
                    pill.style().polish(pill)
                    pill.show()
                else:
                    pill.hide()

        self.refresh_state()

    # ------------------------------------------------------------------
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.repo is not None:
            self._refresh_text()

    def _refresh_text(self) -> None:
        if self.repo is None:
            return
        available = max(90, self.width() - 30)
        metrics = QFontMetrics(self.desc.font())
        self.desc.setText(clamp_text(self.repo.description or "暂无简介", metrics, available, 2))
        self.star.setText(f"★ {fmt_count(self.repo.stars)}")
        self.fork.setText(f"⑂ {fmt_count(self.repo.forks)}")
        self.setToolTip(self.repo.description or self.repo.full_name)

    def refresh_state(self) -> None:
        """根据安装 / 下载状态更新按钮。"""
        if self.repo is None:
            return
        store = ctx().store
        job = ctx().downloads.job_for(self.repo.full_name)
        state = ""
        if job is not None:
            if job.state == "running":
                text = f"{job.progress}%"
            elif job.state == "paused":
                text = "已暂停"
            else:
                text = "等待中"
        elif store.contains(self.repo.full_name):
            text = "已安装"
            state = "installed"
        else:
            text = "获取"
        if self.button.text() == text and self.button.property("state") == state:
            return  # 没变就别重刷样式（unpolish/polish 不便宜）
        self.button.setText(text)
        self.button.setProperty("state", state)
        self.button.style().unpolish(self.button)
        self.button.style().polish(self.button)

    # ------------------------------------------------------------------
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.repo)
        super().mouseReleaseEvent(event)

    def apply_theme(self, palette: dict) -> None:
        self.star.setStyleSheet(f"color: {palette['muted']};")
        self.fork.setStyleSheet(f"color: {palette['muted']};")


_LANG_COLORS = {
    "Python": "#3572A5",
    "TypeScript": "#3178C6",
    "JavaScript": "#F1E05A",
    "Rust": "#DEA584",
    "Go": "#00ADD8",
    "C++": "#F34B7D",
    "C": "#555555",
    "Java": "#B07219",
    "C#": "#178600",
    "Ruby": "#701516",
    "Swift": "#F05138",
    "Kotlin": "#A97BFF",
    "Dart": "#00B4AB",
    "Shell": "#89E051",
    "Lua": "#000080",
    "Zig": "#EC915C",
    "Vue": "#41B883",
    "HTML": "#E34C26",
    "CSS": "#563D7C",
}


def _lang_color(language: str) -> str:
    return _LANG_COLORS.get(language, "#8B949E")


def _guess_platforms(repo: Repo) -> list[tuple[str, str]]:
    """从 topics / 描述里猜平台，最多显示 3 个。"""
    text = " ".join(repo.topics + [repo.description.lower()]).lower()
    if "cross-platform" in text or "cross platform" in text:
        return [("any", PLATFORM_LABEL["any"])]
    found: list[str] = []
    if any(k in text for k in ("windows", "win32", "win64", "desktop")):
        found.append("win")
    if any(k in text for k in ("macos", "mac", "osx", "darwin")):
        found.append("mac")
    if any(k in text for k in ("linux", "gtk", "qt", "kde")):
        found.append("linux")
    if not found:
        if any(k in text for k in ("cli", "terminal", "tui", "command-line")):
            found.append("any")
    current = current_platform()
    found = [p for p in found if p in PLATFORM_LABEL]
    found.sort(key=lambda p: 0 if p == current else 1)
    return [(p, PLATFORM_LABEL[p]) for p in found[:3]]


class SkeletonCard(QFrame):
    """加载占位卡。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("skeletonCard")
        self.setFixedHeight(154)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        root = vbox(self, (15, 15, 15, 14), 10)

        top = hbox(spacing=10)
        self.avatar = QLabel()
        self.avatar.setObjectName("skeletonBlock")
        self.avatar.setFixedSize(46, 46)
        top.addWidget(self.avatar)
        titles = vbox(spacing=7)
        line_a = QLabel()
        line_a.setObjectName("skeletonBlock")
        line_a.setFixedSize(120, 12)
        line_b = QLabel()
        line_b.setObjectName("skeletonBlock")
        line_b.setFixedSize(70, 9)
        titles.addWidget(line_a)
        titles.addWidget(line_b)
        top.addLayout(titles, 1)
        root.addLayout(top)

        body_a = QLabel()
        body_a.setObjectName("skeletonBlock")
        body_a.setFixedHeight(9)
        body_b = QLabel()
        body_b.setObjectName("skeletonBlock")
        body_b.setFixedHeight(9)
        body_b.setFixedWidth(160)
        root.addWidget(body_a)
        root.addWidget(body_b)
        root.addStretch(1)

        # 骨架屏不再跑无限透明度动画：QGraphicsOpacityEffect 每帧都要离屏重绘一次，
        # 6 张卡同时呼吸时 Windows 上肉眼可见地掉帧，静态灰块效果一样、CPU 归零。
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
