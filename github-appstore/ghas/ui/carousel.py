"""发现页顶部的图片轮播位：像微软应用商店首屏那样自己往前滑。

设计上刻意省资源：
- 整条只用一个 QWidget 做「轨道」，里面放 4 个固定宽度的 slide，
  切换时只改轨道的位置，不新建/销毁控件，也不挂 QGraphicsOpacityEffect（那玩意儿逐帧离屏渲染，很贵）。
- 鼠标移上来就暂停，移走继续；点圆点可以直接跳。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QLabel, QPushButton, QWidget

BANNER_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "banners"

# (图片, 角标, 标题, 副标题, 关联仓库)
SLIDES: list[tuple[str, str, str, str, str]] = [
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

AUTO_MS = 5200      # 停留多久换一张
SLIDE_MS = 480      # 滑动动画时长
HEIGHT = 186


class _Slide(QWidget):
    """一张 banner：铺满的图 + 左侧渐变 + 文字 + 按钮。"""

    clicked = Signal()

    def __init__(self, image: Path, tag: str, title: str, sub: str, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pix = QPixmap(str(image)) if image.exists() else QPixmap()
        self._tag = tag
        self._title = title
        self._sub = sub

        self.tag_label = QLabel(tag, self)
        self.tag_label.setObjectName("bannerTag")
        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("bannerTitle")
        self.sub_label = QLabel(sub, self)
        self.sub_label.setObjectName("bannerSub")
        self.go = QPushButton("看看这个", self)
        self.go.setObjectName("bannerGo")
        self.go.setCursor(Qt.CursorShape.PointingHandCursor)
        self.go.setFixedHeight(30)
        self.go.clicked.connect(self.clicked.emit)

        for w in (self.tag_label, self.title_label, self.sub_label, self.go):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)

    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect()

        # 父控件的 border-radius 不裁剪子控件，图片会溢出圆角，这里自己裁
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(rect), 14, 14)
        painter.setClipPath(clip)

        if self._pix.isNull():
            painter.fillRect(rect, QColor("#161B22"))
        else:
            # 等比铺满（超出部分裁掉），比 Stretch 好看得多
            scaled = self._pix.scaled(
                rect.size(),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = (scaled.width() - rect.width()) // 2
            y = (scaled.height() - rect.height()) // 2
            painter.drawPixmap(rect, scaled, QRect(x, y, rect.width(), rect.height()))

        # 左侧压一层从左到右的黑渐变，保证文字读得清
        grad = QLinearGradient(0, 0, rect.width() * 0.72, 0)
        grad.setColorAt(0.0, QColor(9, 12, 16, 238))
        grad.setColorAt(0.55, QColor(9, 12, 16, 170))
        grad.setColorAt(1.0, QColor(9, 12, 16, 0))
        painter.fillRect(rect, grad)

        # 深色主题下这几张图会跟背景糊在一起，轻微提亮 + 1px 描边把边界找回来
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
    """自动轮播的广告位。"""

    open_repo = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(HEIGHT)
        self.setObjectName("heroCarousel")

        self._track = _Track(self)
        self._slides: list[_Slide] = []
        self._index = 0
        self._hover = False

        for image_name, tag, title, sub, repo in SLIDES:
            slide = _Slide(BANNER_DIR / image_name, tag, title, sub, self._track)
            slide.clicked.connect(lambda r=repo: self.open_repo.emit(r))
            slide.show()
            self._slides.append(slide)

        self._anim = QPropertyAnimation(self._track, b"pos", self)
        self._anim.setDuration(SLIDE_MS)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._timer = QTimer(self)
        self._timer.setInterval(AUTO_MS)
        self._timer.timeout.connect(self.next)

        # 圆点
        self._dots: list[QLabel] = []
        for i in range(len(self._slides)):
            dot = QLabel(self)
            dot.setObjectName("bannerDot")
            dot.setCursor(Qt.CursorShape.PointingHandCursor)
            dot.setProperty("active", "true" if i == 0 else "false")
            dot.mousePressEvent = lambda _e, n=i: self.goto(n)  # type: ignore[assignment]
            dot.show()
            self._dots.append(dot)

        # 左右箭头（悬停才显示）
        self.prev_btn = self._arrow("‹", -1)
        self.next_btn = self._arrow("›", +1)
        self.prev_btn.hide()
        self.next_btn.hide()

        self._timer.start()

    def _arrow(self, text: str, step: int) -> QPushButton:
        btn = QPushButton(text, self)
        btn.setObjectName("bannerArrow")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFixedSize(26, 34)
        btn.clicked.connect(lambda: self.next() if step > 0 else self.prev())
        return btn

    # ------------------------------------------------------------------ 布局
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        width = self.width()
        self._track.setGeometry(0, 0, width * len(self._slides), HEIGHT)
        for i, slide in enumerate(self._slides):
            slide.setGeometry(i * width, 0, width, HEIGHT)
        self._track.move(-self._index * width, 0)

        # 圆点在底部居中
        total_w = len(self._dots) * 18
        x = (width - total_w) // 2 + 4
        y = HEIGHT - 22
        for dot in self._dots:
            dot.setGeometry(x, y, 8, 8)
            x += 18

        self.prev_btn.move(10, (HEIGHT - 34) // 2)
        self.next_btn.move(width - 36, (HEIGHT - 34) // 2)

    # ------------------------------------------------------------------ 切换
    def goto(self, index: int) -> None:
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
        pass
