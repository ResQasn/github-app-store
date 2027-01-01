"""生成应用图标：assets/app-1024.png 与多尺寸 assets/app.ico（Windows 打包/安装包用）。

    python3 tools/make_icons.py

做法：Qt 渲染内置的 package 图标（与程序里窗口图标一致），绿色圆角底 + 白色图形，
再交给 Pillow 合成 ico 的多尺寸层。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QByteArray, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

from ghas import icons  # noqa: E402

SIZE = 1024
GREEN = "#2EA043"


def render() -> QImage:
    image = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # 圆角方形底
    radius = SIZE * 0.22
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, SIZE, SIZE), radius, radius)
    painter.fillPath(path, QColor(GREEN))

    # 居中白色图标
    inner = int(SIZE * 0.56)
    offset = (SIZE - inner) / 2
    renderer = QSvgRenderer(QByteArray(icons._svg_bytes("package", "#FFFFFF")))
    renderer.render(painter, QRectF(offset, offset, inner, inner))
    painter.end()
    return image


def main() -> int:
    app = QGuiApplication(sys.argv[:1])  # noqa: F841 - 渲染 SVG 需要 QGuiApplication
    image = render()
    png = ROOT / "assets" / "app-1024.png"
    image.save(str(png), "PNG")
    print("写出", png, f"{png.stat().st_size / 1024:.0f} KB")

    from PIL import Image

    ico = ROOT / "assets" / "app.ico"
    base = Image.open(png).convert("RGBA")
    base.save(
        ico,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print("写出", ico, f"{ico.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
