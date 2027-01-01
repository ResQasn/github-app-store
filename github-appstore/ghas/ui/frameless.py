"""无边框窗口：透明底 + 圆角 + 系统原生缩放热区。"""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget


def dwm_composition() -> bool:
    """Windows 上 DWM 合成是否开着。

    Win7 关掉 Aero（DWM 关）时，带 WA_TranslucentBackground 的窗口会整块画成黑色 —— 
    用户看到的就是「打不开」。这种情况下退回不透明直角窗，宁可少个圆角。
    """
    if sys.platform != "win32":
        return True
    try:
        import ctypes

        enabled = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmIsCompositionEnabled(ctypes.byref(enabled))  # type: ignore[attr-defined]
        return bool(enabled.value)
    except Exception:  # noqa: BLE001 - 拿不到就按开着处理
        return True


class _ResizeHandle(QWidget):
    """四边 / 四角的透明热区，按下后交给系统缩放，贴边分屏也正常。"""

    def __init__(self, parent: QWidget, edges: Qt.Edge, cursor: Qt.CursorShape):
        super().__init__(parent)
        self._edges = edges
        self.setCursor(cursor)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            window = self.window()
            handle = window.windowHandle()
            if handle is not None:
                handle.startSystemResize(self._edges)
                return
        super().mousePressEvent(event)


class FramelessWindow(QWidget):
    EDGE = 6

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        # 只有 DWM 合成可用时才开透明底做圆角；否则整窗不透明，避免黑屏/看不见
        self.opaque_mode = not dwm_composition()
        if not self.opaque_mode:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(1020, 660)
        self.resize(1240, 800)

        self.root = QFrame()
        self.root.setObjectName("windowRoot")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.root)

        if self.opaque_mode:
            self.root.setProperty("round", "flat")
            self.setStyleSheet("")  # 让 root 用主题里的实色背景

        self._handles: list[_ResizeHandle] = []
        self._build_handles()

    # ------------------------------------------------------------------ 热区
    def _build_handles(self) -> None:
        specs = [
            (Qt.Edge.LeftEdge, Qt.CursorShape.SizeHorCursor),
            (Qt.Edge.RightEdge, Qt.CursorShape.SizeHorCursor),
            (Qt.Edge.TopEdge, Qt.CursorShape.SizeVerCursor),
            (Qt.Edge.BottomEdge, Qt.CursorShape.SizeVerCursor),
            (Qt.Edge.LeftEdge | Qt.Edge.TopEdge, Qt.CursorShape.SizeFDiagCursor),
            (Qt.Edge.RightEdge | Qt.Edge.BottomEdge, Qt.CursorShape.SizeFDiagCursor),
            (Qt.Edge.RightEdge | Qt.Edge.TopEdge, Qt.CursorShape.SizeBDiagCursor),
            (Qt.Edge.LeftEdge | Qt.Edge.BottomEdge, Qt.CursorShape.SizeBDiagCursor),
        ]
        for edges, cursor in specs:
            handle = _ResizeHandle(self, edges, cursor)
            self._handles.append(handle)

    def _layout_handles(self) -> None:
        if not self._handles:
            return
        if self.isMaximized():
            for handle in self._handles:
                handle.hide()
            return
        width, height = self.width(), self.height()
        edge = self.EDGE
        specs = [
            (0, edge, edge, height - 2 * edge),
            (width - edge, edge, edge, height - 2 * edge),
            (edge, 0, width - 2 * edge, edge),
            (edge, height - edge, width - 2 * edge, edge),
            (0, 0, edge, edge),
            (width - edge, height - edge, edge, edge),
            (width - edge, 0, edge, edge),
            (0, height - edge, edge, edge),
        ]
        for handle, (x, y, w, h) in zip(self._handles, specs):
            handle.setGeometry(int(x), int(y), int(max(1, w)), int(max(1, h)))
            handle.raise_()
            handle.show()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._layout_handles()
        self._sync_round()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        self._sync_round()

    def _sync_round(self) -> None:
        if not hasattr(self, "root"):
            return
        if getattr(self, "opaque_mode", False):
            state = "flat"
        else:
            state = "off" if self.isMaximized() else "on"
        if self.root.property("round") == state:
            return
        self.root.setProperty("round", state)
        self.root.style().unpolish(self.root)
        self.root.style().polish(self.root)
        for child in self.root.findChildren(QWidget):
            if child.objectName() in ("sidebarRoot", "titleBar"):
                child.setProperty("round", state)
                child.style().unpolish(child)
                child.style().polish(child)

    # ------------------------------------------------------------------ 行为
    def start_drag(self) -> None:
        handle = self.windowHandle()
        if handle is not None:
            handle.startSystemMove()

    def minimize(self) -> None:
        self.showMinimized()

    def toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()
        self._fade_back()

    def _fade_back(self) -> None:
        """最大化 / 还原后做一次轻量淡入，避免画面硬跳。"""
        try:
            self.setWindowOpacity(0.92)
            from PySide6.QtCore import QPropertyAnimation

            anim = QPropertyAnimation(self, b"windowOpacity", self)
            anim.setDuration(130)
            anim.setStartValue(0.92)
            anim.setEndValue(1.0)
            anim.start(QPropertyAnimation.DeleteWhenStopped)
        except Exception:  # noqa: BLE001
            self.setWindowOpacity(1.0)

    def closeEvent(self, event) -> None:  # noqa: N802
        super().closeEvent(event)
