"""把 PySide6 源码机械改写成 PyQt5（在 github-appstore-qt5 里跑一遍即可）。

    cd github-appstore-qt5 && python3 tools/port_to_pyqt5.py

处理这些差异（PyQt5 5.15 / Qt 5.15）：

1. `from PyQt5.X import` → `from PyQt5.X import`；`pyqtSignal`/`pyqtSlot` → `pyqtSignal`/`pyqtSlot`
2. 去掉枚举中间层：`Qt.AlignLeft` → `Qt.AlignLeft`（PyQt5 没有作用域枚举）
3. `exec()` → `exec_()`
4. `QApplication.setHighDpiScaleFactorRoundingPolicy(...)` → 换成 Qt5 的 AA_EnableHighDpiScaling
5. `QMouseEvent.position()` → `pos()`
6. `QPropertyAnimation.X` → `QPropertyAnimation.X`
7. `子类.DialogCode.X` → `QDialog.X`（DialogCode 是 Qt6 才搬到 QDialog 之外的写法）

跑完还会留下少量需要人工判断的地方（脚本会在末尾打印清单）。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGETS = [ROOT / "run.py", *sorted((ROOT / "ghas").rglob("*.py")), *sorted((ROOT / "tools").glob("*.py"))]

# 枚举容器：PyQt5 里这些中间层不存在，成员直接挂在类上
ENUM_OWNERS = [
    ("Qt", "CursorShape"),
    ("Qt", "AlignmentFlag"),
    ("Qt", "Edge"),
    ("Qt", "MouseButton"),
    ("Qt", "WidgetAttribute"),
    ("Qt", "WindowType"),
    ("Qt", "WindowState"),
    ("Qt", "WindowModality"),
    ("Qt", "ScrollBarPolicy"),
    ("Qt", "PenStyle"),
    ("Qt", "PenCapStyle"),
    ("Qt", "PenJoinStyle"),
    ("Qt", "AspectRatioMode"),
    ("Qt", "TransformationMode"),
    ("Qt", "TextElideMode"),
    ("Qt", "TextFormat"),
    ("Qt", "CheckState"),
    ("Qt", "FocusPolicy"),
    ("Qt", "KeyboardModifier"),
    ("Qt", "ContextMenuPolicy"),
    ("Qt", "ItemDataRole"),
    ("Qt", "Orientation"),
    ("Qt", "ToolButtonStyle"),
    ("Qt", "DropAction"),
    ("Qt", "LayoutDirection"),
    ("Qt", "GlobalColor"),
    ("Qt", "ImageFormat"),
    ("Qt", "SortOrder"),
    ("Qt", "ClipOperation"),
    ("Qt", "CompositionMode"),
    ("Qt", "FillRule"),
    ("Qt", "BrushStyle"),
    ("QSizePolicy", "Policy"),
    ("QPainter", "RenderHint"),
    ("QPainter", "CompositionMode"),
    ("QEasingCurve", "Type"),
    ("QFrame", "Shape"),
    ("QFrame", "Shadow"),
    ("QLineEdit", "EchoMode"),
    ("QLineEdit", "ActionPosition"),
    ("QProgressBar", "Direction"),
    ("QTextCursor", "MoveOperation"),
    ("QTextCursor", "SelectionType"),
    ("QDialog", "DialogCode"),
    ("QMessageBox", "StandardButton"),
    ("QMessageBox", "Icon"),
    ("QFileDialog", "Option"),
    ("QItemSelectionModel", "SelectionFlag"),
    ("QAbstractItemView", "SelectionMode"),
    ("QAbstractItemView", "ScrollMode"),
    ("QAbstractItemView", "EditTrigger"),
    ("QListWidget", "ItemFlag"),
    ("QTableWidget", "EditTrigger"),
    ("QStyle", "StandardPixmap"),
    ("QFont", "Weight"),
    ("QFont", "StyleHint"),
    ("QPalette", "ColorRole"),
    ("QIcon", "Mode"),
    ("QIcon", "State"),
    ("QGuiApplication", "HighDpiScaleFactorRoundingPolicy"),
    ("QWindow", "Visibility"),
    ("QScreen", "Orientation"),
    ("QImage", "Format"),
    ("QTextOption", "WrapMode"),
    ("QTextCharFormat", "VerticalAlignment"),
]

REPORT: list[str] = []


def port(text: str, where: str) -> str:
    original = text

    # 1) 导入
    text = re.sub(r"from PySide6\.(\w+) import", r"from PyQt5.\1 import", text)
    text = re.sub(r"^import PySide6\b", "import PyQt5", text, flags=re.MULTILINE)
    # PyQt5 里名字带 pyqt 前缀（多行导入也要覆盖，所以全文替换）
    text = re.sub(r"\bProperty\b", "pyqtProperty", text)
    text = re.sub(r"\bSignal\b", "pyqtSignal", text)
    text = re.sub(r"\bSlot\b", "pyqtSlot", text)

    # 2) 枚举中间层
    for owner, container in ENUM_OWNERS:
        text = re.sub(rf"\b{re.escape(owner)}\.{container}\.", f"{owner}.", text)

    # 3) exec() → exec_()（只改 Qt 的调用，不动 re/其他）
    text = re.sub(r"\.exec\(\)", ".exec_()", text)

    # 4) 高分屏策略
    text = re.sub(
        r"QApplication\.setHighDpiScaleFactorRoundingPolicy\(\s*Qt\.[A-Za-z.]+\s*\)",
        "QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)\n"
        "    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)",
        text,
    )

    # 5) Qt6 的 position() → Qt5 的 pos()
    text = re.sub(r"(\bevent|self\._press_event|e)\.position\(\)\.toPoint\(\)", r"\1.pos()", text)
    text = text.replace("event.pos()", "event.pos()")

    # 6) 动画删除策略
    text = re.sub(r"QPropertyAnimation\.DeletionPolicy\.", "QPropertyAnimation.", text)

    # 7) 子类.DialogCode.X → QDialog.X
    text = re.sub(r"\b([A-Z]\w*Dialog)\.DialogCode\.(\w+)", r"QDialog.\2", text)

    # 8) Qt6 把 QShortcut 挪到了 QtGui，PyQt5 里还在 QtWidgets——导入要搬回去
    text = _move_shortcut_to_widgets(text)

    if text != original:
        REPORT.append(where)
    return text


def _move_shortcut_to_widgets(text: str) -> str:
    if not re.search(r"\bQShortcut\b", text):
        return text

    # 从 QtGui 里摘掉
    block = re.search(r"from PyQt5\.QtGui import \(\n(.*?)^\)", text, re.MULTILINE | re.DOTALL)
    if block:
        body = block.group(1)
        lines = [line for line in body.split("\n") if line.strip().rstrip(",") != "QShortcut"]
        text = text[: block.start(1)] + "\n".join(lines) + text[block.end(1):]
    text = re.sub(
        r"(from PyQt5\.QtGui import )([^\n(]+)",
        lambda m: m.group(1) + ", ".join(
            part.strip() for part in m.group(2).split(",") if part.strip() and part.strip() != "QShortcut"
        ),
        text,
    )
    if re.search(r"from PyQt5\.QtGui import [^\n]*\n\s*\n", text):
        pass

    # 加到 QtWidgets
    wblock = re.search(r"from PyQt5\.QtWidgets import \(", text)
    if wblock:
        if not re.search(r"from PyQt5\.QtWidgets import \([^)]*\bQShortcut\b", text, re.DOTALL):
            text = re.sub(r"(from PyQt5\.QtWidgets import \(\n)", r"\1    QShortcut,\n", text, count=1)
        return text
    single = re.search(r"from PyQt5\.QtWidgets import ([^\n(]+)", text)
    if single:
        names = [part.strip() for part in single.group(1).split(",") if part.strip()]
        if "QShortcut" not in names:
            names.append("QShortcut")
            text = text[: single.start(1)] + ", ".join(names) + text[single.end(1):]
        return text
    return re.sub(r"(from PyQt5\.QtCore import [^\n]+\n)", r"\1from PyQt5.QtWidgets import QShortcut\n", text, count=1), QShortcut


def main() -> int:
    changed = 0
    for path in TARGETS:
        if not path.is_file() or "__pycache__" in str(path):
            continue
        src = path.read_text(encoding="utf-8")
        out = port(src, str(path.relative_to(ROOT)))
        if out != src:
            path.write_text(out, encoding="utf-8")
            changed += 1
    print(f"改写 {changed} 个文件")

    # 残留检查
    leftovers: list[str] = []
    for path in TARGETS:
        if not path.is_file() or "__pycache__" in str(path):
            continue
        text = path.read_text(encoding="utf-8")
        for i, line in enumerate(text.split("\n"), 1):
            if "PySide6" in line:
                leftovers.append(f"{path.relative_to(ROOT)}:{i}  PySide6 残留：{line.strip()[:80]}")
            if re.search(r"\bQt\.(?:[A-Z]\w*(?:Flag|Policy|Shape|Mode|Role|Button|Type|Style))\.[A-Z]", line):
                leftovers.append(f"{path.relative_to(ROOT)}:{i}  枚举中间层残留：{line.strip()[:80]}")
    if leftovers:
        print("\n需要人工看一眼：")
        for item in leftovers[:40]:
            print("  " + item)
    else:
        print("没有残留 ✓")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
