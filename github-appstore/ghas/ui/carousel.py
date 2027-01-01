"""发现页顶部的图片轮播位：像微软应用商店首屏那样自己往前滑。

1.2.2 起：
- 广告位扩到 10 条，**每天换一批**（按日期当随机种子，当天内保持稳定，隔天自动变）；
- 有图的 4 条照旧铺图，其余条目自己画渐变海报 + 大号图标，扩到 10 条也不用堆图片资源；
- 性能上只做两件事：缩放结果按尺寸缓存（不再每帧 SmoothTransformation 全图缩放），
  控件一次建好只挪轨道位置，不新建/销毁、不挂 QGraphicsOpacityEffect。
"""

from __future__ import annotations

import hashlib
import random
from datetime import date
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QLabel, QPushButton, QWidget

from .. import i18n, icons

BANNER_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "banners"

# 每天必上的 4 条（有真图）：(图片, 角标, 标题, 副标题, 关联仓库)
PICTURED: list[tuple[str, str, str, str, str]] = [
    ("transfer.jpg", "本地直连 · 不经过服务器",
     "换个方式传文件：局域网里点一下就到",
     "LocalSend —— 跨平台、开源、不注册、不限速",
     "localsend/localsend"),
    ("record.jpg", "录屏 · 直播 · 推流",
     "想录什么就录什么，还不用买授权",
     "OBS Studio —— 全世界都在用的开源直播工具",
     "obsproject/obs-studio"),
    ("code.jpg", "写代码 · 做笔记 · 画流程图",
     "轻量一点的编辑器，也很好用",
     "MarkText —— 干净好用的 Markdown 写作工具",
     "marktext/marktext"),
    ("ai.jpg", "本地推理 · 数据不出门",
     "把资料整理交给机器，隐私还在自己手里",
     "AppFlowy —— 开源的知识库与项目管理",
     "AppFlowy-IO/AppFlowy"),
]

# 每天从中抽 6 条（纯文案，海报程序化生成）：(角标, 标题, 副标题, 关联仓库)
TEXT_POOL: list[tuple[str, str, str, str]] = [
    ("远程桌面 · 自建中继", "在外面也能连回自己的电脑",
     "RustDesk —— 开源自建，不按分钟收费", "rustdesk/rustdesk"),
    ("剪贴板 · 有记忆", "复制过的东西再也不会找不回来",
     "CopyQ —— 老牌剪贴板管理器，能搜能分类", "hluk/CopyQ"),
    ("截图 · 标注", "截完直接画框、打码、发出去",
     "Flameshot —— 国产团队做的开源截图工具", "flameshot-org/flameshot"),
    ("笔记 · 全平台同步", "Markdown 写笔记，端到端加密",
     "Joplin —— 印象笔记的开源替代", "laurent22/joplin"),
    ("下载 · 协议齐全", "BT、磁力、HTTP 一把抓",
     "qBittorrent —— 干干净净没有广告", "qbittorrent/qBittorrent"),
    ("效率 · 系统增强", "十几样小工具，用一次就回不去",
     "PowerToys —— 微软自己开源的系统增强包", "microsoft/PowerToys"),
    ("播放器 · 什么都能放", "冷门编码、外挂字幕、硬件解码",
     "mpv —— 折腾党公认的最强调度器", "mpv-player/mpv"),
    ("流程图 · 本地画", "不用登录也能画架构图",
     "drawio-desktop —— 离线版 Diagrams", "jgraph/drawio-desktop"),
    ("记忆 · 间隔重复", "背单词背考点，算法替你安排复习",
     "Anki —— 全球学生在用的记忆卡片", "ankitects/anki"),
    ("文件管理 · 像浏览器", "多标签、双栏、拖拽整理",
     "Files —— 微软开源的资源管理器", "files-community/Files"),
    ("密码 · 本地加密", "自己保管钥匙，不上云也能同步",
     "KeePassXC —— 开源密码库", "keepassxreboot/keepassxc"),
    ("终端 · 好看好用", "分屏、主题、SSH 一站搞定",
     "Windows Terminal —— 微软官方终端", "microsoft/terminal"),
    ("看图 · 打开就开", "打开快、能批量转格式",
     "ImageGlass —— 轻量看图工具", "d2phap/ImageGlass"),
    ("压缩 · 7z 全能", "解压压缩、校验、分卷都行",
     "7-Zip —— 装完就不用管了", "ip7z/7zip"),
    ("写作 · 专注模式", "一个窗口只留你正在写的那段",
     "MarkText —— 专注写作的 Markdown 编辑器", "marktext/marktext"),
    ("编辑器 · 秒开", "打开就是秒开，插件按需装",
     "Notepad++ —— 老牌文本编辑器", "notepad-plus-plus/notepad-plus-plus"),
    ("网盘 · 自己搭", "文件放在自己的服务器上",
     "Nextcloud —— 自建云盘全家桶", "nextcloud/server"),
    ("系统 · 清理优化", "看清谁在占空间、谁在偷跑",
     "BleachBit —— 开源清理工具", "bleachbit/bleachbit"),
    ("观影 · 本地媒体库", "海报墙、字幕、转码一条龙",
     "Jellyfin —— 自建家庭影院", "jellyfin/jellyfin"),
    ("输入 · 中文顺手", "小鹤双拼、自定义短语",
     "Rime —— 可高度定制的输入法引擎", "rime/squirrel"),
]

PER_DAY = 10
AUTO_MS = 4600      # 停留多久换一张
SLIDE_MS = 460      # 滑动动画时长
HEIGHT = 186

_glyph_cache: dict[str, QPixmap] = {}


def _seed_of(text: str) -> int:
    return int(hashlib.sha1(text.encode("utf-8")).hexdigest()[:8], 16)


def _glyph() -> QPixmap:
    """海报右侧那个大号图标（同一张，画一次缓存）。"""
    got = _glyph_cache.get("logo")
    if got is None:
        got = icons.pixmap("logo", "#FFFFFF", 128, ratio=1.0)
        _glyph_cache["logo"] = got
    return got


def daily_slides(today: date | None = None) -> list[tuple[str, str, str, str, str]]:
    """当天要放的 10 条：4 条有图 + 抽 6 条文案，顺序也按日期打乱。

    同一天内反复进出发现页是稳定的（不会每次都跳一批），第二天自动换。
    """
    day = today or date.today()
    rng = random.Random(day.toordinal() * 7919)
    picked = rng.sample(TEXT_POOL, PER_DAY - len(PICTURED))
    slides: list[tuple[str, str, str, str, str]] = list(PICTURED)
    slides += [("", tag, title, sub, repo) for tag, title, sub, repo in picked]
    rng.shuffle(slides)
    return slides


class _Slide(QWidget):
    """一张广告：铺满的图（或程序化渐变）+ 左侧压暗渐变 + 文字 + 按钮。"""

    clicked = Signal()

    def __init__(self, image: Path, tag: str, title: str, sub: str, seed: str = "", parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pix = QPixmap(str(image)) if image.exists() else QPixmap()
        self._scaled: QPixmap | None = None
        self._scaled_for = (0, 0)
        self._tag = tag
        self._title = title
        self._sub = sub
        self._seed = seed or title
        self._hash = _seed_of(self._seed)

        self.tag_label = QLabel(tag, self)
        self.tag_label.setObjectName("bannerTag")
        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("bannerTitle")
        self.sub_label = QLabel(sub, self)
        self.sub_label.setObjectName("bannerSub")
        self.go = QPushButton(i18n.t("btn.look"), self)
        self.go.setObjectName("bannerGo")
        self.go.setCursor(Qt.CursorShape.PointingHandCursor)
        self.go.setFixedHeight(30)
        self.go.clicked.connect(self.clicked.emit)

    # ------------------------------------------------------------------ 绘制
    def _hues(self) -> tuple[int, int]:
        base = self._hash % 360
        return base, (base + 42 + self._hash % 60) % 360

    def _prepare_scaled(self) -> QPixmap | None:
        rect = self.rect()
        if self._pix.isNull():
            return None
        if self._scaled is not None and self._scaled_for == (rect.width(), rect.height()):
            return self._scaled
        self._scaled = self._pix.scaled(
            rect.size(),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._scaled_for = (rect.width(), rect.height())
        return self._scaled

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect()

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(rect), 14, 14)
        painter.setClipPath(clip)

        scaled = self._prepare_scaled()
        if scaled is None:
            # 没有图片的广告：自己画一张渐变海报（色相由仓库名决定，天天不同也不撞色）
            h1, h2 = self._hues()
            grad = QLinearGradient(0, 0, rect.width(), rect.height())
            grad.setColorAt(0.0, QColor.fromHsl(h1, 165, 62))
            grad.setColorAt(0.55, QColor.fromHsl((h1 + h2) // 2, 175, 34))
            grad.setColorAt(1.0, QColor.fromHsl(h2, 160, 22))
            painter.fillRect(rect, grad)

            glyph = _glyph()
            size = min(int(rect.height() * 0.74), 140)
            painter.setOpacity(0.20)
            painter.drawPixmap(rect.width() - size - 26, (rect.height() - size) // 2, size, size, glyph)
            painter.setOpacity(1.0)
        else:
            x = (scaled.width() - rect.width()) // 2
            y = (scaled.height() - rect.height()) // 2
            painter.drawPixmap(rect, scaled, QRect(x, y, rect.width(), rect.height()))

        # 左侧压一层从左到右的黑渐变，保证文字读得清
        grad = QLinearGradient(0, 0, rect.width() * 0.72, 0)
        grad.setColorAt(0.0, QColor(9, 12, 16, 238))
        grad.setColorAt(0.55, QColor(9, 12, 16, 170))
        grad.setColorAt(1.0, QColor(9, 12, 16, 0))
        painter.fillRect(rect, grad)

        dark = False
        try:
            from ..context import ctx

            dark = ctx().settings.theme == "dark"
        except Exception:  # noqa: BLE001 - 主题还没就绪就按浅色画
            dark = False
        if dark:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            painter.fillPath(clip, QColor(255, 255, 255, 20))
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setPen(QColor(255, 255, 255, 40) if dark else QColor(15, 20, 26, 22))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(clip)
        painter.end()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._scaled = None
        pad = 26
        y = 26
        self.tag_label.setGeometry(pad, y, max(120, self.width() // 3), 20)
        y += 28
        self.title_label.setGeometry(pad, y, int(self.width() * 0.62), 32)
        y += 34
        self.sub_label.setGeometry(pad, y, int(self.width() * 0.62), 22)
        y += 28
        self.go.setGeometry(pad, y, 104, 30)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            return
        super().mousePressEvent(event)


class _Track(QWidget):
    """装着所有 slide 的横向轨道，位置变化就是「滑动」。"""


class HeroCarousel(QWidget):
    """自动轮播的广告位（每天 10 条）。"""

    open_repo = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(HEIGHT)
        self.setObjectName("heroCarousel")

        self._track = _Track(self)
        self._slides: list[_Slide] = []
        self._dots: list[QLabel] = []
        self._index = 0
        self._hover = False
        self._day = date.today()

        self._anim = QPropertyAnimation(self._track, b"pos", self)
        self._anim.setDuration(SLIDE_MS)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._timer = QTimer(self)
        self._timer.setInterval(AUTO_MS)
        self._timer.timeout.connect(self._tick)

        self.prev_btn = self._arrow("‹", -1)
        self.next_btn = self._arrow("›", +1)
        self.prev_btn.hide()
        self.next_btn.hide()

        self._build_slides(daily_slides(self._day))
        self._timer.start()

    # ------------------------------------------------------------------ 构建
    def _build_slides(self, slides: list[tuple[str, str, str, str, str]]) -> None:
        for slide in self._slides:
            slide.hide()
            slide.deleteLater()
        for dot in self._dots:
            dot.hide()
            dot.deleteLater()
        self._slides = []
        self._dots = []
        self._index = 0

        for image_name, tag, title, sub, repo in slides:
            image = BANNER_DIR / image_name if image_name else BANNER_DIR / "__program__"
            slide = _Slide(image, tag, title, sub, seed=repo, parent=self._track)
            slide.clicked.connect(lambda r=repo: self.open_repo.emit(r))
            slide.show()
            self._slides.append(slide)

        for i in range(len(self._slides)):
            dot = QLabel(self)
            dot.setObjectName("bannerDot")
            dot.setCursor(Qt.CursorShape.PointingHandCursor)
            dot.setProperty("active", "true" if i == 0 else "false")
            dot.mousePressEvent = lambda _e, n=i: self.goto(n)  # type: ignore[assignment]
            dot.show()
            self._dots.append(dot)
        self._layout_slides()

    def _refresh_if_new_day(self) -> None:
        today = date.today()
        if today != self._day:
            self._day = today
            self._build_slides(daily_slides(today))

    def _tick(self) -> None:
        self._refresh_if_new_day()
        self.next()

    def _arrow(self, text: str, step: int) -> QPushButton:
        btn = QPushButton(text, self)
        btn.setObjectName("bannerArrow")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFixedSize(26, 34)
        btn.clicked.connect(lambda: self.next() if step > 0 else self.prev())
        return btn

    # ------------------------------------------------------------------ 布局
    def _layout_slides(self) -> None:
        width = self.width()
        count = max(1, len(self._slides))
        self._track.setGeometry(0, 0, width * count, HEIGHT)
        for i, slide in enumerate(self._slides):
            slide.setGeometry(i * width, 0, width, HEIGHT)
        self._track.move(-self._index * width, 0)

        total_w = len(self._dots) * 18
        x = (width - total_w) // 2 + 4
        y = HEIGHT - 22
        for dot in self._dots:
            dot.setGeometry(x, y, 8, 8)
            x += 18

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._layout_slides()
        self.prev_btn.move(10, (HEIGHT - 34) // 2)
        self.next_btn.move(self.width() - 36, (HEIGHT - 34) // 2)

    # ------------------------------------------------------------------ 切换
    def goto(self, index: int) -> None:
        if not self._slides:
            return
        index = index % len(self._slides)
        if index == self._index:
            return
        self._index = index
        width = self.width()
        self._anim.stop()
        self._anim.setStartValue(self._track.pos())
        self._anim.setEndValue(self._track.pos().__class__(-index * width, 0))
        self._anim.start()
        self._sync_dots()

    def next(self) -> None:
        self.goto(self._index + 1)

    def prev(self) -> None:
        self.goto(self._index - 1)

    def _sync_dots(self) -> None:
        for i, dot in enumerate(self._dots):
            dot.setProperty("active", "true" if i == self._index else "false")
            dot.style().unpolish(dot)
            dot.style().polish(dot)

    # ------------------------------------------------------------------ 悬停
    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self._timer.stop()
        self.prev_btn.show()
        self.next_btn.show()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.prev_btn.hide()
        self.next_btn.hide()
        if not self._timer.isActive():
            self._timer.start()
        super().leaveEvent(event)

    def apply_theme(self, palette: dict) -> None:
        for slide in self._slides:
            slide.update()
