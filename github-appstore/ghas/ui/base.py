"""基础控件与小工具：胶囊标签、头像、开关、响应式网格、吐司提示。"""

from __future__ import annotations

from PySide6.QtCore import (
    Property,
    QUrl,
    QEasingCurve,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QTextDocument,
    QFont,
    QFontMetrics,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import icons, memory
from ..context import ctx


# ---------------------------------------------------------------------------
# 布局小工具
# ---------------------------------------------------------------------------


def vbox(parent: QWidget | None = None, margin=(0, 0, 0, 0), spacing: int = 0) -> QVBoxLayout:
    layout = QVBoxLayout(parent) if parent is not None else QVBoxLayout()
    layout.setContentsMargins(*margin)
    layout.setSpacing(spacing)
    return layout


def hbox(parent: QWidget | None = None, margin=(0, 0, 0, 0), spacing: int = 0) -> QHBoxLayout:
    layout = QHBoxLayout(parent) if parent is not None else QHBoxLayout()
    layout.setContentsMargins(*margin)
    layout.setSpacing(spacing)
    return layout


def hspace(width: int) -> QWidget:
    widget = QWidget()
    widget.setFixedWidth(width)
    return widget


def vspace(height: int) -> QWidget:
    widget = QWidget()
    widget.setFixedHeight(height)
    return widget


def stretch() -> QWidget:
    widget = QWidget()
    widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    return widget


def hline(color_aware: bool = True) -> QFrame:
    line = QFrame()
    line.setObjectName("rowDivider")
    line.setFixedHeight(1)
    return line


def label(
    text: str = "",
    obj: str = "",
    size: int | None = None,
    weight: int | None = None,
    wrap: bool = False,
    color: str | None = None,
) -> QLabel:
    widget = QLabel(text)
    if obj:
        widget.setObjectName(obj)
    if wrap:
        widget.setWordWrap(True)
    if size or weight or color:
        font = widget.font()
        if size:
            font.setPixelSize(size)
        if weight:
            font.setWeight(QFont.Weight(weight))
        widget.setFont(font)
    if color:
        widget.setStyleSheet(f"color: {color};")
    return widget


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def clamp_text(text: str, metrics: QFontMetrics, width: int, max_lines: int = 2) -> str:
    """把一段文字裁成最多 max_lines 行，尽量在空格处断行，超出补省略号。"""
    text = " ".join((text or "").split())
    if not text or width <= 0 or max_lines <= 0:
        return text
    lines: list[str] = []
    buf = ""
    for char in text:
        if metrics.horizontalAdvance(buf + char) <= width or not buf:
            buf += char
            continue
        cut = buf.rfind(" ")
        if cut > len(buf) * 0.35:
            lines.append(buf[:cut])
            buf = buf[cut + 1:] + char
        else:
            lines.append(buf)
            buf = char
        if len(lines) >= max_lines:
            break
    if len(lines) < max_lines:
        lines.append(buf)
    if len(lines) >= max_lines and len("".join(lines)) < len(text):
        last = lines[-1]
        while last and metrics.horizontalAdvance(last + "…") > width:
            last = last[:-1]
        lines[-1] = last.rstrip() + "…"
    return "\n".join(lines)


class ClipLabel(QLabel):
    """会把文字裁进自己矩形里的 QLabel。

    QLabel 默认不裁剪：固定高度装不下两行时（高 DPI / 125% 缩放 / 大字体），
    第二行会越过卡片底边画到外面去 —— 商店列表里那种「描述文字溢出卡片、和下一张卡重叠」
    就是这个原因。这里把绘制裁到自身 rect，再按行高动态定高，两头都堵上。
    """

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    @staticmethod
    def height_for_lines(font: QFont, lines: int, pad: int = 2) -> int:
        metrics = QFontMetrics(font)
        return int(metrics.lineSpacing() * max(1, lines) + pad)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setClipRect(self.rect())
        painter.end()
        super().paintEvent(event)


def rounded_pixmap(source: QPixmap, size: int, radius: int, ratio: float = 2.0) -> QPixmap:
    """把任意图片裁成带圆角的方图（按 cover 居中裁剪）。"""
    px = max(1, int(size * ratio))
    target = QPixmap(px, px)
    target.fill(Qt.GlobalColor.transparent)
    if source.isNull():
        return target
    painter = QPainter(target)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, px, px), radius * ratio, radius * ratio)
    painter.setClipPath(path)
    scaled = source.scaled(
        px,
        px,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    painter.drawPixmap(-(scaled.width() - px) // 2, -(scaled.height() - px) // 2, scaled)
    painter.end()
    target.setDevicePixelRatio(ratio)
    return target


def letter_pixmap(letter: str, size: int, color_a: str, color_b: str, radius: int | None = None,
                  ratio: float = 2.0) -> QPixmap:
    """字母占位头像：渐变底 + 白字。"""
    px = max(1, int(size * ratio))
    radius = int(size * 0.28) if radius is None else radius
    canvas = QPixmap(px, px)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    gradient = QLinearGradient(0, 0, px, px)
    gradient.setColorAt(0.0, QColor(color_a))
    gradient.setColorAt(1.0, QColor(color_b))
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, px, px), radius * ratio, radius * ratio)
    painter.fillPath(path, gradient)
    font = QFont()
    font.setPixelSize(int(px * 0.44))
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QColor("#FFFFFF"))
    painter.drawText(QRectF(0, 0, px, px), Qt.AlignmentFlag.AlignCenter, (letter or "?")[:1].upper())
    painter.end()
    canvas.setDevicePixelRatio(ratio)
    return canvas


_PALETTE_PAIRS = [
    ("#3D7EFF", "#6C5CE7"),
    ("#2EA043", "#1F6FEB"),
    ("#F78166", "#DB6D28"),
    ("#A371F7", "#6639BA"),
    ("#39C5CF", "#1F6FEB"),
    ("#D29922", "#BF3989"),
]


def pair_for(text: str) -> tuple[str, str]:
    index = sum(ord(c) for c in (text or "?")) % len(_PALETTE_PAIRS)
    return _PALETTE_PAIRS[index]


# ---------------------------------------------------------------------------
# 组件
# ---------------------------------------------------------------------------


class Pill(QLabel):
    """小圆角标签：平台标记、状态标记。"""

    def __init__(self, text: str, platform: str | None = None, tone: str | None = None, parent=None):
        super().__init__(text, parent)
        self.setObjectName("pill")
        if platform:
            self.setProperty("platform", platform)
        if tone:
            self.setProperty("tone", tone)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)


class IconButton(QPushButton):
    def __init__(self, name: str, color: str, size: int = 18, tip: str = "", obj: str = "iconBtn", parent=None):
        super().__init__(parent)
        self.setObjectName(obj)
        self._size = size
        self.setIcon(icons.icon(name, color, size))
        self.setIconSize(QSize(size, size))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if tip:
            self.setToolTip(tip)
        self.setFixedSize(size + 14, size + 14)

    def set_icon(self, name: str, color: str) -> None:
        self.setIcon(icons.icon(name, color, self._size))


class Avatar(QLabel):
    """异步加载头像，带内存缓存与字母占位。"""

    def __init__(self, url: str = "", size: int = 46, radius: int = 13, seed: str = "", parent=None):
        super().__init__(parent)
        self._size = size
        self._radius = radius
        self._url = ""
        self._seed = seed
        self.setFixedSize(size, size)
        self.set_placeholder()
        if url:
            self.set_url(url)

    def set_placeholder(self) -> None:
        color_a, color_b = pair_for(self._seed)
        self.setPixmap(letter_pixmap(self._seed, self._size, color_a, color_b, self._radius))

    def set_image(self, url: str, seed: str) -> None:
        """换一个仓库的头像：seed 变了先重画占位字母块，再按需拉图。"""
        if seed != self._seed:
            self._seed = seed
            self._url = ""
            self.set_placeholder()
        self.set_url(url)

    def set_url(self, url: str) -> None:
        if not url or url == self._url:
            return
        self._url = url
        cached = _PIXMAP_CACHE.get(f"{url}@{self._size}")
        if cached is not None:
            self.setPixmap(cached)
            return
        settings = ctx().settings
        ctx().bg.submit(
            lambda: _fetch(url, settings),
            on_ok=lambda data: self._apply(url, data),
            on_err=lambda _exc: None,
        )

    def _apply(self, url: str, data: bytes) -> None:
        if url != self._url or not data:
            return
        source = QPixmap()
        if not source.loadFromData(data):
            return
        pixmap = rounded_pixmap(source, self._size, self._radius)
        # 120 张 LRU：以前是 400 张满了整表清空，清空后整页头像会同时变回字母块重拉一遍
        _PIXMAP_CACHE.put(f"{url}@{self._size}", pixmap)
        try:
            self.setPixmap(pixmap)
        except RuntimeError:  # 控件已经随页面销毁（切页/关窗时头像才下载完）
            return


_PIXMAP_CACHE = memory.PixmapLRU(120)


def _fetch(url: str, settings) -> bytes:
    from ..api import fetch_bytes

    return fetch_bytes(url, settings=settings)


class ToggleSwitch(QWidget):
    """自绘开关，带终态兜底：关闭动画也必须停在正确位置。"""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._checked = checked
        self._accent = "#2EA043"
        self._track_off = "#39414E"
        self._knob = "#FFFFFF"
        self._offset = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.finished.connect(self._settle)

    # ------------------------------------------------------------ property
    def get_offset(self) -> float:
        return self._offset

    def set_offset(self, value: float) -> None:
        self._offset = max(0.0, min(1.0, float(value)))
        self.update()

    offset = Property(float, get_offset, set_offset)

    # ------------------------------------------------------------ 行为
    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool, animated: bool = False) -> None:
        checked = bool(checked)
        if checked == self._checked:
            self._settle()
            return
        self._checked = checked
        if animated:
            self._anim.stop()
            self._anim.setStartValue(self._offset)
            self._anim.setEndValue(1.0 if checked else 0.0)
            self._anim.start()
        else:
            self.set_offset(1.0 if checked else 0.0)
        self.toggled.emit(checked)

    def _settle(self) -> None:
        self.set_offset(1.0 if self._checked else 0.0)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self.setChecked(not self._checked, animated=True)
        super().mouseReleaseEvent(event)

    def set_colors(self, accent: str, track_off: str, knob: str) -> None:
        self._accent = accent
        self._track_off = track_off
        self._knob = knob
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        height = self.height()
        width = self.width()
        radius = height / 2
        track_on = QColor(self._accent)
        track_off = QColor(self._track_off)
        blend = self._offset
        color = QColor(
            int(track_off.red() + (track_on.red() - track_off.red()) * blend),
            int(track_off.green() + (track_on.green() - track_off.green()) * blend),
            int(track_off.blue() + (track_on.blue() - track_off.blue()) * blend),
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(0, 0, width, height), radius, radius)

        knob_size = height - 6
        travel = width - knob_size - 6
        x = 3 + travel * blend
        painter.setBrush(QColor(self._knob))
        painter.drawEllipse(QRectF(x, 3, knob_size, knob_size))
        painter.end()


class ResponsiveGrid(QWidget):
    """按宽度自动计算列数的网格。"""

    def __init__(self, min_col_width: int = 300, gap: int = 14, max_cols: int = 4, parent=None):
        super().__init__(parent)
        self.min_col_width = min_col_width
        self.gap = gap
        self.max_cols = max_cols
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(gap)
        self.grid.setVerticalSpacing(gap)
        self._items: list[QWidget] = []
        self._cols = 0

    def add_item(self, widget: QWidget) -> None:
        self._items.append(widget)
        self._relayout(force=True)

    def set_items(self, widgets: list[QWidget]) -> None:
        for old in self._items:
            old.setParent(None)
            old.deleteLater()
        self._items = list(widgets)
        self._cols = 0
        self._relayout(force=True)

    def set_items_keep(self, widgets: list[QWidget]) -> None:
        """换成另一组控件但保留旧控件（搜索复用卡片时用，不销毁不重建）。"""
        if len(widgets) == len(self._items) and all(a is b for a, b in zip(widgets, self._items)):
            for widget in widgets:  # 同一批卡片，位置没变，不用重排
                if not widget.isVisible():
                    widget.show()
            return
        keep = set(map(id, widgets))
        for old in self._items:
            if id(old) not in keep:
                self.grid.removeWidget(old)
                old.hide()
        self._items = list(widgets)
        self._cols = 0
        self._relayout(force=True)

    def clear(self) -> None:
        for old in self._items:
            old.setParent(None)
            old.deleteLater()
        self._items = []
        self._cols = 0

    def _columns(self) -> int:
        width = self.width() or self.parentWidget().width() if self.parentWidget() else self.width()
        width = max(width, self.min_col_width)
        cols = (width + self.gap) // (self.min_col_width + self.gap)
        return int(max(1, min(self.max_cols, cols)))

    def _relayout(self, force: bool = False) -> None:
        cols = self._columns()
        if cols == self._cols and not force:
            return
        self._cols = cols
        for index, widget in enumerate(self._items):
            self.grid.addWidget(widget, index // cols, index % cols)
        for col in range(self.max_cols):
            self.grid.setColumnStretch(col, 1 if col < cols else 0)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._relayout()


class Toast(QFrame):
    """底部浮层提示。"""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._label = QLabel("", self)
        self._label.setObjectName("toastText")
        layout = hbox(self, (12, 9, 14, 9), 8)
        self._icon = QLabel(self)
        self._icon.setFixedSize(16, 16)
        layout.addWidget(self._icon)
        layout.addWidget(self._label, 1)
        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._effect.setOpacity(0.0)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(180)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        self.hide()

    def show_message(self, text: str, kind: str = "info", timeout: int = 2600) -> None:
        palette = getattr(self.parent(), "palette_tokens", None) or {}
        color = {
            "info": palette.get("blue", "#4C8DFF"),
            "ok": palette.get("ok", "#3FB950"),
            "error": palette.get("danger", "#F85149"),
            "warn": palette.get("warn", "#D29922"),
        }.get(kind, palette.get("blue", "#4C8DFF"))
        icon_name = {"info": "info", "ok": "check", "error": "alert", "warn": "alert"}.get(kind, "info")
        self._icon.setPixmap(icons.pixmap(icon_name, color, 15))
        self._label.setText(text)
        self.adjustSize()
        self._reposition()
        self.show()
        self.raise_()
        self._anim.stop()
        self._anim.setStartValue(self._effect.opacity())
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._timer.start(timeout)

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if not parent:
            return
        self.adjustSize()
        x = max(16, (parent.width() - self.width()) // 2)
        y = max(16, parent.height() - self.height() - 26)
        self.move(x, y)

    def _fade_out(self) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._effect.opacity())
        self._anim.setEndValue(0.0)
        self._anim.finished.connect(self._on_faded)
        self._anim.start()

    def _on_faded(self) -> None:
        try:
            self._anim.finished.disconnect(self._on_faded)
        except (RuntimeError, TypeError):
            pass
        if self._effect.opacity() < 0.05:
            self.hide()


class NetTextBrowser(QTextBrowser):
    """能显示网络图片的 QTextBrowser。

    QTextBrowser 默认只会读 qrc / 本地文件，README 里的 http 图片一律是空白 ——
    这就是「图片加载不出来」的主因。这里把 http(s) 图片改成：先返回 1px 占位，
    后台线程去抓（多候选地址 + 磁盘缓存），抓到后注册进 document 资源并重排一次。
    """

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._pending: set[str] = set()
        # 以前这里是**类属性** dict：所有详情页共享、只增不减，120 张会 clear() 一次。
        # README 原图动辄 1200×2400（≈11 MB 解码后），攒满 120 张就是几百 MB —— 空闲时
        # 还在陆续解码落进这个 dict，这就是「不动也在涨内存」的来源。现在改成实例级
        # 24 张 LRU，并在入缓存前按显示宽度缩一次。
        self._images = memory.PixmapLRU(12)

    def loadResource(self, rtype, url):  # noqa: N802 - Qt 接口
        try:
            is_image = rtype == QTextDocument.ResourceType.ImageResource
        except AttributeError:  # 老写法
            is_image = rtype == QTextDocument.ImageResource
        if is_image and isinstance(url, QUrl) and url.scheme() in ("http", "https"):
            key = url.toString()
            image = self._images.get(key)
            if image is not None:
                return image
            self._queue(key)
            placeholder = QImage(1, 1, QImage.Format.Format_ARGB32)
            placeholder.fill(0)
            return placeholder
        return super().loadResource(rtype, url)

    # ------------------------------------------------------------------
    def _queue(self, url: str) -> None:
        if url in self._pending:
            return
        self._pending.add(url)
        settings = ctx().settings

        def work() -> bytes:
            from ..api import fetch_bytes

            return fetch_bytes(url, settings=settings)

        def ok(data) -> None:
            self._pending.discard(url)
            image = QImage.fromData(data or b"")
            if image.isNull():
                return
            # 按正文实际显示宽度缩（Retina 取 2 倍），上限 1200。README 常见 1800~2400 宽的
            # 长图，按原尺寸留一份就是十几 MB，十几张就把内存顶到 300 MB+。
            try:
                shown = self.viewport().width()
            except Exception:  # noqa: BLE001
                shown = 900
            max_w = max(560, min(1200, (shown or 900) * 2))
            if image.width() > max_w:
                image = image.scaledToWidth(max_w, Qt.TransformationMode.SmoothTransformation)
            self._images.put(url, image)
            doc = self.document()
            if doc.isEmpty():
                # 文档已经被 release() 清空（用户离开了详情页）：只留缓存，不再往空文档塞图
                return
            try:
                doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(url), image)
            except AttributeError:
                doc.addResource(QTextDocument.ImageResource, QUrl(url), image)
            doc.markContentsDirty(0, doc.characterCount())
            self.viewport().update()

        def fail(_exc) -> None:
            self._pending.discard(url)

        ctx().bg.submit(work, ok, fail)

    def release(self) -> None:
        """离开详情页时调用：把正文文档里的图片资源和实例缓存都放掉。

        文档本身留着的话，Qt 仍持有那份 QTextDocument 的图片；页面读一次 OBS 那种
        README 就能压住十几 MB，来回翻五六个应用就是上百 MB。
        """
        self._pending.clear()
        self._images.clear()
        try:
            self.document().clear()
        except Exception:  # noqa: BLE001
            pass
