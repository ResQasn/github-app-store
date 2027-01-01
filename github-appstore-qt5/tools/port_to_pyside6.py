"""把 PyQt5 版的源码反向同步到 PySide6 版（github-appstore-qt5 → github-appstore）。

    # 只同步本次调整过的文件
    cd github-appstore-qt5 && python3 tools/port_to_pyside6.py

    # 全量拉齐（run.py + ghas 下所有 py）
    cd github-appstore-qt5 && python3 tools/port_to_pyside6.py --all

这是 tools/port_to_pyqt5.py 的逆操作，规则一一对应：

1. `from PyQt5.X import` → `from PyQt5.X import`
2. `pyqtSignal/pyqtSlot/pyqtProperty` → `pyqtSignal/pyqtSlot/pyqtProperty`
3. 脱掉作用域枚举的成员还原回去：`Qt.AlignLeft` → `Qt.AlignLeft`
   （成员属于哪个枚举容器，不是靠猜的——脚本直接反射 PySide6 的枚举对象建表）
4. `.exec_()` → `.exec_()`
5. Qt5 的高 DPI 两行 setAttribute → Qt6 的 setHighDpiScaleFactorRoundingPolicy
6. `event.pos()` → `event.pos()`

做法是「文件级覆盖 + 转换」，不是 diff 打补丁，所以两边结构必须一致（目前就是一致的）。
"""

from __future__ import annotations

import difflib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # github-appstore-qt5
DST = ROOT.parent / "github-appstore"                  # PySide6 版

# 本次 v1.1 改动/新增的文件（默认同步范围）
DEFAULT_FILES = [
    "run.py",
    "ghas/api.py",
    "ghas/config.py",
    "ghas/constants.py",
    "ghas/downloader.py",
    "ghas/ui/main_window.py",
    "ghas/ui/page_detail.py",
    "ghas/ui/page_library.py",
    "ghas/ui/command_palette.py",
    "ghas/ui/notes_dialog.py",
]

# 枚举容器：PySide6 里成员挂在「类.容器.成员」这一层
ENUM_OWNERS = [
    ("Qt", "CursorShape"), ("Qt", "AlignmentFlag"), ("Qt", "Edge"), ("Qt", "MouseButton"),
    ("Qt", "WidgetAttribute"), ("Qt", "WindowType"), ("Qt", "WindowState"),
    ("Qt", "WindowModality"), ("Qt", "ScrollBarPolicy"), ("Qt", "PenStyle"),
    ("Qt", "PenCapStyle"), ("Qt", "PenJoinStyle"), ("Qt", "AspectRatioMode"),
    ("Qt", "TransformationMode"), ("Qt", "TextElideMode"), ("Qt", "TextFormat"),
    ("Qt", "CheckState"), ("Qt", "FocusPolicy"), ("Qt", "KeyboardModifier"),
    ("Qt", "ContextMenuPolicy"), ("Qt", "ItemDataRole"), ("Qt", "Orientation"),
    ("Qt", "ToolButtonStyle"), ("Qt", "DropAction"), ("Qt", "LayoutDirection"),
    ("Qt", "GlobalColor"), ("Qt", "ImageFormat"), ("Qt", "SortOrder"),
    ("Qt", "ClipOperation"), ("Qt", "CompositionMode"), ("Qt", "FillRule"),
    ("Qt", "BrushStyle"),
    ("QSizePolicy", "Policy"),
    ("QPainter", "RenderHint"), ("QPainter", "CompositionMode"),
    ("QEasingCurve", "Type"),
    ("QFrame", "Shape"), ("QFrame", "Shadow"),
    ("QLineEdit", "EchoMode"), ("QLineEdit", "ActionPosition"),
    ("QProgressBar", "Direction"),
    ("QTextCursor", "MoveOperation"), ("QTextCursor", "SelectionType"),
    ("QDialog", "DialogCode"),
    ("QMessageBox", "StandardButton"), ("QMessageBox", "Icon"),
    ("QFileDialog", "Option"),
    ("QItemSelectionModel", "SelectionFlag"),
    ("QAbstractItemView", "SelectionMode"), ("QAbstractItemView", "ScrollMode"),
    ("QAbstractItemView", "EditTrigger"),
    ("QListWidget", "ItemFlag"), ("QTableWidget", "EditTrigger"),
    ("QStyle", "StandardPixmap"),
    ("QFont", "Weight"), ("QFont", "StyleHint"),
    ("QPalette", "ColorRole"),
    ("QIcon", "Mode"), ("QIcon", "State"),
    ("QGuiApplication", "HighDpiScaleFactorRoundingPolicy"),
    ("QWindow", "Visibility"),
    ("QScreen", "Orientation"),
    ("QImage", "Format"),
    ("QTextOption", "WrapMode"),
    ("QTextCharFormat", "VerticalAlignment"),
]

_MODULES = ("PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets")


def resolve(name: str):
    """从 PySide6 的 QtCore/QtGui/QtWidgets 里找到这个类（或 Qt 命名空间本身）。"""
    import importlib

    for module_name in _MODULES:
        module = importlib.import_module(module_name)
        obj = getattr(module, name, None)
        if obj is not None:
            return obj
    return None


def build_member_table() -> dict[str, dict[str, str]]:
    """{类名: {成员名: 枚举容器名}}，成员名从 PySide6 的枚举对象反射出来。"""
    table: dict[str, dict[str, str]] = {}
    for owner_name, container_name in ENUM_OWNERS:
        owner = resolve(owner_name)
        if owner is None:
            continue
        container = getattr(owner, container_name, None)
        if container is None:
            continue
        members = table.setdefault(owner_name, {})
        for member in dir(container):
            if member.startswith("_"):
                continue
            members.setdefault(member, container_name)
    return table


_CONTAINERS: dict[str, list[tuple[str, object]]] = {}
_DYNAMIC: dict[tuple[str, str], str | None] = {}


def containers_for(owner_name: str) -> list[tuple[str, object]]:
    if owner_name not in _CONTAINERS:
        found: list[tuple[str, object]] = []
        for candidate_owner, container_name in ENUM_OWNERS:
            if candidate_owner != owner_name:
                continue
            owner = resolve(candidate_owner)
            if owner is None:
                continue
            container = getattr(owner, container_name, None)
            if container is not None:
                found.append((container_name, container))
        _CONTAINERS[owner_name] = found
    return _CONTAINERS[owner_name]


def lookup(owner_name: str, member: str, members: dict[str, str]) -> str | None:
    """成员属于哪个容器。dir() 拿不到的（比如 AlignCenter 这种组合常量）用 hasattr 逐个试。"""
    if member in members:
        return members[member]
    key = (owner_name, member)
    if key not in _DYNAMIC:
        hit = None
        for container_name, container in containers_for(owner_name):
            if hasattr(container, member):
                hit = container_name
                break
        _DYNAMIC[key] = hit
    return _DYNAMIC[key]


def port(text: str, table: dict[str, dict[str, str]], where: str) -> str:
    # 1) 导入
    text = re.sub(r"from PyQt5\.(\w+) import", r"from PySide6.\1 import", text)
    text = re.sub(r"^import PyQt5\b", "import PySide6", text, flags=re.MULTILINE)

    # 2) 信号 / 槽 / 属性（长名先换，避免 pyqtProperty 被 pyqtProp 之类截断）
    text = re.sub(r"\bpyqtProperty\b", "pyqtProperty", text)
    text = re.sub(r"\bpyqtSignal\b", "pyqtSignal", text)
    text = re.sub(r"\bpyqtSlot\b", "pyqtSlot", text)

    # 3) 枚举还原（按最长 owner 名先处理，避免 Qt 抢了 QGuiApplication 之类）
    for owner_name in sorted(table, key=len, reverse=True):
        members = table[owner_name]
        pattern = re.compile(rf"\b{owner_name}\.([A-Za-z_]\w*)\b")

        def repl(match: re.Match[str], members=members, owner_name=owner_name) -> str:
            member = match.group(1)
            container = lookup(owner_name, member, members)
            if container is None:
                return match.group(0)
            return f"{owner_name}.{container}.{member}"

        text = pattern.sub(repl, text)

    # 4) exec_() → exec()
    text = re.sub(r"\.exec_\(\)", ".exec_()", text)

    # 5) 高 DPI：Qt5 的两行开关注释掉，换成 Qt6 的取整策略
    text = re.sub(
        r"QApplication\.setAttribute\(Qt\.WidgetAttribute\.AA_EnableHighDpiScaling, True\)\n"
        r"\s*QApplication\.setAttribute\(Qt\.WidgetAttribute\.AA_UseHighDpiPixmaps, True\)",
        "QApplication.setHighDpiScaleFactorRoundingPolicy(\n"
        "        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough\n"
        "    )",
        text,
    )
    text = text.replace(
        "QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)\n"
        "    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)",
        "QApplication.setHighDpiScaleFactorRoundingPolicy(\n"
        "        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough\n"
        "    )",
    )

    # 6) Qt5 的 pos() → Qt6 的 position().toPoint()（只针对鼠标事件那一处）
    text = re.sub(r"\bevent\.pos\(\)(?!\s*\.)", "event.pos()", text)
    text = re.sub(r"\bself\._press_event\.pos\(\)", "self._press_event.pos()", text)

    # 7) Qt6 把 QShortcut 从 Widgets 挪到了 Gui，PyQt5 里它还在 Widgets
    text = move_to_qtgui(text, "QShortcut")
    return text


def _strip_from_block(text: str, module: str, name: str) -> str:
    """从 `from PySide6.<module> import (...)` 的多行块里删掉一行 `name,`。"""
    pattern = re.compile(
        r"(from PySide6\." + module + r" import \(\n)(.*?)(^\))", re.MULTILINE | re.DOTALL
    )

    def repl(match: re.Match[str]) -> str:
        body = match.group(2)
        lines = [line for line in body.split("\n") if line.strip().rstrip(",") != name]
        return match.group(1) + "\n".join(lines) + match.group(3)

    return pattern.sub(repl, text)


def move_to_qtgui(text: str, name: str) -> str:
    """PyQt5 里 <name> 在 QtWidgets，PySide6(Qt6) 里在 QtGui——导入行要搬家。"""
    if not re.search(rf"\b{name}\b", text):
        return text

    # 从 Widgets 里删（多行块）
    if re.search(r"from PySide6\.QtWidgets import \(", text):
        text = _strip_from_block(text, "QtWidgets", name)
    # 单行的 `from PyQt5.QtWidgets import A, B` 也处理一下, QShortcut
    text = re.sub(
        r"(from PySide6\.QtWidgets import )([^\n(]+)",
        lambda m: m.group(1) + ", ".join(
            part.strip() for part in m.group(2).split(",") if part.strip() and part.strip() != name
        ),
        text,
    )

    # 加到 Gui 里
    block = re.search(r"from PySide6\.QtGui import \(\n", text)
    if block:
        if not re.search(r"from PySide6\.QtGui import \([^)]*\b" + name + r"\b", text, re.DOTALL):
            text = re.sub(
                r"(from PySide6\.QtGui import \(\n)", rf"\1    {name},\n", text, count=1
            )
        return text

    single = re.search(r"from PySide6\.QtGui import ([^\n(]+)", text)
    if single:
        names = [part.strip() for part in single.group(1).split(",") if part.strip()]
        if name not in names:
            names.append(name)
            text = text[: single.start(1)] + ", ".join(names) + text[single.end(1):]
        return text

    # 完全没有 QtGui 导入：插到 QtCore 导入之后
    return re.sub(
        r"(from PySide6\.QtCore import [^\n]+\n)", rf"\1from PyQt5.QtGui import {name}\n", text, count=1
    )


def sync(files: list[str], table, dry: bool = False) -> int:
    changed = 0
    for rel in files:
        src = ROOT / rel
        dst = DST / rel
        if not src.is_file():
            print(f"  跳过（源不存在）：{rel}")
            continue
        converted = port(src.read_text(encoding="utf-8"), table, rel)
        old = dst.read_text(encoding="utf-8") if dst.is_file() else ""
        if converted == old:
            continue
        changed += 1
        diff = list(
            difflib.unified_diff(
                old.splitlines(), converted.splitlines(), lineterm="", n=0,
                fromfile=f"PySide6/{rel}", tofile=f"PyQt5/{rel}",
            )
        )
        added = sum(1 for line in diff if line.startswith("+") and not line.startswith("+++"))
        removed = sum(1 for line in diff if line.startswith("-") and not line.startswith("---"))
        print(f"  {'(dry) ' if dry else ''}{rel}: +{added} -{removed}")
        if not dry:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(converted, encoding="utf-8")
    return changed


def main(argv: list[str]) -> int:
    if not DST.is_dir():
        print(f"找不到 PySide6 版目录：{DST}")
        return 2
    table = build_member_table()
    total_members = sum(len(v) for v in table.values())
    print(f"反射到 {len(table)} 个枚举容器、{total_members} 个成员")

    files = DEFAULT_FILES
    if "--all" in argv:
        files = ["run.py"] + [
            str(p.relative_to(ROOT)) for p in sorted((ROOT / "ghas").rglob("*.py")) if "__pycache__" not in str(p)
        ]
    dry = "--dry" in argv

    print(f"同步 {len(files)} 个文件 → {DST}")
    changed = sync(files, table, dry=dry)
    print(f"{'将改写' if dry else '改写了'} {changed} 个文件")

    # 自检：同步后的文件不该还带 PyQt5 痕迹
    leftovers: list[str] = []
    for rel in files:
        dst = DST / rel
        if not dst.is_file():
            continue
        for i, line in enumerate(dst.read_text(encoding="utf-8").split("\n"), 1):
            if re.search(r"\bPyQt5\b|\bpyqtSignal\b|\bpyqtSlot\b|\.exec_\(\)", line):
                leftovers.append(f"{rel}:{i}  {line.strip()[:88]}")
    if leftovers:
        print("\n还有 PyQt5 痕迹，需要人工看：")
        for item in leftovers[:20]:
            print("  " + item)
    else:
        print("没有 PyQt5 残留 ✓")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
