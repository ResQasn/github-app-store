"""主窗口：侧栏导航 + 标题栏 + 页面栈。"""

from __future__ import annotations

import os
import threading

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QKeySequence, QLinearGradient, QPainter, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsOpacityEffect,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QWidget,
)

from .. import icons, memory
from .. import nmt
from ..api import Repo
from ..constants import APP_NAME, APP_TAGLINE, APP_VERSION
from ..context import ctx
from .. import i18n
from ..theme import ACCENTS, build_qss, make_palette
from .base import Toast, hbox, label, vbox
from .dialog import ConfirmDialog
from .frameless import FramelessWindow
from .page_detail import DetailPage
from .page_library import LibraryPage
from .page_publish import PublishPage
from .page_settings import SettingsPage
from .command_palette import CommandPalette
from .page_store import SearchPage, StorePage


class LogoBadge(QWidget):
    """侧栏品牌标：渐变圆角块 + 白色包裹图标。"""

    def __init__(self, size: int = 34, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._colors = ("#2EA043", "#1F6FEB")
        self._pm = icons.pixmap("package", "#FFFFFF", int(size * 0.56))

    def set_colors(self, color_a: str, color_b: str) -> None:
        self._colors = (color_a, color_b)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0.0, QColor(self._colors[0]))
        gradient.setColorAt(1.0, QColor(self._colors[1]))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        radius = self.width() * 0.3
        painter.drawRoundedRect(self.rect(), radius, radius)
        x = (self.width() - self._pm.width() / self._pm.devicePixelRatio()) / 2
        y = (self.height() - self._pm.height() / self._pm.devicePixelRatio()) / 2
        painter.drawPixmap(int(x), int(y), self._pm)
        painter.end()


class Sidebar(QWidget):
    navigate = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sidebarRoot")
        self.setFixedWidth(232)
        self._buttons: dict[str, QPushButton] = {}
        self._colors: dict[str, str] = {}

        root = vbox(self, (14, 18, 14, 16), 0)

        brand = hbox(spacing=11)
        self.logo = LogoBadge(34)
        brand.addWidget(self.logo)
        texts = vbox(spacing=1)
        title = label(APP_NAME, "brandTitle")
        texts.addWidget(title)
        texts.addWidget(label("开源应用商店", "brandSub"))
        brand.addLayout(texts, 1)
        root.addLayout(brand)
        root.addSpacing(22)

        items = [
            ("store", i18n.t("nav.store"), "compass"),
            ("search", i18n.t("nav.search"), "search"),
            ("library", i18n.t("nav.library"), "package"),
            ("publish", i18n.t("nav.publish"), "upload"),
            ("settings", i18n.t("nav.settings"), "settings"),
        ]
        for key, text, icon_name in items:
            button = QPushButton(text)
            button.setObjectName("navBtn")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFixedHeight(38)
            button.setIconSize(QSize(18, 18))
            button.clicked.connect(lambda _c=False, k=key: self.navigate.emit(k))
            button.setProperty("i18n", f"nav.{key}")
            self._buttons[key] = button
            self._colors[key] = icon_name
            root.addWidget(button)
            root.addSpacing(2)

        root.addStretch(1)

        self.status_card = QFrame()
        self.status_card.setObjectName("groupCard")
        card = vbox(self.status_card, (12, 10, 12, 10), 3)
        self.status_title = label(i18n.t("side.status"), "cardOwner")
        card.addWidget(self.status_title)
        self.status_line = label(i18n.t("side.none"), "hint")
        self.status_line.setWordWrap(True)
        card.addWidget(self.status_line)
        root.addWidget(self.status_card)
        root.addSpacing(12)

        self.version = label(f"v{APP_VERSION} · 数据来自 GitHub", "brandSub")
        self.version.setWordWrap(True)
        root.addWidget(self.version)

        edge = QFrame(self)
        edge.setObjectName("sidebarEdge")
        edge.setFixedWidth(1)

    def set_active(self, key: str) -> None:
        for name, button in self._buttons.items():
            button.setProperty("active", "true" if name == key else "false")
            button.style().unpolish(button)
            button.style().polish(button)

    def refresh_icons(self, color: str) -> None:
        for key, button in self._buttons.items():
            button.setIcon(icons.icon(self._colors[key], color, 18))

    def update_status(self) -> None:
        installed = len(ctx().store.apps)
        jobs = len(ctx().downloads.active_jobs())
        if installed == 0 and jobs == 0:
            self.status_line.setText(i18n.t("side.none"))
        elif jobs:
            self.status_line.setText(f"{installed} · {jobs}")
        else:
            self.status_line.setText(f"{installed}")


class TitleBar(QFrame):
    search_submitted = Signal(str)
    search_typed = Signal(str)
    theme_toggled = Signal()
    minimize_clicked = Signal()
    maximize_clicked = Signal()
    close_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("titleBar")
        self.setFixedHeight(58)
        self._colors: dict[str, str] = {}

        row = hbox(self, (24, 0, 14, 0), 12)

        titles = vbox(spacing=1)
        self.page_title = label("发现", "pageTitle")
        self.page_sub = label("", "pageSub")
        titles.addWidget(self.page_title)
        titles.addWidget(self.page_sub)
        row.addLayout(titles)
        row.addStretch(1)

        self.search = QLineEdit()
        self.search.setObjectName("searchBox")
        self.search.setPlaceholderText(i18n.t("search.placeholder"))
        self.search.setProperty("i18nPh", "search.placeholder")
        self.search.setFixedWidth(320)
        self.search.setFixedHeight(36)
        self.search.returnPressed.connect(self._submit)
        self._type_timer = QTimer(self)
        self._type_timer.setSingleShot(True)
        self._type_timer.setInterval(150)
        self._type_timer.timeout.connect(lambda: self.search_typed.emit(self.search.text().strip()))
        self.search.textChanged.connect(lambda _: self._type_timer.start())
        row.addWidget(self.search)

        row.addSpacing(6)
        self.theme_button = QPushButton()
        self.theme_button.setObjectName("winBtn")
        self.theme_button.setFixedSize(34, 30)
        self.theme_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_button.setToolTip("切换深色 / 浅色")
        self.theme_button.clicked.connect(self.theme_toggled.emit)
        row.addWidget(self.theme_button)

        row.addSpacing(4)
        buttons = [
            ("minimize", "minimize_clicked", "最小化"),
            ("maximize", "maximize_clicked", "最大化"),
            ("close", "close_clicked", "关闭"),
        ]
        self.window_buttons: list[QPushButton] = []
        for icon_name, signal_name, tip in buttons:
            button = QPushButton()
            button.setObjectName("winBtn")
            button.setFixedSize(34, 30)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(tip)
            if icon_name == "close":
                button.setProperty("closeRole", "true")
            button.clicked.connect(getattr(self, signal_name).emit)
            row.addWidget(button)
            self.window_buttons.append(button)
            self._colors[icon_name] = icon_name

    # ------------------------------------------------------------------
    def _submit(self) -> None:
        text = self.search.text().strip()
        if text:
            self.search_submitted.emit(text)

    def set_page(self, title: str, sub: str = "") -> None:
        self.page_title.setText(title)
        self.page_sub.setText(sub)
        self.page_sub.setVisible(bool(sub))

    def refresh_icons(self, palette: dict, mode: str) -> None:
        self.theme_button.setIcon(icons.icon("moon" if mode == "dark" else "sun", palette["dim"], 17))
        for button, name in zip(self.window_buttons, ("minimize", "maximize", "close")):
            button.setIcon(icons.icon(name, palette["dim"], 16))
        # 搜索框放大镜
        for action in self.search.actions():
            self.search.removeAction(action)
        self.search.addAction(icons.icon("search", palette["muted"], 15), QLineEdit.ActionPosition.LeadingPosition)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            window = self.window()
            if hasattr(window, "start_drag"):
                window.start_drag()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.maximize_clicked.emit()
        super().mouseDoubleClickEvent(event)


class MainWindow(FramelessWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        ctx().window = self
        self.palette_tokens = make_palette(ctx().settings.theme, ctx().settings.accent)
        self._page_keys = ["store", "search", "library", "publish", "settings", "detail"]

        self._build()
        self._connect()
        self.apply_theme(initial=True)
        self._status_timer = QTimer(self)
        self._status_timer.setInterval(1200)
        self._status_timer.timeout.connect(self.sidebar.update_status)
        self._status_timer.start()

        # 每 15 小时上新 2 个：一分钟检查一次，到点就补
        self._arrival_timer = QTimer(self)
        self._arrival_timer.setInterval(60_000)
        self._arrival_timer.timeout.connect(self._check_arrivals)
        self._arrival_timer.start()
        QTimer.singleShot(1200, self._check_arrivals)
        # 首屏稳定后，趁空闲把设置页建好：用户点「设置」时就不用等构建了
        QTimer.singleShot(3000, self._prewarm_settings)
        # 装完先问一句要不要下翻译模型（安装包里不带模型，601 MB 太大）
        # v1.2.3：不再启动就弹「下载翻译模型」确认框。用户反馈「为什么总是出现这个」——
        # 弹窗改成只在真正点「译成中文」/「下载模型」时才出现，启动路径上一个弹窗都不留。
        # QTimer.singleShot(2600, self._maybe_prompt_model)
        # 每 20 秒整理一次内存：把头像/图片 LRU 缩到下限并跑一次 gc。
        # 用户不操作时程序不应该越躺越胖（v1.2.3 实测空闲会爬到 350 MB+）。
        self._trim_timer = QTimer(self)
        self._trim_timer.setInterval(20_000)
        self._trim_timer.timeout.connect(self._trim_memory)
        self._trim_timer.start()

        # 首屏稳定后再静默查一次新版本（放最后，别跟首屏请求抢带宽）
        QTimer.singleShot(6800, self._check_update_quietly)
        # 公共目录同步：别的客户端上架的应用，启动后悄悄拉一次，谁也不用点
        QTimer.singleShot(3600, self._sync_catalog_quietly)

    def _trim_memory(self) -> None:
        """空闲整理：缓存缩到下限 + 回收 Python 垃圾。"""
        try:
            from . import base as base_mod
            from .. import api as api_mod

            if len(base_mod._PIXMAP_CACHE) > 60:
                base_mod._PIXMAP_CACHE.shrink(60)
            imgs = getattr(api_mod, "_AVATAR_CACHE", None)
            if imgs is not None and hasattr(imgs, "shrink"):
                imgs.shrink(60)
            # 看不见的页面把卡片控件全部放掉：卡片池会按上一次搜索的条数留底，
            # 90 张卡实测占 86 MB，用户其实只在看发现页。
            from .page_store import RepoGrid

            for page in [self.store_page, *self._lazy_pages.values()]:
                if page is self.stack.currentWidget():
                    continue
                for grid in page.findChildren(RepoGrid):
                    grid.trim_pool(0)
            detail = self._lazy_pages.get("detail")
            if detail is not None and not detail.isVisible():
                detail.readme.release()
            memory.release_memory()
        except Exception:  # noqa: BLE001 - 整理失败不该影响主流程
            pass

    def _sync_catalog_quietly(self, force: bool = False, announce: bool = False) -> None:
        """静默同步公共目录（ghas-catalog）。失败不打扰用户，成功有新条目才轻提示。"""
        if not force and not getattr(ctx().settings, "remote_sync", True):
            return
        from .. import remote

        def work():
            return remote.fetch(force=force)

        def ok(state):
            added = 0
            try:
                added = ctx().catalog.apply_remote(state)
            except Exception:  # noqa: BLE001
                return
            if added:
                try:
                    self.store_page.set_local("")
                except Exception:  # noqa: BLE001
                    pass
                if announce:
                    self.toast.show_message(f"目录已同步，新增 {added} 个应用", "ok")
            elif announce:
                self.toast.show_message(
                    f"目录已是最新（{len(getattr(state, 'apps', []))} 个公共条目）", "info"
                )

        def fail(exc):
            if announce:
                self.toast.show_message(f"同步失败：{exc}", "warn")

        try:
            ctx().bg.submit(work, ok, fail)
        except Exception:  # noqa: BLE001
            pass

    def _check_update_quietly(self) -> None:
        """启动后的静默检查更新：没更新不打扰，出错也不提示。"""
        if not getattr(ctx().settings, "auto_check_update", True):
            return
        from .update_dialog import check_and_ask

        try:
            check_and_ask(self, ctx().api, silent=True)
        except Exception:  # noqa: BLE001 - 检查更新永远不该影响启动
            pass

    # ------------------------------------------------------------------ 构建
    def _build(self) -> None:
        shell = QWidget()
        layout = vbox(self.root, (0, 0, 0, 0), 0)
        layout.addWidget(shell)

        row = hbox(shell, (0, 0, 0, 0), 0)
        self.sidebar = Sidebar()
        row.addWidget(self.sidebar)

        right = vbox(spacing=0)
        self.titlebar = TitleBar()
        right.addWidget(self.titlebar)

        self.stack = QStackedWidget()
        self.store_page = StorePage()
        # 搜索 / 应用库 / 发布 / 详情四页首屏都看不见，改成第一次进入时才构造。
        # 四个页面各带几十到上百个控件（卡片、表格、表单），一次全建出来实测要多占
        # 六七十 MB 常驻内存 —— 而且用户一次会话里常常只看发现页。
        self._lazy_pages: dict[str, QWidget] = {}
        self._lazy_slots: dict[str, QWidget] = {}
        for key, factory in (("search", SearchPage), ("library", LibraryPage),
                             ("publish", PublishPage), ("detail", DetailPage)):
            slot = QWidget()
            self._lazy_slots[key] = slot
            self._lazy_factories = getattr(self, "_lazy_factories", {})
            self._lazy_factories[key] = factory
        # 设置页构造最重（外观/账号/线路/翻译四组卡片 + 十几个输入框，约 260 ms），
        # 首屏永远看不到它，先放个占位，第一次点「设置」再建。
        self.settings_page = None
        self._settings_slot = QWidget()
        self._skeleton_pages: set[int] = set()
        for page in (
            self.store_page,
            self._lazy_slots["search"],
            self._lazy_slots["library"],
            self._lazy_slots["publish"],
            self._settings_slot,
            self._lazy_slots["detail"],
        ):
            self.stack.addWidget(page)
        right.addWidget(self.stack, 1)
        row.addLayout(right, 1)

        self.toast = Toast(self)

        self._set_page_meta("store")
        # 启动时直接落在发现页，但没走过 _show_page，侧栏的「当前页」高亮就不会被设置。
        self.sidebar.set_active("store")

        self._palette: CommandPalette | None = None
        # Ctrl+K / ⌘K：命令面板（本地目录即时搜索 + owner/repo 直达）
        self._hotkey = QShortcut(QKeySequence("Ctrl+K"), self)
        self._hotkey.setContext(Qt.WindowShortcut)
        self._hotkey.activated.connect(self.open_palette)
        # Ctrl+F 顺带聚焦标题栏搜索框
        self._find = QShortcut(QKeySequence("Ctrl+F"), self)
        self._find.setContext(Qt.WindowShortcut)
        self._find.activated.connect(self.focus_search)

    def open_palette(self) -> None:
        if self._palette is None:
            self._palette = CommandPalette(self)
            self._palette.chosen_repo.connect(self.show_detail)
            self._palette.chosen_ref.connect(self.open_repo_by_name)
        self._palette.popup_centered()

    def focus_search(self) -> None:
        self.navigate("search")

    def _connect(self) -> None:
        self.sidebar.navigate.connect(self.navigate)
        self.titlebar.search_submitted.connect(self.run_search)
        self.titlebar.search_typed.connect(self._on_search_typed)
        self.titlebar.theme_toggled.connect(self.toggle_theme)
        self.titlebar.minimize_clicked.connect(self.minimize)
        self.titlebar.maximize_clicked.connect(self.toggle_maximize)
        self.titlebar.close_clicked.connect(self.close)

        self.store_page.open_repo.connect(self.show_detail)
        # 设置页可能还没建（懒加载），等它建好再连
        ctx().downloads.changed.connect(self.sidebar.update_status)
        ctx().store.add_listener(self.sidebar.update_status)

    # ------------------------------------------------------------------ 懒建页面
    def _ensure_page(self, key: str):
        """第一次用到某个页面时才构造它，并补上主题与信号。"""
        page = self._lazy_pages.get(key)
        if page is not None:
            return page
        factory = self._lazy_factories[key]
        slot = self._lazy_slots.pop(key, None)
        index = self._page_keys.index(key)
        if slot is not None:
            self.stack.removeWidget(slot)
            slot.deleteLater()
        page = factory()
        self.stack.insertWidget(index, page)
        self._lazy_pages[key] = page
        self._apply_theme_subtree(page)
        self._wire_page(key, page)
        return page

    def _wire_page(self, key: str, page) -> None:
        if key == "search":
            page.open_repo.connect(self.show_detail)
        elif key == "publish":
            page.open_repo.connect(self.show_detail)
        elif key == "library":
            page.open_detail.connect(self.open_repo_by_name)
        elif key == "detail":
            page.back_requested.connect(self.go_back)

    @property
    def search_page(self):
        return self._ensure_page("search")

    @property
    def library_page(self):
        return self._ensure_page("library")

    @property
    def publish_page(self):
        return self._ensure_page("publish")

    @property
    def detail_page(self):
        return self._ensure_page("detail")

    # ------------------------------------------------------------------ 路由
    def navigate(self, key: str) -> None:
        self._show_page(key, focus=True)

    def _show_page(self, key: str, focus: bool = True) -> None:
        if key not in self._page_keys:
            return
        if key == "settings":
            self._ensure_settings_page()
        elif key in self._lazy_factories:
            self._ensure_page(key)
        index = self._page_keys.index(key)
        if key == "search" and focus:
            self.titlebar.search.setFocus()
            self.titlebar.search.selectAll()
        self.stack.setCurrentIndex(index)
        self._set_page_meta(key)
        self.sidebar.set_active(key)
        page = self.stack.widget(index)
        if page in getattr(self, "_theme_pending", ()):
            self._theme_pending.discard(page)
            self._apply_theme_subtree(page)
        if hasattr(page, "on_shown"):
            page.on_shown()
        self._animate_page(page)

    # ---------------------------------------------------------------- 切页过渡
    def _animate_page(self, page: QWidget) -> None:
        """新页面 170 ms 淡入。

        结束后必须把 QGraphicsOpacityEffect 摘掉：挂着它整页每帧都要离屏重绘一次，
        滚动、换主题都会明显掉帧（这条踩过）。窗口动画开关一起管这个。
        """
        if not getattr(ctx().settings, "window_anim", True):
            return
        if not page.isVisible():
            return
        try:
            effect = QGraphicsOpacityEffect(page)
            effect.setOpacity(0.0)
            page.setGraphicsEffect(effect)
            anim = QPropertyAnimation(effect, b"opacity", self)
            anim.setDuration(170)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.finished.connect(lambda p=page: self._clear_fade(p))
            anim.start(QPropertyAnimation.DeleteWhenStopped)
            self._page_fade = anim
        except RuntimeError:
            pass

    @staticmethod
    def _clear_fade(page: QWidget) -> None:
        try:
            page.setGraphicsEffect(None)
        except RuntimeError:
            pass

    def _ensure_settings_page(self) -> None:
        """第一次进设置页时才构造（省掉首屏约 260 ms 的构建时间）。"""
        if self.settings_page is not None:
            return
        index = self._page_keys.index("settings")
        self.stack.removeWidget(self._settings_slot)
        self._settings_slot.deleteLater()
        self.settings_page = SettingsPage()
        self.settings_page.appearance_changed.connect(lambda: self.apply_theme())
        self.stack.insertWidget(index, self.settings_page)
        self.settings_page.apply_theme(self.palette_tokens)

    def _apply_theme_subtree(self, page: QWidget) -> None:
        """给一整页补上主题（首帧跳过、或刚懒加载出来的页面用）。"""
        palette = self.palette_tokens
        for widget in [page, *page.findChildren(QWidget)]:
            if hasattr(widget, "apply_theme"):
                try:
                    widget.apply_theme(palette)
                except Exception:  # noqa: BLE001 - 单个卡片出错不该拖垮整页
                    pass

    def _set_page_meta(self, key: str) -> None:
        meta = {
            "store": (i18n.t("nav.store"), i18n.t("page.store.sub")),
            "search": (i18n.t("nav.search"), i18n.t("page.search.sub")),
            "library": (i18n.t("nav.library"), i18n.t("page.library.sub")),
            "publish": (i18n.t("nav.publish"), i18n.t("page.publish.sub")),
            "settings": (i18n.t("nav.settings"), i18n.t("page.settings.sub")),
            "detail": ("应用详情", i18n.t("page.detail.sub")),
        }
        title, sub = meta.get(key, ("GitHub App Store", APP_TAGLINE))
        self.titlebar.set_page(title, sub)

    def retranslate(self) -> None:
        """切换界面语言后把骨架文案重刷一遍（不重建页面，所以不会闪）。"""
        try:
            for key, button in self.sidebar._buttons.items():
                button.setText(i18n.t(f"nav.{key}"))
            self.sidebar.status_title.setText(i18n.t("side.status"))
            self.sidebar.update_status()
            self.titlebar.search.setPlaceholderText(i18n.t("search.placeholder"))
            self.store_page.relabel()
            current = self._current_page_key() if hasattr(self, "_current_page_key") else "store"
            self._set_page_meta(current)
            i18n.apply(self)
        except Exception:  # noqa: BLE001 - 换语言失败不该影响使用
            pass

    def _current_page_key(self) -> str:
        page = self.stack.currentWidget() if hasattr(self, "stack") else None
        for key, widget in [("store", self.store_page)] + [
                (k, w) for k, w in self._lazy_pages.items() if k != "detail"]:
            if page is widget:
                return key
        return "store"

    def _on_search_typed(self, text: str) -> None:
        """边输入边在离线目录里过滤：不用等回车，也不用等网络。"""
        if not text:
            return
        if self.stack.currentWidget() is not self.search_page:
            self._show_page("search", focus=False)
        self.search_page.set_local(text)

    def run_search(self, text: str) -> None:
        self.navigate("search")
        self.search_page.set_query(text)

    def show_detail(self, repo: Repo) -> None:
        page = self.detail_page  # 触发懒建
        self.stack.setCurrentWidget(page)
        self._set_page_meta("detail")
        self.sidebar.set_active("")
        page.load(repo)

    def open_repo_by_name(self, full_name: str) -> None:
        self.toast.show_message(f"正在打开 {full_name}", "info", 1600)

        def ok(repo):
            self.show_detail(repo)

        def fail(exc):
            self.toast.show_message(f"打开失败：{exc}", "error")

        ctx().bg.submit(lambda: ctx().api.repo(full_name), ok, fail)

    def go_back(self) -> None:
        self.navigate("store")

    def _maybe_prompt_model(self) -> None:
        """首次启动时，如果内置翻译模型还没下载，问一次要不要现在下。

        只问一次（记在配置里）；缺 Python 依赖时不打扰，设置页里有明确提示。
        """
        settings = ctx().settings
        if settings.translate_provider != "nmt" or getattr(settings, "model_prompted", False):
            return
        # 离屏测试 / 无图形环境不弹（模态框会把自动化卡住）
        if os.environ.get("GHAS_NO_PROMPT") or QGuiApplication.platformName() == "offscreen":
            return
        # nmt.status() 会真的 import ctranslate2 / sentencepiece（300 ms 起步），
        # 放主线程就是启动后毫无征兆地卡一下，改到后台线程算，回来再弹。
        def probe() -> None:
            try:
                info = nmt.status()
            except Exception:  # noqa: BLE001 - 状态拿不到就别弹窗了
                return
            QTimer.singleShot(0, lambda: self._ask_model_download(info))

        threading.Thread(target=probe, name="model-probe", daemon=True).start()

    def _ask_model_download(self, info: dict) -> None:
        if info.get("ready") or not info.get("deps_ok"):
            return
        settings = ctx().settings
        if getattr(settings, "model_prompted", False):
            return
        settings.model_prompted = True
        settings.save()
        dialog = ConfirmDialog(
            self,
            "下载内置翻译模型？",
            f"把英文简介和 README 翻成中文靠一个本地小模型（{nmt.MODEL_TITLE}，"
            f"约 {nmt.MODEL_MB:.0f} MB）。它不在安装包里，需要单独下载一次，"
            "下完就永久离线、不联网、不要 Key。\n\n现在下载吗？（也可以稍后在「设置 → 翻译」里下）",
            ok_text="现在下载",
            cancel_text="以后再说",
        )
        if not dialog.exec():
            return
        self.navigate("settings")
        QTimer.singleShot(500, self._start_model_download_after_prompt)

    def _start_model_download_after_prompt(self) -> None:
        try:
            self.settings_page._start_model_download()
        except Exception as exc:  # noqa: BLE001 - 下载失败不能影响主界面
            self.toast.show_message(f"模型下载没启动起来：{exc}", "error", 4000)

    def _prewarm_settings(self) -> None:
        """空闲时预热设置页（构造约 260 ms，放在首屏之后做，用户看不到）。"""
        if self.settings_page is not None:
            return
        try:
            self._ensure_settings_page()
        except Exception:  # noqa: BLE001 - 预热失败不影响使用
            pass

    def _check_arrivals(self) -> None:
        try:
            self.store_page.refresh_arrivals()
        except RuntimeError:
            pass

    # ------------------------------------------------------------------ 主题
    def toggle_theme(self) -> None:
        settings = ctx().settings
        settings.theme = "light" if settings.theme == "dark" else "dark"
        ctx().apply_settings(settings)
        self.apply_theme()

    def apply_theme(self, initial: bool = False) -> None:
        settings = ctx().settings
        self.palette_tokens = make_palette(settings.theme, settings.accent)
        palette = self.palette_tokens
        if not initial:
            # 换肤要重刷整棵控件树的 QSS（1000+ 控件，实测 300~400 ms）。
            # 与其让界面「点下去没反应半秒」，不如盖一张当前画面快照 + 一行字，
            # 换完再淡出 —— 用户看到的是「正在切换」，不是「卡住了」。
            self._show_theme_veil(palette)

        windows = [w for w in QApplication.topLevelWidgets() if w.isVisible()]
        for window in windows:
            window.setUpdatesEnabled(False)

        # 首帧只给当前可见页上色：一次性给 5 个页面（含 1000+ 子控件）刷图标是启动慢的大头，
        # 其它页记下来，等真正切过去再补（_apply_theme_subtree）。
        self._theme_initial = bool(initial)
        self._theme_skip: tuple = ()
        self._theme_pending: set = set()
        if initial:
            current = self.stack.currentWidget()
            hidden_pages = []
            for i in range(self.stack.count()):
                page = self.stack.widget(i)
                if page is not None and page is not current:
                    hidden_pages.append(page)
            self._theme_skip = tuple(hidden_pages)
            self._theme_pending = set(hidden_pages)

        # 换肤这三五十毫秒里别让轮播 tick 插队抢重绘
        carousel = getattr(self.store_page, "carousel", None)
        if carousel is not None:
            try:
                carousel._timer.stop()
            except Exception:  # noqa: BLE001
                pass
        QApplication.instance().setStyleSheet(build_qss(palette))
        icons.clear_cache()

        QTimer.singleShot(0, lambda: self._theme_stage_body(palette, windows))

    # 换肤时每帧最多处理这么多控件：一次遍历上千个控件要 100 ms 以上，
    # 界面冻结期间用户看到的就是「点了切深浅，停半秒才变」。
    THEME_CHUNK = 80

    def _theme_stage_body(self, palette: dict, windows: list) -> None:
        settings = ctx().settings
        mode = settings.theme
        self.titlebar.refresh_icons(palette, mode)
        self.sidebar.refresh_icons(palette["dim"])
        accent = ACCENTS.get(settings.accent, ACCENTS["green"])[mode]
        self.sidebar.logo.set_colors(accent[0], accent[1])

        skip = self._theme_skip
        queue: list[QWidget] = []
        # 先把要跳过的页面里的控件 id 铺成集合：以前对每个控件都跑一遍 isAncestorOf，
        # 1000+ 控件 × 4 个隐藏页 = 几千次树遍历，换肤就「卡一下」。
        skip_ids: set[int] = set()
        for root in skip:
            skip_ids.add(id(root))
            for child in root.findChildren(QWidget):
                skip_ids.add(id(child))
        for widget in self.findChildren(QWidget):
            if not hasattr(widget, "apply_theme"):
                continue
            if skip_ids and id(widget) in skip_ids:
                continue
            queue.append(widget)
        self._theme_queue = queue
        self._theme_palette = palette
        self._theme_pump(windows)

    def _theme_pump(self, windows: list) -> None:
        queue: list[QWidget] = getattr(self, "_theme_queue", [])
        palette = getattr(self, "_theme_palette", {})
        batch = queue[: self.THEME_CHUNK]
        del queue[: self.THEME_CHUNK]
        for widget in batch:
            try:
                widget.apply_theme(palette)
            except Exception:  # noqa: BLE001
                pass
        if queue:
            QTimer.singleShot(0, lambda: self._theme_pump(windows))
        else:
            self._theme_stage_tail(windows)

    # ------------------------------------------------------- 换肤过渡遮罩
    def _show_theme_veil(self, palette: dict) -> None:
        try:
            shot = self.grab()
        except Exception:  # noqa: BLE001
            return
        painter = QPainter(shot)
        painter.fillRect(shot.rect(), QColor(0, 0, 0, 40))
        painter.setPen(QColor(palette.get("text", "#FFFFFF")))
        font = painter.font()
        font.setPointSize(11)
        painter.setFont(font)
        painter.drawText(shot.rect(), Qt.AlignmentFlag.AlignCenter, "正在切换主题…")
        painter.end()

        veil = getattr(self, "_veil", None)
        if veil is None:
            veil = QLabel(self)
            veil.setObjectName("themeVeil")
            veil.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self._veil = veil
        veil.setPixmap(shot)
        veil.setGeometry(self.rect())
        veil.show()
        veil.raise_()

    def _fade_theme_veil(self) -> None:
        veil = getattr(self, "_veil", None)
        if veil is None or not veil.isVisible():
            return
        effect = QGraphicsOpacityEffect(veil)
        veil.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(170)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(veil.hide)
        # 引用要留住，否则动画对象被回收，遮罩会一直盖着
        self._veil_anim = anim
        anim.start()

    def _theme_stage_tail(self, windows: list) -> None:
        carousel = getattr(self.store_page, "carousel", None)
        if carousel is not None:
            try:
                carousel._timer.start()
            except Exception:  # noqa: BLE001
                pass
        for window in windows:
            window.setUpdatesEnabled(True)
            window.update()
        self.update()
        self._fade_theme_veil()
        if getattr(self, "_theme_initial", False):
            return  # 首帧的 QSS 已经 setStyleSheet 过一次，不需要再整树 polish
        try:
            self.root.style().unpolish(self.root)
            self.root.style().polish(self.root)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ 其他
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "toast"):
            self.toast._reposition()

    def closeEvent(self, event) -> None:  # noqa: N802
        jobs = ctx().downloads.active_jobs()
        if jobs:
            dialog = ConfirmDialog(
                self,
                "还有下载没完成",
                f"当前有 {len(jobs)} 个任务在队列里，退出会中断它们（已下载的部分会保留，下次可续传）。",
                ok_text="退出",
                danger=True,
            )
            dialog.center_on(self)
            if not dialog.exec():
                event.ignore()
                return
            ctx().downloads.clear_finished()
        ctx().settings.save()
        event.accept()
