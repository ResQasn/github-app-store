"""应用卡片：仓库 → 商店卡片。"""

from __future__ import annotations

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QSizePolicy, QWidget

from ..api import Repo
from .. import i18n
from ..constants import PLATFORM_LABEL, current_platform, fmt_count
from ..context import ctx
from .base import Avatar, ClipLabel, Pill, clamp_text, hbox, vbox

_CJK = re.compile(r"[\u4e00-\u9fff]")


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
    DESC_LINES = 2
    PAD_X, PAD_TOP, PAD_BOTTOM = 15, 13, 12

    def __init__(self, repo: Repo | None = None, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.setObjectName("card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumWidth(280)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._platforms: list[str] = []
        self._tr_source = ""      # 正在/已经送翻译的原文
        self._tr_done = ""        # 已经拿到译文的那句原文
        self._desc_h = ClipLabel.height_for_lines(self.font(), self.DESC_LINES, 4)
        self.setFixedHeight(self._card_height())

        root = vbox(self, (self.PAD_X, self.PAD_TOP, self.PAD_X, self.PAD_BOTTOM), 0)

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

        self.button = QPushButton(i18n.t("btn.get"))
        self.button.setObjectName("getBtn")
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setFixedHeight(28)
        self.button.clicked.connect(lambda: self.action.emit(self.repo))
        top.addWidget(self.button, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(top)

        self.desc = ClipLabel()
        self.desc.setObjectName("cardDesc")
        self.desc.setWordWrap(False)
        self.desc.setFixedHeight(self._desc_h)
        self.desc.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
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

    def _card_height(self) -> int:
        """按当前字体行高算卡片高度，别写死 154 —— 125% 缩放 / 大字体下会装不下两行描述。"""
        meta_h = ClipLabel.height_for_lines(self.font(), 1, 8)
        computed = self.PAD_TOP + 46 + 6 + self._desc_h + 6 + meta_h + self.PAD_BOTTOM
        return int(max(154, computed))

    # ------------------------------------------------------------------
    def bind(self, repo: Repo) -> None:
        """换一张卡的数据（不重建控件）。"""
        same = self.repo is not None and self.repo.full_name == repo.full_name
        if not same:
            self._tr_source = ""
            self._tr_done = ""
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
        source = self._description()
        text = clamp_text(source or "暂无简介", metrics, available, self.DESC_LINES)
        self.desc.setText(text)
        self.star.setText(f"★ {fmt_count(self.repo.stars)}")
        self.fork.setText(f"⑂ {fmt_count(self.repo.forks)}")
        self.setToolTip(self._full_description())
        self._maybe_translate()

    def _full_description(self) -> str:
        desc = self.repo.description if self.repo else ""
        zh = ctx().translated(desc) if (desc and _CJK.search(desc) is None) else desc
        return zh or desc or ""

    def _description(self) -> str:
        """卡片上要显示的简介：开了自动翻译就用中文，没译好先用原文。"""
        desc = self.repo.description if self.repo else ""
        if not desc or not getattr(ctx().settings, "auto_translate", True):
            return desc
        if _CJK.search(desc):  # 本来就是中文
            return desc
        zh = ctx().translated(desc)
        if zh and zh != desc:
            self._tr_done = desc
            return zh
        return desc

    def _maybe_translate(self) -> None:
        """英文简介丢到后台翻，译好后就地换掉 —— 绝不阻塞滚动和搜索。"""
        repo = self.repo
        if repo is None:
            return
        desc = (repo.description or "").strip()
        if not desc or _CJK.search(desc) or not getattr(ctx().settings, "auto_translate", True):
            return
        if self._tr_done == desc or self._tr_source == desc:
            return
        try:
            if not ctx().translator.configured():
                return  # 没下模型 / 没配服务，安静地显示原文
        except Exception:  # noqa: BLE001
            return
        self._tr_source = desc

        def work():
            return ctx().translator.translate(desc)

        def ok(text):
            self._tr_source = ""
            if not text or self.repo is None or self.repo.description != desc:
                return  # 卡片已经被复用成别的应用了，别把译文贴错人
            self._tr_done = desc
            self._refresh_text()

        def fail(exc):
            self._tr_source = ""

        try:
            ctx().bg.submit(work, ok, fail)
        except Exception:  # noqa: BLE001
            self._tr_source = ""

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
                text = i18n.t("btn.paused")
            else:
                text = i18n.t("btn.queued")
        elif store.contains(self.repo.full_name):
            text = i18n.t("btn.installed")
            state = "installed"
        else:
            text = i18n.t("btn.get")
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

    # 卡片的星标/分叉颜色由 QSS 的 #cardMeta 统一给，不再逐个 setStyleSheet：
    # 每张卡两个 setStyleSheet = 每次换肤上百次 style polish，是「切深浅卡一下」的主要来源。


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
        desc_h = ClipLabel.height_for_lines(self.font(), RepoCard.DESC_LINES, 4)
        meta_h = ClipLabel.height_for_lines(self.font(), 1, 8)
        self.setFixedHeight(int(max(154, 13 + 46 + 6 + desc_h + 6 + meta_h + 12)))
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
