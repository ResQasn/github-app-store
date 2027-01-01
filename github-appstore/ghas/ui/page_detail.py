"""应用详情页：README、版本列表、资产下载。"""

from __future__ import annotations

import re

from PySide6.QtCore import QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QProgressBar,
    QPushButton,
    QWidget,
)

from .. import icons

_CN_RE = re.compile(r"[\u4e00-\u9fa5]")


def _looks_chinese(text: str) -> bool:
    """文本是否已经主要是中文（本地判定，不为了一个正则把整个翻译模块拽进来）。"""
    if not text:
        return True
    return len(_CN_RE.findall(text)) >= max(4, len(text) * 0.08)

from ..api import ApiError, Asset, RateLimited, Release, Repo, markdown_to_html
from ..constants import (
    PLATFORM_LABEL,
    current_platform,
    fmt_count,
    fmt_size,
)
from ..context import ctx
from .base import Avatar, NetTextBrowser, Pill, hbox, label, vbox
from ..theme import make_palette, readme_html_style
from .cards import ElidedLabel
from .dialog import ConfirmDialog
from .parts import EmptyState, ScrollPage, StatBlock


def _plain(text: str, limit: int = 240) -> str:
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text or "")
    cleaned = re.sub(r"^[ \t]*([-*_]\s*){3,}$", "", cleaned, flags=re.M)  # 分隔线
    cleaned = cleaned.replace("\u00a0", " ")
    cleaned = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cleaned)
    cleaned = re.sub(r"[`*_>#]+", "", cleaned)
    cleaned = re.sub(r"^[-\s=]{3,}$", "", cleaned, flags=re.M)
    lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]
    joined = " · ".join(lines)
    return joined[:limit] + ("…" if len(joined) > limit else "")


class AssetRow(QFrame):
    """一个 Release 资产（安装包）。"""

    def __init__(self, repo_full_name: str, release: Release, asset: Asset, on_download, parent=None):
        super().__init__(parent)
        self.repo_full_name = repo_full_name
        self.release = release
        self.asset = asset
        self._request_download = on_download
        self.setObjectName("assetRow")
        self.setFixedHeight(54)

        root = vbox(self, (12, 8, 12, 8), 0)
        row = hbox(spacing=10)
        icon = QLabel()
        icon.setPixmap(icons.pixmap("download", "#8B949E", 15))
        icon.setFixedSize(16, 16)
        row.addWidget(icon)

        self.name = ElidedLabel(asset.name)
        self.name.setStyleSheet("font-size: 12px;")
        row.addWidget(self.name, 1)

        if asset.platform == current_platform():
            row.addWidget(Pill("本机", "ok"))
        info = QLabel(f"{PLATFORM_LABEL.get(asset.platform, '安装包')} · {fmt_size(asset.size)}")
        info.setObjectName("cardMeta")
        row.addWidget(info)

        self.button = QPushButton("下载")
        self.button.setObjectName("ghostBtn")
        self.button.setFixedSize(66, 30)
        self.button.setStyleSheet("padding: 0; font-size: 12px;")
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.clicked.connect(self._on_click)
        row.addWidget(self.button)
        root.addLayout(row)

        self.bar = QProgressBar()
        self.bar.setFixedHeight(5)
        self.bar.setTextVisible(False)
        self.bar.hide()
        root.addWidget(self.bar)

    # ------------------------------------------------------------------
    def key(self) -> str:
        return f"{self.repo_full_name}@{self.release.tag}::{self.asset.name}"

    def _on_click(self) -> None:
        downloads = ctx().downloads
        job = downloads.jobs.get(self.key())
        if job is not None and job.active:
            if job.state == "running":
                downloads.pause(job.key)
            elif job.state == "paused":
                downloads.resume(job.key)
            else:
                downloads.cancel(job.key)
            return
        self._request_download(self)

    def sync(self) -> None:
        job = ctx().downloads.jobs.get(self.key())
        if job is None:
            self.button.setText("下载")
            self.bar.hide()
            return
        if job.state == "running":
            self.button.setText(f"{job.progress}%")
            self.bar.show()
            self.bar.setValue(job.progress)
        elif job.state == "pending":
            self.button.setText("等待")
            self.bar.show()
            self.bar.setValue(0)
        elif job.state == "paused":
            self.button.setText("继续")
            self.bar.show()
            self.bar.setValue(job.progress)
        elif job.state == "error":
            self.button.setText("重试")
            self.bar.hide()
        elif job.state == "done":
            self.button.setText("完成")
            self.bar.hide()
        else:
            self.button.setText("下载")
            self.bar.hide()


class ReleaseCard(QFrame):
    def __init__(self, release: Release, repo_full_name: str, latest: bool = False, parent=None):
        super().__init__(parent)
        self.release = release
        self._repo_full = repo_full_name
        self.setObjectName("releaseCard")
        root = vbox(self, (16, 14, 16, 14), 0)

        head = hbox(spacing=8)
        tag = label(release.name or release.tag, "groupTitle")
        head.addWidget(tag)
        if latest:
            head.addWidget(Pill("最新", tone="ok"))
        if release.prerelease:
            head.addWidget(Pill("预发布", tone="warn"))
        head.addStretch(1)
        when = label(_date(release.published_at), "cardMeta")
        head.addWidget(when)
        root.addLayout(head)
        root.addSpacing(6)

        summary = label(_plain(release.body, 180) or "这个版本没有提供更新说明。", "cardMeta")
        summary.setWordWrap(True)
        root.addWidget(summary)

        if len((release.body or "").strip()) > 180:
            more_row = hbox(spacing=0)
            more_row.addStretch(1)
            more = QPushButton("完整更新说明")
            more.setObjectName("linkBtn")
            more.setCursor(Qt.CursorShape.PointingHandCursor)
            more.clicked.connect(self._show_notes)
            more_row.addWidget(more)
            root.addSpacing(4)
            root.addLayout(more_row)
            root.addSpacing(6)
        else:
            root.addSpacing(10)

        self.rows: list[AssetRow] = []
        if release.assets:
            sorted_assets = sorted(release.assets, key=_asset_rank)
            wrap = QWidget()
            inner = vbox(wrap, (0, 0, 0, 0), 6)
            for asset in sorted_assets:  # 全部列出，不再砍到 14 个
                row = AssetRow(repo_full_name, release, asset, self._download)
                inner.addWidget(row)
                self.rows.append(row)
            root.addWidget(wrap)
        else:
            hint = label("该版本没有可直接下载的安装包，可在 GitHub 页面查看源码。", "hint")
            hint.setWordWrap(True)
            root.addWidget(hint)

    def _download(self, row: AssetRow) -> None:
        if self._repo_obj is None:
            return
        job = ctx().downloads.jobs.get(row.key())
        if job is not None and job.active:
            if job.state == "paused":
                ctx().downloads.resume(job.key)
            return
        _confirm_and_download(self, self._repo_obj, self.release, row.asset)

    _repo_obj: Repo

    def bind_repo(self, repo: Repo) -> None:
        self._repo_obj = repo

    def _show_notes(self) -> None:
        from .notes_dialog import show_notes

        branch = getattr(self, "_repo_obj", None)
        branch = branch.default_branch if branch is not None else "main"
        show_notes(self, self.release, self._repo_full if hasattr(self, "_repo_full") else "", branch)

    def sync(self) -> None:
        for row in self.rows:
            row.sync()


def _date(iso: str) -> str:
    from ..api import humanize_time

    return humanize_time(iso)


def _asset_rank(asset: Asset) -> tuple:
    current = current_platform()
    preferred = 0 if asset.platform == current else 1 if asset.platform == "any" else 2
    return (preferred, -asset.size)


class DetailPage(QWidget):
    back_requested = Signal()
    open_repo = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._repo: Repo | None = None
        self._releases: list[Release] = []
        # 首屏先来 30 个版本（GitHub 一页最多 100）；不够再点「加载更多」
        self._release_limit = 12
        self._release_cards: list[ReleaseCard] = []
        self._tab = "about"
        self._palette = make_palette(ctx().settings.theme, ctx().settings.accent)
        self._token = 0
        self._readme_text = ""
        self._zh_readme = ""
        self._zh_desc = ""
        self._translated = False
        self._translating = False
        self._device_pick = None

        root = vbox(self, (0, 0, 0, 0), 0)
        root.addWidget(self._build_toolbar())

        self.page = ScrollPage(margins=(28, 10, 24, 30), spacing=0, parent=self)
        root.addWidget(self.page, 1)
        self._build_body()

        ctx().downloads.changed.connect(self._sync_downloads)

    # ------------------------------------------------------------------ UI
    def _build_toolbar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("titleBar")
        bar.setFixedHeight(46)
        row = hbox(bar, (20, 0, 16, 0), 10)

        back = QPushButton("返回")
        back.setObjectName("linkBtn")
        back.setCursor(Qt.CursorShape.PointingHandCursor)
        back.setIcon(icons.icon("chevron-left", "#8B949E", 15))
        back.clicked.connect(self.back_requested.emit)
        row.addWidget(back)

        self.crumb = ElidedLabel("")
        self.crumb.setObjectName("cardMeta")
        row.addWidget(self.crumb, 1)

        self.fav_button = QPushButton("收藏")
        self.fav_button.setObjectName("ghostBtn")
        self.fav_button.setFixedHeight(30)
        self.fav_button.setStyleSheet("padding: 0 12px; font-size: 12px;")
        self.fav_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fav_button.clicked.connect(self._toggle_favorite)
        row.addWidget(self.fav_button)

        self.web_button = QPushButton("在 GitHub 查看")
        self.web_button.setObjectName("ghostBtn")
        self.web_button.setFixedHeight(30)
        self.web_button.setStyleSheet("padding: 0 12px; font-size: 12px;")
        self.web_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.web_button.clicked.connect(self._open_web)
        row.addWidget(self.web_button)
        return bar

    def _build_device_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("deviceCard")
        root = vbox(card, (18, 14, 16, 14), 0)
        row = hbox(spacing=14)

        self.device_icon = QLabel()
        self.device_icon.setFixedSize(40, 40)
        self.device_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.device_icon.setStyleSheet(
            "background-color: rgba(63, 185, 80, 0.14); border-radius: 12px;"
        )
        self.device_icon.setPixmap(icons.pixmap("download", "#3FB950", 20))
        row.addWidget(self.device_icon, 0, Qt.AlignmentFlag.AlignTop)

        info = vbox(spacing=3)
        self.device_title = label("", "deviceTitle")
        info.addWidget(self.device_title)
        self.device_file = ElidedLabel("")
        self.device_file.setObjectName("cardMeta")
        info.addWidget(self.device_file)
        self.device_meta = label("", "hint")
        info.addWidget(self.device_meta)
        row.addLayout(info, 1)

        self.device_button = QPushButton("下载")
        self.device_button.setObjectName("primaryBtn")
        self.device_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.device_button.setMinimumWidth(128)
        self.device_button.clicked.connect(self._download_device)
        row.addWidget(self.device_button, 0, Qt.AlignmentFlag.AlignVCenter)

        root.addLayout(row)
        card.hide()
        self.device_card = card
        return card

    def _build_body(self) -> None:
        content = self.page.content

        self.hero = QFrame()
        self.hero.setObjectName("hero")
        hero_row = hbox(self.hero, (26, 24, 24, 24), 18)

        self.avatar = Avatar("", 76, 20, seed="?")
        hero_row.addWidget(self.avatar, 0, Qt.AlignmentFlag.AlignTop)

        info = vbox(spacing=6)
        self.title = label("", "detailTitle")
        self.title.setWordWrap(True)
        info.addWidget(self.title)
        self.owner = label("", "detailOwner")
        info.addWidget(self.owner)
        self.desc = label("", "detailDesc")
        self.desc.setWordWrap(True)
        self.desc.setMaximumWidth(760)
        self.desc.setMaximumHeight(46)  # 译文偶尔会偏长，别把 hero 撑变形
        info.addWidget(self.desc)
        info.addSpacing(10)

        actions = hbox(spacing=10)
        self.download_button = QPushButton("下载最新版")
        self.download_button.setObjectName("primaryBtn")
        self.download_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.download_button.clicked.connect(self._download_latest)
        actions.addWidget(self.download_button)

        self.folder_button = QPushButton("打开所在文件夹")
        self.folder_button.setObjectName("ghostBtn")
        self.folder_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.folder_button.clicked.connect(self._open_folder)
        self.folder_button.hide()
        actions.addWidget(self.folder_button)

        self.web_button2 = QPushButton("仓库主页")
        self.web_button2.setObjectName("ghostBtn")
        self.web_button2.setCursor(Qt.CursorShape.PointingHandCursor)
        self.web_button2.clicked.connect(self._open_web)
        actions.addWidget(self.web_button2)

        self.translate_button = QPushButton("译成中文")
        self.translate_button.setObjectName("ghostBtn")
        self.translate_button.setIcon(icons.icon("translate", "#8B949E", 15))
        self.translate_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.translate_button.clicked.connect(self._toggle_translate)
        actions.addWidget(self.translate_button)
        actions.addStretch(1)
        info.addLayout(actions)
        hero_row.addLayout(info, 1)
        content.addWidget(self.hero)
        content.addSpacing(16)

        stats = hbox(spacing=34)
        self.stat_star = StatBlock("0", "Star")
        self.stat_fork = StatBlock("0", "Fork")
        self.stat_issue = StatBlock("0", "开放议题")
        self.stat_update = StatBlock("—", "最近更新")
        self.stat_license = StatBlock("—", "许可证")
        for block in (self.stat_star, self.stat_fork, self.stat_issue, self.stat_update, self.stat_license):
            stats.addWidget(block)
        stats.addStretch(1)
        content.addLayout(stats)
        content.addSpacing(16)

        content.addWidget(self._build_device_card())
        content.addSpacing(16)

        tabs = hbox(spacing=26)
        self.tab_about = QPushButton("概览")
        self.tab_releases = QPushButton("版本与下载")
        for button, key in ((self.tab_about, "about"), (self.tab_releases, "releases")):
            button.setObjectName("tabBtn")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setProperty("active", "true" if key == self._tab else "false")
            button.clicked.connect(lambda _c=False, k=key: self._switch_tab(k))
            tabs.addWidget(button)
        tabs.addStretch(1)
        content.addLayout(tabs)
        content.addSpacing(6)

        divider = QFrame()
        divider.setObjectName("rowDivider")
        divider.setFixedHeight(1)
        content.addWidget(divider)
        content.addSpacing(14)


        # --- 概览
        self.readme = NetTextBrowser()
        self.readme.setObjectName("readmeView")
        self.readme.setOpenExternalLinks(True)
        self.readme.setFrameShape(QFrame.Shape.NoFrame)
        self.readme.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.readme.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.readme.setMinimumHeight(200)
        self.readme.document().documentLayout().documentSizeChanged.connect(self._fit_readme)
        self.about_state = EmptyState("book", "正在加载说明…", "", "")
        self.about_host = QWidget()
        about_layout = vbox(self.about_host, (0, 0, 0, 0), 0)
        about_layout.addWidget(self.readme)
        about_layout.addWidget(self.about_state)
        content.addWidget(self.about_host)

        # --- 版本
        self.releases_host = QWidget()
        self.releases_layout = vbox(self.releases_host, (0, 0, 0, 0), 12)
        self.release_state = EmptyState("package", "正在读取发行版…", "", "")
        self.releases_layout.addWidget(self.release_state)
        content.addWidget(self.releases_host)

        content.addStretch(1)

    # ------------------------------------------------------------------ 加载
    def load(self, repo: Repo) -> None:
        self._repo = repo
        self._releases = []
        self._release_cards = []
        self._release_limit = 12
        self._token += 1
        token = self._token

        self.avatar.set_url(repo.avatar)
        self.title.setText(repo.name)
        if repo.owner.lower() == repo.name.lower():
            self.owner.setText(f"由 {repo.owner} 发布 · {repo.license or '开源'}")
        else:
            self.owner.setText(f"{repo.owner} / {repo.name} · {repo.license or '开源'}")
        self.desc.setText(repo.description or "这个项目没有填写简介。")
        self.crumb.setText(repo.full_name)
        self._sync_favorite()
        self.stat_star.set_value(fmt_count(repo.stars))
        self.stat_fork.set_value(fmt_count(repo.forks))
        # 内置目录里没有议题数，别拿 0 冒充
        self.stat_issue.set_value(fmt_count(repo.issues) if repo.issues else "—")
        self.stat_update.set_value(_date(repo.pushed_at))
        self.stat_license.set_value(repo.license or "—")
        self._switch_tab("about")
        self.page.scroll_to_top()
        self._readme_text = ""
        self._zh_readme = ""
        self._zh_desc = ""
        self._translated = False
        self._translating = False
        self.translate_button.setText("译成中文")
        self.translate_button.setEnabled(True)
        self.device_card.hide()
        self._device_pick = None

        self.readme.setText("")
        self.readme.hide()
        self.about_state.show()
        self.about_state.set_text("正在加载说明…", "")
        self._clear_releases()
        self.release_state.show()
        self.release_state.set_text("正在读取发行版…", "")

        self._refresh_install_state()

        ctx().bg.submit(lambda: ctx().api.releases(repo.full_name, self._release_limit), lambda r: self._on_releases(token, r), lambda e: self._on_releases_fail(token, e))
        ctx().bg.submit(lambda: ctx().api.readme(repo.full_name), lambda r: self._on_readme(token, r), lambda e: self._on_readme_fail(token, e))

    def _on_readme(self, token: int, text: str) -> None:
        if token != self._token or self._repo is None:
            return
        if not text.strip():
            self.about_state.set_text("这个项目没有 README", "可以点击右上角在 GitHub 上查看源码。")
            self.about_state.set_icon("book", self._palette["muted"])
            return
        self._readme_text = text
        # 页面已经切走（用户在商店里翻别的应用）就先只留原文，别在后台把 HTML 和
        # README 图片渲染进一个看不见的文档 —— 那是内存悄悄涨上去的主因。
        if not self.isVisible():
            return
        self._apply_readme()
        self.about_state.hide()
        self.readme.show()

    def _apply_readme(self) -> None:
        if not self._repo or not self._readme_text:
            return
        source = self._zh_readme if (self._translated and self._zh_readme) else self._readme_text
        html = markdown_to_html(
            source,
            self._repo.full_name,
            self._repo.default_branch,
            self._palette,
            allow_images=ctx().settings.readme_images,
        )
        self.readme.document().setDefaultStyleSheet(readme_html_style(self._palette))
        self.readme.setHtml(html)

    def _on_readme_fail(self, token: int, exc: BaseException) -> None:
        if token != self._token:
            return
        self.about_state.set_text("说明加载失败", _error_hint(exc))
        self.about_state.set_icon("alert", self._palette["danger"])

    def _on_releases(self, token: int, releases: list[Release]) -> None:
        if token != self._token or self._repo is None:
            return
        self._releases = releases
        self._render_releases()
        self._update_device_card()
        self._refresh_install_state()

    def _on_releases_fail(self, token: int, exc: BaseException) -> None:
        if token != self._token:
            return
        self._clear_releases()
        self.release_state.show()
        self.release_state.set_text("版本列表加载失败", _error_hint(exc))
        self.release_state.set_icon("alert", self._palette["danger"])

    # ------------------------------------------------------------------ 渲染
    def _clear_releases(self) -> None:
        self._release_cards = []
        while self.releases_layout.count() > 1:
            item = self.releases_layout.takeAt(1)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def _render_releases(self) -> None:
        self._clear_releases()
        if not self._releases:
            self.release_state.show()
            self.release_state.set_text("还没有发布过版本", "作者可能只提供源码，点右上角去仓库看看。")
            self.release_state.set_icon("package", self._palette["muted"])
            return
        self.release_state.hide()
        latest_tag = next((r.tag for r in self._releases if not r.prerelease), "")
        for release in self._releases:
            card = ReleaseCard(release, self._repo.full_name, latest=(release.tag == latest_tag))
            card.bind_repo(self._repo)
            self._release_cards.append(card)
            self.releases_layout.addWidget(card)
        # 只显示了一部分版本时给个「加载更多」：之前固定 6 个，用户以为作者只发了这么几版
        if len(self._releases) >= self._release_limit and self._release_limit < 100:
            more = QPushButton(f"加载更多版本（已显示 {len(self._releases)} 个）")
            more.setObjectName("ghostBtn")
            more.setCursor(Qt.CursorShape.PointingHandCursor)
            more.clicked.connect(self._load_more_releases)
            self.releases_layout.addWidget(more)
        self._sync_downloads()

    def _load_more_releases(self) -> None:
        if not self._repo:
            return
        self._release_limit = 100
        token = self._token
        full_name = self._repo.full_name
        ctx().bg.submit(
            lambda: ctx().api.releases(full_name, self._release_limit),
            lambda r: self._on_more_releases(token, r),
            lambda e: None,
        )

    def _on_more_releases(self, token: int, releases: list[Release]) -> None:
        if token != self._token or not releases:
            return
        self._releases = releases
        self._render_releases()

    def _switch_tab(self, key: str) -> None:
        self._tab = key
        self.about_host.setVisible(key == "about")
        self.releases_host.setVisible(key == "releases")
        for button, name in ((self.tab_about, "about"), (self.tab_releases, "releases")):
            button.setProperty("active", "true" if name == key else "false")
            button.style().unpolish(button)
            button.style().polish(button)

    # ------------------------------------------------------------------ 生命周期
    def hideEvent(self, event):  # noqa: N802 - Qt 接口
        # 离开详情页立刻把 README 文档里的图片放掉：不清的话来回翻几个应用，
        # 每份 README 的解码图都压在内存里（实测空闲 20 秒能涨到 350 MB+）。
        super().hideEvent(event)
        self.readme.release()
        # 版本卡片每张带十几个控件，30 张就是几百个；离开时先放掉，回来再按需重建
        self._clear_releases()
        self._releases = []
        self.release_state.show()

    def showEvent(self, event):  # noqa: N802 - Qt 接口
        super().showEvent(event)
        # 回来时正文原文还在（_readme_text），重新渲染一次即可；图片走磁盘缓存，很快。
        if self._readme_text and self.readme.document().isEmpty():
            self._apply_readme()

    def _fit_readme(self, size) -> None:
        height = int(size.height()) + 18
        if abs(self.readme.height() - height) > 3:
            self.readme.setFixedHeight(max(200, min(height, 20000)))

    # ------------------------------------------------------------------ 操作
    def _sync_favorite(self) -> None:
        repo = getattr(self, "_repo", None)
        if repo is None:
            self.fav_button.setText("收藏")
            return
        saved = repo.full_name.lower() in {n.lower() for n in ctx().settings.favorites}
        self.fav_button.setText("★ 已收藏" if saved else "收藏")

    def _toggle_favorite(self) -> None:
        repo = getattr(self, "_repo", None)
        if repo is None:
            return
        settings = ctx().settings
        names = [n for n in settings.favorites if n.lower() != repo.full_name.lower()]
        added = len(names) == len(settings.favorites)
        if added:
            names.insert(0, repo.full_name)
        settings.favorites = names
        settings.save()
        self._sync_favorite()
        if ctx().window is not None:
            ctx().window.toast.show_message(
                f"已收藏 {repo.full_name}，可在「我的应用 → 收藏」找到" if added else f"已取消收藏 {repo.full_name}",
                "success" if added else "info",
                2000,
            )
        window = ctx().window
        if window is not None and hasattr(window, "library_page"):
            window.library_page.rebuild_favorites()

    def _open_web(self) -> None:
        if self._repo:
            QDesktopServices.openUrl(QUrl(self._repo.web_url))

    def _open_folder(self) -> None:
        app = ctx().store.get(self._repo.full_name) if self._repo else None
        if app and app.folder.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(app.folder)))

    def _download_latest(self) -> None:
        if not self._repo:
            return
        if not self._releases:
            self._switch_tab("releases")
            _toast("版本列表还在加载，稍等一下", "info")
            return
        current = current_platform()
        for release in self._releases:
            if release.prerelease:
                continue
            for asset in sorted(release.assets, key=_asset_rank):
                if asset.platform in (current, "any"):
                    _confirm_and_download(self, self._repo, release, asset)
                    return
        self._switch_tab("releases")
        _toast("没有找到适合当前系统的安装包，请在下方手动选择", "warn", 3200)

    # ------------------------------------------------------------------ 设备推荐
    def _compatible(self) -> tuple | None:
        """最新稳定版里最适合本机的那份安装包。"""
        current = current_platform()
        for release in self._releases:
            if release.prerelease:
                continue
            assets = [a for a in release.assets if a.platform == current]
            if not assets:
                assets = [a for a in release.assets if a.platform == "any"]
            if assets:
                best = sorted(assets, key=_asset_rank)[0]
                others = len([a for r in self._releases for a in r.assets if a.platform != current])
                return release, best, others
        return None

    def _update_device_card(self) -> None:
        if not self._repo:
            return
        current = current_platform()
        label_text = PLATFORM_LABEL.get(current, "你的系统")
        pick = self._compatible()
        self._device_pick = pick
        if pick is None:
            self.device_card.hide()
            return
        release, asset, others = pick
        self.device_title.setText(f"适配你的 {label_text}")
        self.device_file.setText(asset.name)
        bits = [f"{release.tag}", fmt_size(asset.size)]
        if others:
            bits.append(f"另有 {others} 个其他平台文件")
        self.device_meta.setText(" · ".join(bits))
        self.device_card.show()
        self._refresh_device_state()

    def _refresh_device_state(self) -> None:
        if not self._device_pick:
            return
        _release, asset, _others = self._device_pick
        key = f"{self._repo.full_name}@{_release.tag}::{asset.name}"
        job = ctx().downloads.jobs.get(key)
        if job is not None and job.active:
            self.device_button.setText(f"下载中 {job.progress}%")
        elif job is not None and job.state == "paused":
            self.device_button.setText(f"已暂停 {job.progress}%")
        elif ctx().store.get(self._repo.full_name):
            self.device_button.setText("重新下载")
        else:
            self.device_button.setText(f"下载 {PLATFORM_LABEL.get(current_platform(), '')} 版")

    def _download_device(self) -> None:
        if not self._repo or not self._device_pick:
            return
        release, asset, _others = self._device_pick
        _confirm_and_download(self, self._repo, release, asset)

    # ------------------------------------------------------------------ 翻译
    def _translate_names(self) -> list[str]:
        if not self._repo:
            return []
        repo = self._repo
        return [repo.name, repo.owner, repo.full_name, repo.name.replace("-", "")]

    def _ask_download_model(self) -> None:
        """模型没下载时引导一次，别让用户点完按钮什么都不发生。"""
        from .. import nmt

        if not nmt.status()["deps_ok"]:
            _toast(f"内置翻译缺推理库：{nmt.INSTALL_HINT}", "warn", 6000)
            return
        dialog = ConfirmDialog(
            self,
            "内置翻译模型还没下载",
            f"「译成中文」用的是本地神经网络翻译（{nmt.MODEL_TITLE}，约 {nmt.MODEL_MB:.0f} MB），"
            "需要先下载一次。下载完完全离线，以后不再联网。\n\n去「设置 → 翻译」下载（支持断点续传），"
            "或者先用词表模式应急？",
            ok_text="去下载",
            cancel_text="用词表应急",
        )
        dialog.center_on(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            window = ctx().window
            if window is not None and hasattr(window, "navigate"):
                window.navigate("settings")
                _toast("在「翻译 → 翻译模型」里点「下载模型」", "info", 5000)
            return
        self._fallback_translate()

    def _fallback_translate(self) -> None:
        """不下载模型时的兜底：临时用词表引擎翻一遍。"""
        if not self._repo:
            return
        from ..translate import translate_offline

        repo = self._repo
        token = self._token
        desc = repo.description or ""
        readme = self._readme_text or ""
        self.translate_button.setEnabled(False)
        self.translate_button.setText("翻译中…")

        def work():
            return (translate_offline(desc) if desc and not _looks_chinese(desc) else "",
                    translate_offline(readme[:6000]) if readme and not _looks_chinese(readme[:600]) else "")

        def ok(result):
            self.translate_button.setEnabled(True)
            if token != self._token:
                return
            zh_desc, zh_readme = result
            if not zh_desc and not zh_readme:
                self.translate_button.setText("译成中文")
                _toast("这段内容已经是中文了", "info")
                return
            self._zh_desc, self._zh_readme = zh_desc, zh_readme
            self._translated = True
            if zh_desc:
                self.desc.setText(zh_desc)
            self.translate_button.setText("显示原文")
            self._apply_readme()
            _toast("已用词表模式译成中文（术语级，不改变句子结构）", "warn", 3600)

        def fail(exc):
            self.translate_button.setEnabled(True)
            self.translate_button.setText("译成中文")
            _toast(str(exc) or "翻译失败", "error", 4200)

        ctx().bg.submit(work, ok, fail)

    def _toggle_translate(self) -> None:
        if self._translating:
            return
        if self._translated:
            self._translated = False
            self._zh_readme = ""
            self._zh_desc = ""
            if self._repo:
                self.desc.setText(self._repo.description or "这个项目没有填写简介。")
            self.translate_button.setText("译成中文")
            self._apply_readme()
            return
        translator = ctx().translator
        if not translator.configured():
            if translator.provider == "nmt":
                self._ask_download_model()
            else:
                _toast(translator.why_not(), "warn", 5000)
            return
        if not self._repo:
            return
        repo = self._repo
        token = self._token
        names = self._translate_names()
        self._translating = True
        self.translate_button.setEnabled(False)
        self.translate_button.setText("翻译中…")

        desc = repo.description or ""
        readme = (self._readme_text or "")

        def work():
            zh_desc = ""
            zh_readme = ""
            tr = ctx().translator
            if desc and not _looks_chinese(desc):
                zh_desc = tr.translate(desc, names=names)
            if readme and not _looks_chinese(readme[:600]):
                zh_readme = tr.translate_long(readme[:6000], names=names)
            return zh_desc, zh_readme

        def ok(result):
            self._translating = False
            self.translate_button.setEnabled(True)
            if token != self._token:
                return
            zh_desc, zh_readme = result
            if not zh_desc and not zh_readme:
                self.translate_button.setText("译成中文")
                _toast("这段内容已经是中文了", "info")
                return
            self._zh_desc = zh_desc
            self._zh_readme = zh_readme
            self._translated = True
            if zh_desc:
                self.desc.setText(zh_desc)
            self.translate_button.setText("显示原文")
            self._apply_readme()
            provider = ctx().translator.provider
            if provider == "nmt":
                _toast("已用内置翻译模型译成中文（本地推理，不走网络）", "ok", 3200)
            elif provider == "offline":
                _toast("已用词表模式译成中文（术语级）", "ok", 3200)
            else:
                _toast("已翻译成中文", "ok")

        def fail(exc):
            self._translating = False
            self.translate_button.setEnabled(True)
            self.translate_button.setText("译成中文")
            _toast(str(exc) or "翻译失败", "error", 4200)

        ctx().bg.submit(work, ok, fail)

    def _refresh_install_state(self) -> None:
        if not self._repo:
            return
        installed = ctx().store.get(self._repo.full_name)
        job = ctx().downloads.job_for(self._repo.full_name)
        if installed:
            self.download_button.setText("重新下载")
            self.folder_button.show()
        elif job and job.active:
            self.folder_button.hide()
            self.download_button.setText(f"下载中 {job.progress}%")
        else:
            self.folder_button.hide()
            current = current_platform()
            self.download_button.setText(f"下载 {PLATFORM_LABEL.get(current, '')} 版")

    def _sync_downloads(self) -> None:
        self._refresh_install_state()
        self._refresh_device_state()
        for card in self._release_cards:
            card.sync()

    # ------------------------------------------------------------------ 主题
    def apply_theme(self, palette: dict) -> None:
        self._palette = palette
        self.about_state.apply_theme(palette)
        self.release_state.apply_theme(palette)
        if self._repo and self.readme.isVisible():
            self._reload_readme_style()

    def _reload_readme_style(self) -> None:
        self._apply_readme()


def _confirm_and_download(parent: QWidget, repo: Repo, release: Release, asset: Asset) -> bool:
    """下载前确认来源 + 入队。返回是否真的开始下载。"""
    if ctx().settings.confirm_download:
        dialog = ConfirmDialog(
            parent,
            "下载前确认来源",
            (
                f"来自 {repo.full_name} 的官方 Release「{release.tag}」\n\n"
                f"文件：{asset.name}（{fmt_size(asset.size)}）\n\n"
                "开源项目的安装包由第三方开发者发布，本程序无法校验其安全性，"
                "请自行确认来源可信。下载完成后不会自动运行。"
            ),
            ok_text="开始下载",
        )
        dialog.center_on(parent)
        if not dialog.exec():
            return False
    ctx().downloads.enqueue(repo, release, asset)
    _toast(f"开始下载 {asset.name}", "ok")
    return True


def _error_hint(exc: BaseException) -> str:
    if isinstance(exc, RateLimited):
        return "GitHub 接口次数已用尽，请在「设置」里填入 Token 或稍后再试。"
    if isinstance(exc, ApiError):
        return exc.message
    return str(exc)


def _toast(text: str, kind: str = "info", timeout: int = 2400) -> None:
    window = ctx().window
    if window is not None and hasattr(window, "toast"):
        window.toast.show_message(text, kind, timeout)
