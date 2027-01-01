"""发现页与搜索页。

发现页的数据全部来自内置目录（ghas/data/catalog.json，1000 个应用），
本地筛选 / 排序 / 分页，不发请求；只有进入详情页才访问 GitHub。
"""

from __future__ import annotations

import time

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QWidget

from .. import icons
from ..api import ApiError, RateLimited, Repo
from .. import i18n
from ..constants import (
    CATEGORIES,
    CATEGORY_MAP,
    FEATURED_REPOS,
    POPULAR_QUERY,
    SORTS,
    featured_query,
)
from ..context import ctx
from ..theme import make_palette
from .base import Pill, ResponsiveGrid, hbox, label, vbox
from .cards import RepoCard, SkeletonCard
from .carousel import HeroCarousel
from .flow import FlowLayout
from .parts import DropdownButton, EmptyState, ScrollPage, SectionHeader

MAX_PAGES = 5
NEW_LIMIT = 4


_EXCLUDE = "-topic:awesome -topic:awesome-list"


def _build_query(category: str) -> str:
    if category == "all":
        return featured_query()
    base = CATEGORY_MAP.get(category, ("", "", ""))[1] or POPULAR_QUERY
    if category == "edu":
        return f"{base} archived:false"
    return f"{base} archived:false {_EXCLUDE}"


LOCAL_LIMIT = 48  # 本地即时搜索最多显示这么多
FILL_BATCH = 8   # 网格每批塞几张卡


class RepoGrid(QWidget):
    """卡片网格 + 骨架屏 + 空状态 + 加载更多。"""

    open_repo = Signal(object)
    request_more = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        root = vbox(self, (0, 0, 0, 0), 0)
        self.grid = ResponsiveGrid(320, 14, 4, self)
        root.addWidget(self.grid)

        self.empty = EmptyState("search", "没有找到应用", "换个关键词、分类或排序方式试试", "重新加载")
        self.empty.hide()
        root.addWidget(self.empty)

        self.more_wrap = QWidget()
        row = hbox(self.more_wrap, (0, 16, 0, 0), 8)
        row.addStretch(1)
        self.more_btn = QPushButton("加载更多")
        self.more_btn.setObjectName("ghostBtn")
        self.more_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more_btn.clicked.connect(self.request_more.emit)
        row.addWidget(self.more_btn)
        row.addStretch(1)
        self.more_wrap.hide()
        root.addWidget(self.more_wrap)

        self._skeletons: list[SkeletonCard] = []
        # 卡片池 + 当前数据：搜索/切分类时不销毁控件，只 bind() 换内容
        self._pool: list[RepoCard] = []
        self._data: list[Repo] = []
        self._visible: list[RepoCard] = []
        self._fill_token = 0

    # ------------------------------------------------------------------
    def show_skeleton(self, count: int = 6) -> None:
        self._fill_token += 1
        self._data = []
        self._visible = []
        self.grid.set_items_keep([])
        self._skeletons = []
        for _ in range(count):
            card = SkeletonCard()
            self._skeletons.append(card)
        self.grid.set_items_keep(list(self._skeletons))
        self.empty.hide()
        self.more_wrap.hide()

    def clear(self) -> None:
        self._fill_token += 1
        self._data = []
        self._visible = []
        self._skeletons = []
        self.grid.set_items_keep([])

    def set_repos(self, repos: list[Repo], append: bool = False, has_more: bool = False) -> None:
        """把结果换成卡片：控件全部复用，分批 bind（每批 8 张）让首屏先出来。

        以前每次搜索都销毁再新建 40 多张卡，Windows 上一次要 150 ms 以上，敲字就是一顿一顿的。
        """
        if append:
            self._data = self._data + list(repos)
        else:
            self._data = list(repos)
        self._skeletons = []

        total = len(self._data)
        # 新结果比上次少就把多余卡片放掉，池子不会一路涨到最大那次搜索的规模
        if len(self._pool) > total + FILL_BATCH:
            self.trim_pool(total + FILL_BATCH)
        while len(self._pool) < total:  # 池子不够才新建（第一次搜索会建，之后永远不再建）
            card = RepoCard()
            card.clicked.connect(self.open_repo.emit)
            card.action.connect(self.open_repo.emit)
            self._pool.append(card)

        self._fill_token += 1
        token = self._fill_token
        visible: list[RepoCard] = []
        next_index = 0

        def add_batch() -> None:
            nonlocal next_index
            if token != self._fill_token:
                return  # 期间又搜了一次，这批作废
            stop = min(next_index + FILL_BATCH, total)
            for index in range(next_index, stop):
                card = self._pool[index]
                card.bind(self._data[index])
                card.show()
                visible.append(card)
            if stop and stop >= next_index:
                self.grid.set_items_keep(list(visible))
            if stop < total:
                next_index = stop
                QTimer.singleShot(0, add_batch)
            else:
                self.more_wrap.setVisible(has_more)

        self._visible = visible
        add_batch()

    def trim_pool(self, keep: int = 0) -> int:
        """把闲置的卡片控件销毁掉，只留 keep 张。

        卡片池以前是「只增不减」：搜过大词之后那 48 张卡就一直躺在内存里，
        即使你已经回到发现页（实测 90 张卡约 86 MB）。空闲整理时对看不见的页面
        调一次，下次要用再按需重建。
        """
        keep = max(0, keep)
        dropped = 0
        while len(self._pool) > keep:
            card = self._pool.pop()
            dropped += 1
            try:
                card.hide()
                card.setParent(None)
                card.deleteLater()
            except RuntimeError:  # 已经被 Qt 销毁
                pass
        if dropped:
            self._fill_token += 1
            alive = [card for card in self._visible if card in self._pool]
            self._visible = alive
            self.grid.set_items_keep(alive)
            if len(self._data) > len(self._pool):
                self._data = self._data[: len(self._pool)]
        return dropped

    def show_empty(self, title: str, desc: str, icon: str = "search", retry=None) -> None:
        self._fill_token += 1
        self._data = []
        self._visible = []
        self._skeletons = []
        self.grid.set_items_keep([])
        self.more_wrap.hide()
        self.empty.set_text(title, desc)
        self.empty.set_icon(icon, make_palette(ctx().settings.theme, ctx().settings.accent).get("muted", "#8B949E"))
        if retry is not None:
            try:
                self.empty.action_clicked.disconnect()
            except (RuntimeError, TypeError):
                pass
            self.empty.action_clicked.connect(retry)
            if self.empty.action:
                self.empty.action.show()
        elif self.empty.action:
            self.empty.action.hide()
        self.empty.show()

    def refresh_states(self) -> None:
        for card in self._visible:
            card.refresh_state()

    def cards(self) -> list[RepoCard]:
        return list(self._visible)

    def apply_theme(self, palette: dict) -> None:
        self.empty.apply_theme(palette)


class LocalBrowser:
    """对目录里的列表做本地分页（零请求）。"""

    def __init__(self, grid: RepoGrid):
        self.grid = grid
        self.pool: list[Repo] = []
        self.shown = 0

    @property
    def total(self) -> int:
        return len(self.pool)

    @property
    def has_more(self) -> bool:
        return self.shown < len(self.pool)

    def set_pool(self, repos: list[Repo]) -> None:
        self.pool = repos
        self.shown = 0
        self.grid.clear()
        if not repos:
            self.grid.show_empty("这一类暂时没有应用", "换一个分类看看，或去搜索页搜 GitHub 全站", "search")
            return
        self.more()

    def more(self) -> None:
        size = max(6, int(ctx().settings.page_size))
        chunk = self.pool[self.shown : self.shown + size]
        if not chunk:
            return
        append = self.shown > 0
        self.shown += len(chunk)
        self.grid.set_repos(chunk, append=append, has_more=self.has_more)


class _Browser:
    """GitHub 搜索 + 分页（搜索页用）。"""

    def __init__(self, grid: RepoGrid):
        self.grid = grid
        self.page = 1
        self.total = 0
        self.repos: list[Repo] = []
        self.token = 0
        self.query = ""
        self.sort = "stars"
        self.ordering: list[str] | None = None
        self.busy = False

    def reset(self) -> None:
        self.page = 1
        self.repos = []
        self.total = 0

    def fetch(self, on_done=None, on_fail=None) -> None:
        if not self.query:
            self.grid.show_empty("输入点什么吧", "搜索 GitHub 上的开源应用，支持 stars:>1000 等高级语法", "search")
            return
        self.token += 1
        token = self.token
        page = self.page
        query = self.query
        sort = self.sort
        per_page = ctx().settings.page_size
        self.busy = True
        if page == 1:
            self.grid.show_skeleton(6)

        def work():
            return ctx().api.search(query, sort, per_page, page)

        def ok(result):
            if token != self.token:
                return
            self.busy = False
            repos, total = result
            if self.ordering:
                rank = {name.lower(): i for i, name in enumerate(self.ordering)}
                repos = sorted(repos, key=lambda r: rank.get(r.full_name.lower(), 999))
            self.total = total
            append = page > 1
            if append:
                self.repos.extend(repos)
            else:
                self.repos = repos
            has_more = len(self.repos) < total and page < MAX_PAGES and bool(repos)
            if not self.repos:
                self.grid.show_empty("没有找到应用", "换个关键词、分类或排序方式试试", "search", retry=self.reload)
            else:
                self.grid.set_repos(repos, append=append, has_more=has_more)
            if on_done:
                on_done(self.repos, total)

        def fail(exc):
            if token != self.token:
                return
            self.busy = False
            if on_fail is not None:
                on_fail(exc)
                return
            self.grid.show_empty(*_error_text(exc), icon="alert", retry=self.reload)

        ctx().bg.submit(work, ok, fail)

    def reload(self, on_done=None, on_fail=None) -> None:
        self.reset()
        self.fetch(on_done, on_fail)

    def load_more(self) -> None:
        if self.busy:
            return
        self.page += 1
        self.fetch()


def _error_text(exc: BaseException) -> tuple[str, str]:
    if isinstance(exc, RateLimited):
        remain = max(0, int((exc.reset_at - time.time()) / 60))
        hint = f"GitHub 匿名访问额度用完了，约 {remain} 分钟后恢复。在「设置」里填入 Personal Access Token 可提升到 5000 次/小时。"
        return "API 次数已用尽", hint
    if isinstance(exc, ApiError):
        if exc.kind == "network":
            return "网络不通", "检查网络，或在「设置 → 账号与网络」里把接口线路切成「国内中转」。"
        return "请求失败", exc.message
    return "出错了", str(exc)


class StorePage(ScrollPage):
    open_repo = Signal(object)
    category_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(margins=(28, 16, 24, 30), spacing=0, parent=parent)
        self._category = "all"
        self._sort = "stars"
        self._chips: dict[str, QPushButton] = {}
        self._state_timer = QTimer(self)
        self._state_timer.setSingleShot(True)
        self._state_timer.setInterval(400)
        self._state_timer.timeout.connect(self._refresh_states)

        self._build()
        ctx().downloads.changed.connect(self._schedule_state_refresh)
        self.scroll.verticalScrollBar().valueChanged.connect(self._on_scroll)
        self.reload()

    # ------------------------------------------------------------------ UI
    def _build(self) -> None:
        self.content.addWidget(self._build_hero())
        self.content.addSpacing(14)

        # 首屏广告位：像微软应用商店那样自动往前滑
        self.carousel = HeroCarousel()
        self.carousel.open_repo.connect(self._open_by_name)
        self.content.addWidget(self.carousel)
        self.content.addSpacing(18)

        self.chips_host = QWidget()
        self.chip_layout = FlowLayout(self.chips_host, 0, 8)
        for key, text, _query, icon_name in CATEGORIES:
            chip = QPushButton(i18n.t(f"cat.{key}"))
            chip.setObjectName("chip")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setProperty("category", key)
            chip.setProperty("i18n", f"cat.{key}")
            chip.clicked.connect(lambda _checked=False, k=key: self.set_category(k))
            self._chips[key] = chip
            self.chip_layout.addWidget(chip)
        self.content.addWidget(self.chips_host)
        self.content.addSpacing(22)

        # --- 编辑精选
        # --- 刚刚上新
        self.new_header = SectionHeader(i18n.t("sec.fresh"), i18n.t("sec.fresh.sub"))
        self.new_grid = RepoGrid()
        self.new_grid.open_repo.connect(self.open_repo.emit)
        self.content.addWidget(self.new_header)
        self.content.addSpacing(12)
        self.content.addWidget(self.new_grid)
        self.content.addSpacing(26)

        self.featured_header = SectionHeader(i18n.t("sec.featured"), i18n.t("sec.featured.sub"))
        self.featured_grid = RepoGrid()
        self.featured_grid.open_repo.connect(self.open_repo.emit)
        self.content.addWidget(self.featured_header)
        self.content.addSpacing(12)
        self.content.addWidget(self.featured_grid)
        self.content.addSpacing(26)

        # --- 全部应用
        self.all_header = SectionHeader(i18n.t("sec.all"), "")
        self.sort_button = DropdownButton(SORTS, self._sort)
        self.sort_button.changed.connect(self._on_sort)
        self.refresh_button = QPushButton(i18n.t("btn.refresh"))
        self.refresh_button.setObjectName("ghostBtn")
        self.refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_button.setFixedHeight(32)
        self.refresh_button.clicked.connect(self.reload)
        self.all_header.add_right(self.sort_button)
        self.all_header.add_right(self.refresh_button)
        self.content.addWidget(self.all_header)
        self.content.addSpacing(12)

        self.grid = RepoGrid()
        self.grid.open_repo.connect(self.open_repo.emit)
        self.browser = LocalBrowser(self.grid)
        self.browser.on_recheck = lambda: self._on_scroll(self.scroll.verticalScrollBar().value())
        self.grid.request_more.connect(self.browser.more)
        self.content.addWidget(self.grid)
        self.content.addStretch(1)

        self._update_chips()

    def _build_hero(self) -> QFrame:
        hero = QFrame()
        hero.setObjectName("hero")
        hero.setFixedHeight(152)
        row = hbox(hero, (28, 22, 26, 22), 20)

        left = vbox(spacing=8)
        total = ctx().catalog.count
        badge = Pill(i18n.t("hero.badge").format(total=f"{total:,}"))
        badge.setParent(hero)
        self._hero_badge = badge
        holder = hbox(spacing=8)
        holder.addWidget(badge)
        holder.addStretch(1)
        left.addLayout(holder)

        title = label(i18n.t("hero.title"), "heroTitle")
        self._hero_title = title
        left.addWidget(title)
        sub = label(
            i18n.t("hero.sub"),
            "heroSub",
        )
        sub.setWordWrap(True)
        sub.setMaximumWidth(660)
        self._hero_sub = sub
        left.addWidget(sub)
        left.addStretch(1)
        row.addLayout(left, 1)

        right = vbox(spacing=2)
        right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.hero_count = label("0", "statValue")
        self.hero_count.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.hero_count.setStyleSheet("font-size: 26px; font-weight: 800;")
        caption = label(i18n.t("hero.installed.unit"), "statLabel")
        self._hero_caption = caption
        caption.setAlignment(Qt.AlignmentFlag.AlignRight)
        icon_label = QLabel()
        icon_label.setPixmap(icons.pixmap("package", "#4C8DFF", 26))
        icon_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        right.addWidget(icon_label)
        right.addWidget(self.hero_count)
        right.addWidget(caption)
        row.addLayout(right, 0)

        return hero

    # ------------------------------------------------------------------ 逻辑
    def _on_scroll(self, value: int) -> None:
        bar = self.scroll.verticalScrollBar()
        if bar.maximum() - value < 420 and self.browser.has_more:
            self.browser.more()
            self._fill_count()

    def _fill_count(self) -> None:
        if self._category == "all":
            self.all_header.set_sub(
                f"共 {ctx().catalog.count:,} 个 · 已显示 {self.browser.shown}"
            )

    def _update_chips(self) -> None:
        for key, chip in self._chips.items():
            chip.setProperty("active", "true" if key == self._category else "false")
            chip.style().unpolish(chip)
            chip.style().polish(chip)

    def _relayout_chips(self) -> None:
        for chip in self._chips.values():
            chip.adjustSize()
            chip.updateGeometry()
        self.chip_layout.setGeometry(self.chips_host.rect())
        self.chips_host.updateGeometry()

    def relabel(self) -> None:
        """换界面语言后重刷分类 chip 与区块标题（不重建卡片，所以不下线数据）。"""
        for key, chip in self._chips.items():
            chip.setText(i18n.t(f"cat.{key}"))
        self.new_header.set_title(i18n.t("sec.fresh"))
        self.new_header.set_sub(i18n.t("sec.fresh.sub"))
        self.featured_header.set_title(i18n.t("sec.featured"))
        self.featured_header.set_sub(i18n.t("sec.featured.sub"))
        self.all_header.set_title(i18n.t("sec.all"))
        self.refresh_button.setText(i18n.t("btn.refresh"))
        self._hero_title.setText(i18n.t("hero.title"))
        self._hero_sub.setText(i18n.t("hero.sub"))
        self._hero_badge.setText(i18n.t("hero.badge").format(total=f"{ctx().catalog.count:,}"))
        self._hero_caption.setText(i18n.t("hero.installed.unit"))
        for slide in getattr(self.carousel, "_slides", []):
            slide.go.setText(i18n.t("btn.look"))
        # 换了语言 chip 宽窄会变（中文两字 ↔ 英文 "Developer"），FlowLayout 只在
        # setGeometry 时重排，所以这里手动把它重排一次，否则文字会被裁掉边。
        # 页面此刻可能还没显示完（rect 还是旧的），推迟到下一轮事件循环再排一次。
        QTimer.singleShot(0, self._relayout_chips)

    def set_category(self, key: str) -> None:
        if key == self._category:
            return
        self._category = key
        self._update_chips()
        self.category_changed.emit(key)
        self._apply_category(smooth=True)

    def _on_sort(self, sort: str) -> None:
        self._sort = sort
        self._apply_category()

    def _apply_category(self, smooth: bool = False) -> None:
        catalog = ctx().catalog
        is_all = self._category == "all"
        self.featured_header.setVisible(is_all)
        self.featured_grid.setVisible(is_all)
        self.new_header.setVisible(is_all)
        self.new_grid.setVisible(is_all)
        self.sort_button.setVisible(is_all)

        pool = catalog.query(self._category, self._sort)
        name = next((t for k, t, _q, _i in CATEGORIES if k == self._category), "应用")
        if is_all:
            self.all_header.set_title("全部应用")
            self.all_header.set_sub(f"共 {catalog.count:,} 个 · 按点击「加载更多」或往下滚动继续")
        else:
            self.all_header.set_title(name)
            self.all_header.set_sub(f"共 {len(pool):,} 个应用")
        self.browser.set_pool(pool)
        self._fill_count()
        if smooth:
            self.scroll_to_top()

    def _open_by_name(self, full_name: str) -> None:
        """轮播点了去看某个应用：目录里查得到就直接开详情。"""
        repo = None
        try:
            repo = ctx().catalog.get(full_name)
        except Exception:  # noqa: BLE001
            repo = None
        if repo is not None:
            self.open_repo.emit(repo)

    def reload(self) -> None:
        ctx().catalog.load()
        self._fill_featured()
        self._fill_new()
        self._apply_category()
        self._refresh_states()

    # ------------------------------------------------------------------
    def _fill_featured(self) -> None:
        catalog = ctx().catalog
        repos = catalog.featured()
        missing = catalog.featured_missing()
        if missing:
            # 目录里没带的一律实时补上，保证精选永远是完整的
            def work():
                out = []
                for name in missing[:16]:
                    try:
                        out.append(ctx().api.repo(name))
                    except ApiError:
                        continue
                return out

            def ok(extra):
                merged = repos + [r for r in extra if r.full_name not in {x.full_name for x in repos}]
                order = {n.lower(): i for i, n in enumerate(FEATURED_REPOS)}
                merged.sort(key=lambda r: order.get(r.full_name.lower(), 99))
                self.featured_grid.set_repos(merged)
                self.featured_header.set_sub(f"挑出来的 {len(merged)} 个，每个都能下到官方安装包")

            ctx().bg.submit(work, ok, lambda _e: None)
        if repos:
            order = {n.lower(): i for i, n in enumerate(FEATURED_REPOS)}
            repos = sorted(repos, key=lambda r: order.get(r.full_name.lower(), 99))
            self.featured_grid.set_repos(repos)
            self.featured_header.set_sub(f"挑出来的 {len(repos)} 个，每个都能下到官方安装包")

    def _fill_new(self) -> None:
        arrivals = ctx().arrivals
        items = arrivals.recent(NEW_LIMIT)
        if not items:
            self.new_header.set_sub("下个 15 小时周期会补上新的应用")
            self.new_grid.clear()
            return
        repos = [repo for repo, _at in items]
        self.new_grid.set_repos(repos)
        latest = items[0][1][:10] if items and items[0][1] else ""
        left = int(arrivals.pending() // 60) if arrivals.pending() else 0
        if left >= 3600:
            left_txt = f"{int(left // 3600)} 小时 {int(left % 3600 // 60)} 分"
        elif left:
            left_txt = f"{left} 分钟"
        else:
            left_txt = ""
        hint = f"共 {len(items)} 个新面孔 · 距下一批还有 {left_txt}" if left_txt else "刚上架"
        if latest:
            hint = f"最近一批 {latest} · {hint}"
        self.new_header.set_sub(hint)

    def refresh_arrivals(self) -> None:
        if ctx().arrivals.tick():
            self._fill_new()
            self._refresh_states()

    # ------------------------------------------------------------------
    def _schedule_state_refresh(self) -> None:
        self._state_timer.start()

    def _refresh_states(self) -> None:
        for grid in (self.grid, self.featured_grid, self.new_grid):
            grid.refresh_states()
        installed = len(ctx().store.apps)
        self.hero_count.setText(str(installed))

    def on_shown(self) -> None:
        self._refresh_states()
        self._fill_new()

    def apply_theme(self, palette: dict) -> None:
        for grid in (self.grid, self.featured_grid, self.new_grid):
            grid.apply_theme(palette)


class SearchPage(ScrollPage):
    open_repo = Signal(object)

    def __init__(self, parent=None):
        super().__init__(margins=(28, 16, 24, 30), spacing=0, parent=parent)
        self.grid = RepoGrid()
        self.browser = _Browser(self.grid)
        self.grid.open_repo.connect(self.open_repo.emit)
        self.grid.request_more.connect(self.browser.load_more)

        self.header = SectionHeader("搜索结果", "")
        self.content.addWidget(self.header)
        self.content.addSpacing(12)
        self.content.addWidget(self.grid)
        self.content.addStretch(1)
        self._shown_query = ""

    def set_query(self, query: str, sort: str = "stars") -> None:
        """回车搜索：先拿本地离线目录顶上，在线结果回来再替换。"""
        query = (query or "").strip()
        self._shown_query = query
        if not query:
            self.header.set_sub("支持 stars:>1000、topic:rust 这类 GitHub 语法")
            return
        self.set_local(query, sort=sort)
        self.browser.sort = sort
        self.browser.query = query
        self.browser.reload(self._on_loaded, self._on_failed)

    def set_local(self, query: str, sort: str = "stars") -> None:
        """离线目录里即时过一遍：敲字就有结果，不等网络。"""
        query = (query or "").strip()
        if not query:
            return
        if query == getattr(self, "_local_query", "") and sort == getattr(self, "_local_sort", ""):
            return  # 同一个词反复触发（光标移动、输入法组字）不必重算
        self._local_query, self._local_sort = query, sort
        self._shown_query = query
        try:
            local = ctx().catalog.query(sort=sort, text=query, limit=LOCAL_LIMIT)
        except Exception:  # noqa: BLE001 - 目录没加载好就等在线结果
            local = []
        if not local:
            return
        self.grid.set_repos(local, has_more=False)
        self.header.set_title(f"「{query}」")
        self.header.set_sub(f"离线目录命中 {len(local)} 个 · 正在向 GitHub 搜索更多…")

    def _on_loaded(self, repos, total) -> None:
        if not self._shown_query:
            return
        self.header.set_title(f"「{self._shown_query}」的搜索结果")
        self.header.set_sub(f"共 {total:,} 个结果 · 已展示 {len(repos)}")

    def _on_failed(self, exc) -> None:
        """在线搜索失败：别让用户对着空页面，退回离线目录结果。"""
        query = self._shown_query
        try:
            local = ctx().catalog.query(text=query, limit=LOCAL_LIMIT)
        except Exception:  # noqa: BLE001
            local = []
        if local:
            self.grid.set_repos(local, has_more=False)
            self.header.set_title(f"「{query}」的本地结果")
            self.header.set_sub(f"连不上 GitHub（{_error_text(exc)[0]}）· 先看离线目录里的 {len(local)} 个")
        else:
            self.grid.show_empty(*_error_text(exc), icon="alert", retry=lambda: self.set_query(query))

    def apply_theme(self, palette: dict) -> None:
        self.grid.apply_theme(palette)
