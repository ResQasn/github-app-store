"""我的应用：下载队列 + 已安装列表。"""

from __future__ import annotations

from PySide6.QtCore import QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QProgressBar, QPushButton, QWidget

from ..config import InstalledApp
from ..constants import fmt_size
from ..context import ctx
from .base import Avatar, Pill, hbox, label, vbox
from .cards import ElidedLabel
from .dialog import ConfirmDialog
from .parts import EmptyState, ScrollPage, SectionHeader


class DownloadRow(QFrame):
    def __init__(self, job, parent=None):
        super().__init__(parent)
        self.key = job.key
        self.setObjectName("assetRow")
        self.setFixedHeight(74)
        root = vbox(self, (14, 10, 14, 10), 9)

        row = hbox(spacing=12)
        self.avatar = Avatar(job.avatar, 34, 10, seed=job.display_name or job.repo)
        row.addWidget(self.avatar)

        info = vbox(spacing=2)
        self.name = ElidedLabel(job.display_name or job.repo)
        self.name.setStyleSheet("font-size: 13px; font-weight: 600;")
        info.addWidget(self.name)
        self.meta = ElidedLabel("")
        self.meta.setObjectName("cardMeta")
        info.addWidget(self.meta)
        row.addLayout(info, 1)

        self.pause_btn = QPushButton("暂停")
        self.pause_btn.setObjectName("ghostBtn")
        self.pause_btn.setFixedSize(56, 28)
        self.pause_btn.setStyleSheet("padding: 0; font-size: 12px;")
        self.pause_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pause_btn.clicked.connect(self._toggle)
        row.addWidget(self.pause_btn)

        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setObjectName("ghostBtn")
        self.cancel_btn.setFixedSize(56, 28)
        self.cancel_btn.setStyleSheet("padding: 0; font-size: 12px;")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(lambda: ctx().downloads.cancel(self.key))
        row.addWidget(self.cancel_btn)
        root.addLayout(row)

        self.bar = QProgressBar()
        self.bar.setFixedHeight(5)
        self.bar.setTextVisible(False)
        root.addWidget(self.bar)

    def _toggle(self) -> None:
        job = ctx().downloads.jobs.get(self.key)
        if not job:
            return
        if job.state == "running":
            ctx().downloads.pause(self.key)
        elif job.state == "paused":
            ctx().downloads.resume(self.key)

    def sync(self) -> None:
        job = ctx().downloads.jobs.get(self.key)
        if not job:
            return
        self.name.setText(job.display_name or job.repo)
        if job.state == "running":
            self.bar.setValue(job.progress)
            speed = f"{fmt_size(job.speed)}/s" if job.speed else "连接中…"
            self.meta.setText(f"{job.filename} · {job.progress}% · {speed}")
            self.pause_btn.setText("暂停")
        elif job.state == "paused":
            self.meta.setText(f"{job.filename} · 已暂停 {job.progress}%")
            self.pause_btn.setText("继续")
        elif job.state == "pending":
            self.meta.setText(f"{job.filename} · 排队中")
            self.pause_btn.setText("暂停")
        elif job.state == "checking":
            self.bar.setValue(100)
            self.meta.setText(f"{job.filename} · 校验 SHA-256…")
            self.pause_btn.setText("—")
        elif job.state == "error":
            self.meta.setText(job.error or "失败，可重试")
            self.pause_btn.setText("重试")
        elif job.verify == "ok":
            self.meta.setText(f"{job.filename} · 已完成 · SHA-256 校验通过")
            self.pause_btn.setText("—")
        elif job.verify == "bad":
            self.meta.setText(f"{job.filename} · 已完成 · ⚠ SHA-256 与官方值不符")
            self.pause_btn.setText("—")
        else:
            self.meta.setText(f"{job.filename} · 已完成" + ("（该版本未公布校验值）" if not job.digest else ""))
            self.pause_btn.setText("—")


class InstalledRow(QFrame):
    open_detail = Signal(str)

    def __init__(self, app: InstalledApp, parent=None):
        super().__init__(parent)
        self.app = app
        self.setObjectName("assetRow")
        self.setFixedHeight(74)
        root = hbox(self, (12, 10, 12, 10), 12)

        avatar = Avatar(app.avatar, 40, 11, seed=app.name)
        root.addWidget(avatar)

        info = vbox(spacing=2)
        title_row = hbox(spacing=6)
        title = ElidedLabel(app.name or app.repo)
        title.setStyleSheet("font-size: 13px; font-weight: 600;")
        title_row.addWidget(title)
        version = Pill(app.version or "未知版本")
        title_row.addWidget(version)
        title_row.addStretch(1)
        info.addLayout(title_row)

        sub = label(f"{app.repo} · {fmt_size(app.size)}", "cardMeta")
        info.addWidget(sub)
        root.addLayout(info, 1)

        open_btn = QPushButton("打开位置")
        open_btn.setObjectName("ghostBtn")
        open_btn.setFixedSize(84, 30)
        open_btn.setStyleSheet("padding: 0; font-size: 12px;")
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.clicked.connect(self._open_folder)
        root.addWidget(open_btn)

        remove_btn = QPushButton("移除")
        remove_btn.setObjectName("dangerGhost")
        remove_btn.setFixedSize(56, 30)
        remove_btn.setStyleSheet("padding: 0; font-size: 12px;")
        remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        remove_btn.clicked.connect(self._remove)
        root.addWidget(remove_btn)

    def _open_folder(self) -> None:
        folder = self.app.folder
        if folder.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        elif self.app.file:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.app.file))

    def _remove(self) -> None:
        dialog = ConfirmDialog(
            self,
            "从列表中移除？",
            (
                f"{self.app.name}（{self.app.version}）\n\n"
                "只会从「我的应用」里移除这条记录，磁盘上的文件不会被删除。"
                "如需彻底清理，请点「打开位置」自行删除。"
            ),
            ok_text="移除记录",
            danger=True,
        )
        dialog.center_on(self)
        if dialog.exec():
            ctx().store.remove(self.app.repo)


class FavoriteRow(QFrame):
    """收藏行：头像 + 名称 + 简介，右侧「查看」「取消收藏」。"""

    open_detail = Signal(str)
    unfavorited = Signal(str)

    def __init__(self, full_name: str, repo, parent=None):
        super().__init__(parent)
        self.full_name = full_name
        self.setObjectName("assetRow")
        self.setFixedHeight(74)
        root = hbox(self, (12, 10, 12, 10), 12)

        name = repo.name if repo is not None else full_name.split("/")[-1]
        avatar_url = repo.avatar if repo is not None else ""
        root.addWidget(Avatar(avatar_url, 40, 11, seed=name))

        info = vbox(spacing=2)
        title_row = hbox(spacing=6)
        title = label(name)
        title.setStyleSheet("font-size: 13px; font-weight: 600;")
        title.setMinimumWidth(120)
        title.setMaximumWidth(420)
        title_row.addWidget(title)
        if repo is not None and repo.stars >= 1000:
            title_row.addWidget(Pill(f"{repo.stars / 1000:.1f}k ★"))
        title_row.addStretch(1)
        info.addLayout(title_row)

        desc = (repo.description if repo is not None else "") or ""
        sub = label(f"{full_name}" + (f" · {desc[:42]}" if desc else ""), "cardMeta")
        info.addWidget(sub)
        root.addLayout(info, 1)

        open_btn = QPushButton("查看")
        open_btn.setObjectName("ghostBtn")
        open_btn.setFixedSize(64, 30)
        open_btn.setStyleSheet("padding: 0; font-size: 12px;")
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.clicked.connect(lambda: self.open_detail.emit(self.full_name))
        root.addWidget(open_btn)

        drop = QPushButton("取消收藏")
        drop.setObjectName("dangerGhost")
        drop.setFixedSize(84, 30)
        drop.setStyleSheet("padding: 0; font-size: 12px;")
        drop.setCursor(Qt.CursorShape.PointingHandCursor)
        drop.clicked.connect(lambda: self.unfavorited.emit(self.full_name))
        root.addWidget(drop)


class LibraryPage(ScrollPage):
    open_detail = Signal(str)
    open_repo_object = Signal(object)

    def __init__(self, parent=None):
        super().__init__(margins=(28, 18, 24, 30), spacing=0, parent=parent)

        self.dl_header = SectionHeader("正在下载", "")
        self.content.addWidget(self.dl_header)
        self.content.addSpacing(12)
        self.dl_host = QWidget()
        self.dl_layout = vbox(self.dl_host, (0, 0, 0, 0), 8)
        self.content.addWidget(self.dl_host)
        self.content.addSpacing(26)

        self.installed_header = SectionHeader("已安装", "")
        self.content.addWidget(self.installed_header)
        self.content.addSpacing(12)
        self.installed_host = QWidget()
        self.installed_layout = vbox(self.installed_host, (0, 0, 0, 0), 8)
        self.content.addWidget(self.installed_host)

        self.content.addSpacing(26)
        self.fav_header = SectionHeader("收藏", "点详情页的「收藏」把应用攒到这里")
        self.content.addWidget(self.fav_header)
        self.content.addSpacing(12)
        self.fav_host = QWidget()
        self.fav_layout = vbox(self.fav_host, (0, 0, 0, 0), 8)
        self.content.addWidget(self.fav_host)

        self.empty = EmptyState(
            "package",
            "还没有安装任何应用",
            "去「发现」页挑一个试试，下载完成后会出现在这里。",
            "",
        )
        self.content.addWidget(self.empty, 1)
        self.content.addStretch(0)

        self._rows: dict[str, DownloadRow] = {}
        self._built_keys: list[str] = []
        self._installed_rows: list[InstalledRow] = []

        self._tick = QTimer(self)
        self._tick.setInterval(150)
        self._tick.timeout.connect(self._sync_rows)
        self._tick.start()

        ctx().downloads.changed.connect(self._refresh)
        ctx().store.add_listener(self._rebuild_installed)
        self._rebuild_installed()
        self.rebuild_favorites()
        self._refresh()

    # ------------------------------------------------------------------
    def _refresh(self) -> None:
        jobs = [ctx().downloads.jobs[k] for k in ctx().downloads.order if k in ctx().downloads.jobs]
        active = [j for j in jobs if j.active]
        keys = [j.key for j in active]
        if keys != self._built_keys:
            self._built_keys = keys
            self._rows = {}
            while self.dl_layout.count():
                item = self.dl_layout.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.setParent(None)
                    widget.deleteLater()
            for job in active:
                row = DownloadRow(job)
                self._rows[job.key] = row
                self.dl_layout.addWidget(row)
        self.dl_host.setVisible(bool(active))
        self.dl_header.setVisible(bool(active))
        if active:
            self.dl_header.set_sub(f"{len(active)} 个任务在队列中")
        self._sync_rows()
        self._update_empty()

    def _sync_rows(self) -> None:
        for row in self._rows.values():
            row.sync()

    def _rebuild_installed(self) -> None:
        while self.installed_layout.count():
            item = self.installed_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._installed_rows = []
        for app in ctx().store.apps:
            row = InstalledRow(app)
            row.open_detail.connect(self.open_detail.emit)
            self._installed_rows.append(row)
            self.installed_layout.addWidget(row)
        self.installed_header.set_sub(f"{len(ctx().store.apps)} 个应用" if ctx().store.apps else "")
        self._update_empty()

    def rebuild_favorites(self) -> None:
        while self.fav_layout.count():
            item = self.fav_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        favorites = list(ctx().settings.favorites)
        for full_name in favorites:
            repo = ctx().catalog.get(full_name)
            row = FavoriteRow(full_name, repo)
            row.open_detail.connect(self.open_detail.emit)
            row.unfavorited.connect(self._unfavorite)
            self.fav_layout.addWidget(row)
        self.fav_header.set_sub(
            f"{len(favorites)} 个应用" if favorites else "点详情页的「收藏」把应用攒到这里"
        )
        self.fav_host.setVisible(bool(favorites))
        self._update_empty()

    def _unfavorite(self, full_name: str) -> None:
        settings = ctx().settings
        settings.favorites = [n for n in settings.favorites if n.lower() != full_name.lower()]
        settings.save()
        self.rebuild_favorites()
        window = ctx().window
        if window is not None and getattr(window, "detail_page", None) is not None:
            page = window.detail_page
            repo = getattr(page, "_repo", None)
            if repo is not None and repo.full_name.lower() == full_name.lower():
                page._sync_favorite()

    def _update_empty(self) -> None:
        has_jobs = bool(self._built_keys)
        has_apps = bool(ctx().store.apps)
        has_fav = bool(ctx().settings.favorites)
        self.installed_host.setVisible(has_apps)
        self.installed_header.setVisible(has_apps)
        self.empty.setVisible(not has_jobs and not has_apps and not has_fav)

    def on_shown(self) -> None:
        self._refresh()
        self._rebuild_installed()
        self.rebuild_favorites()

    def apply_theme(self, palette: dict) -> None:
        self.empty.apply_theme(palette)
