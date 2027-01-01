"""生成安装包与快捷方式用的 .ico（多尺寸）。

    QT_QPA_PLATFORM=offscreen python3 tools/make_icon.py

产物：assets/ghas.ico（256/128/64/48/32/16），绿底圆角 + 白色包图标，和界面里的一致。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPixmap  # noqa: E402

from ghas import icons  # noqa: E402

SIZE = 256
ACCENT = "#2EA043"


def render(size: int = SIZE) -> QPixmap:
    QGuiApplication(sys.argv[:1])
    canvas = QPixmap(size, size)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(ACCENT))
    radius = size * 0.22
    painter.drawRoundedRect(QRectF(0, 0, size, size), radius, radius)

    glyph_size = int(size * 0.56)
    glyph = icons.pixmap("package", "#FFFFFF", glyph_size, ratio=1.0)
    painter.drawPixmap((size - glyph.width()) // 2, (size - glyph.height()) // 2, glyph)
    painter.end()
    return canvas


def main() -> int:
    out_png = Path("/tmp/ghas_icon.png")
    out_ico = ROOT / "assets" / "ghas.ico"
    out_ico.parent.mkdir(parents=True, exist_ok=True)

    pixmap = render()
    pixmap.save(str(out_png), "PNG")

    try:
        from PIL import Image
    except ImportError:
        # 没 Pillow 时退化成 Qt 自己写单尺寸 ico（Windows 会缩放，够用）
        pixmap.save(str(out_ico), "ICO")
        print(f"没有 Pillow，写成单尺寸 ico：{out_ico}")
        return 0

    image = Image.open(out_png).convert("RGBA")
    image.save(out_ico, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    print(f"写出 {out_ico}（{out_ico.stat().st_size / 1024:.0f} KB）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
