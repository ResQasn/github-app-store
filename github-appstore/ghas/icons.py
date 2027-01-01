"""内联 SVG 图标（lucide 风格），无需任何外部资源文件。"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_STROKE_ICONS: dict[str, str] = {
    "compass": '<circle cx="12" cy="12" r="9"/><polygon points="15.6 8.4 13.9 13.9 8.4 15.6 10.1 10.1"/>',
    "grid": (
        '<rect x="3" y="3" width="7.5" height="7.5" rx="2"/>'
        '<rect x="13.5" y="3" width="7.5" height="7.5" rx="2"/>'
        '<rect x="13.5" y="13.5" width="7.5" height="7.5" rx="2"/>'
        '<rect x="3" y="13.5" width="7.5" height="7.5" rx="2"/>'
    ),
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20.5 20.5-4.4-4.4"/>',
    "download": '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 20h14"/>',
    "package": (
        '<path d="m7.5 4.3 9 5.1"/>'
        '<path d="M20.5 8.5a2 2 0 0 0-1-1.7l-6.6-3.8a2 2 0 0 0-2 0L4.3 6.8a2 2 0 0 0-1 1.7v7.4a2 2 0 0 0 1 1.7l6.6 3.8a2 2 0 0 0 2 0l6.6-3.8a2 2 0 0 0 1-1.7Z"/>'
        '<path d="m4 7.8 8 4.6 8-4.6"/><path d="M12 21.4V12.4"/>'
    ),
    "settings": (
        '<circle cx="12" cy="12" r="3"/>'
        '<path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z"/>'
    ),
    "sun": (
        '<circle cx="12" cy="12" r="4.2"/>'
        '<path d="M12 2v2.2M12 19.8V22M2 12h2.2M19.8 12H22M4.9 4.9l1.6 1.6M17.5 17.5l1.6 1.6M19.1 4.9l-1.6 1.6M6.5 17.5l-1.6 1.6"/>'
    ),
    "moon": '<path d="M20.5 14.3A8.5 8.5 0 1 1 9.7 3.5a6.9 6.9 0 0 0 10.8 10.8Z"/>',
    "minimize": '<path d="M5 12h14"/>',
    "maximize": '<rect x="4.5" y="4.5" width="15" height="15" rx="2.5"/>',
    "restore": (
        '<rect x="8.5" y="8.5" width="11" height="11" rx="2"/>'
        '<path d="M4.5 15.5v-9a2 2 0 0 1 2-2h9"/>'
    ),
    "close": '<path d="M17.5 6.5 6.5 17.5"/><path d="m6.5 6.5 11 11"/>',
    "chevron-left": '<path d="m15 18-6-6 6-6"/>',
    "chevron-right": '<path d="m9 18 6-6-6-6"/>',
    "chevron-down": '<path d="m6 9 6 6 6-6"/>',
    "arrow-right": '<path d="M4 12h15"/><path d="m13 6 6 6-6 6"/>',
    "fork": (
        '<circle cx="12" cy="18" r="2.8"/><circle cx="6" cy="6" r="2.8"/><circle cx="18" cy="6" r="2.8"/>'
        '<path d="M18 8.8v1.4a2.2 2.2 0 0 1-2.2 2.2H8.2A2.2 2.2 0 0 1 6 10.2V8.8"/><path d="M12 12.4v2.8"/>'
    ),
    "external": (
        '<path d="M14.5 3.5H20.5V9.5"/><path d="M20.5 3.5 11 13"/>'
        '<path d="M18.5 13.5V18a2.5 2.5 0 0 1-2.5 2.5H6A2.5 2.5 0 0 1 3.5 18V8A2.5 2.5 0 0 1 6 5.5h4.5"/>'
    ),
    "refresh": (
        '<path d="M3.5 12a8.5 8.5 0 0 1 14.5-6l3 2.8"/>'
        '<path d="M21 3.5v5.6h-5.6"/>'
        '<path d="M20.5 12a8.5 8.5 0 0 1-14.5 6l-3-2.8"/>'
        '<path d="M3 20.5V15h5.6"/>'
    ),
    "trash": (
        '<path d="M3.5 6.5h17"/><path d="M18.5 6.5V19a2.5 2.5 0 0 1-2.5 2.5H8A2.5 2.5 0 0 1 5.5 19V6.5"/>'
        '<path d="M8.5 6.5V4.5A2 2 0 0 1 10.5 2.5h3a2 2 0 0 1 2 2v2"/>'
    ),
    "folder": '<path d="M3.5 19.5v-14a2 2 0 0 1 2-2h3.4l2 2.2h7.6a2 2 0 0 1 2 2v11.8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2Z"/>',
    "check": '<path d="M20 6.5 9.5 17 4 11.5"/>',
    "alert": '<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5"/><path d="M12 16.5h.01"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 16.5V11"/><path d="M12 7.5h.01"/>',
    "code": '<path d="m16 18 6-6-6-6"/><path d="m8 6-6 6 6 6"/>',
    "play": '<circle cx="12" cy="12" r="9"/><path d="m10 8.4 6 3.6-6 3.6Z"/>',
    "briefcase": (
        '<rect x="2.5" y="7.5" width="19" height="13" rx="2.5"/>'
        '<path d="M16 20.5V5.5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v15"/>'
    ),
    "cpu": (
        '<rect x="4.5" y="4.5" width="15" height="15" rx="2.5"/>'
        '<rect x="9.5" y="9.5" width="5" height="5" rx="1"/>'
        '<path d="M9 2.5v2M15 2.5v2M9 19.5v2M15 19.5v2M2.5 9h2M2.5 15h2M19.5 9h2M19.5 15h2"/>'
    ),
    "globe": (
        '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/>'
        '<path d="M12 3a14 14 0 0 1 0 18 14 14 0 0 1 0-18Z"/>'
    ),
    "shield": '<path d="M12 21.5s8-3.8 8-9.5V5.5L12 2.5 4 5.5V12c0 5.7 8 9.5 8 9.5Z"/>',
    "brush": (
        '<path d="m14.5 3.5 6 6-6.6 6.6a3.9 3.9 0 0 1-5.5 0 3.9 3.9 0 0 1 0-5.5Z"/>'
        '<path d="M3.5 20.5c2.2 0 3.2-1 3.2-3"/>'
    ),
    "game": (
        '<rect x="2.5" y="7.5" width="19" height="11" rx="5"/>'
        '<path d="M8 11.5v3M6.5 13h3M16 12.5h.01M18.5 14.5h.01"/>'
    ),
    "book": (
        '<path d="M4 19.2A2.5 2.5 0 0 1 6.5 16.7H20"/>'
        '<path d="M6.5 2.5H20v18.5H6.5A2.5 2.5 0 0 1 4 18.5v-13.5A2.5 2.5 0 0 1 6.5 2.5Z"/>'
    ),
    "filter": '<path d="M3.5 5.5h17"/><path d="M6.5 12h11"/><path d="M10 18.5h4"/>',
    "tag": (
        '<path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0l-7.2-7.2A2 2 0 0 1 3 12V4a1 1 0 0 1 1-1h8a2 2 0 0 1 1.4.6l7.2 7.2a2 2 0 0 1 0 2.6Z"/>'
        '<path d="M7.2 7.2h.01"/>'
    ),
    "plus": '<path d="M12 5v14"/><path d="M5 12h14"/>',
    "upload": (
        '<path d="M12 16V4"/>'
        '<path d="m7 9 5-5 5 5"/>'
        '<path d="M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>'
    ),
    "translate": (
        '<path d="m5 8 6 6"/>'
        '<path d="m4 14 6-6 2-3"/>'
        '<path d="M2 5h12"/>'
        '<path d="M7 2h1"/>'
        '<path d="m22 22-5-10-5 10"/>'
        '<path d="M14 18h6"/>'
    ),
    "link": (
        '<path d="M9.5 14.5 14.5 9.5"/>'
        '<path d="M11 6.5 12.6 5a4.2 4.2 0 0 1 6 6l-1.6 1.5"/>'
        '<path d="M13 17.5 11.4 19a4.2 4.2 0 0 1-6-6L7 11.5"/>'
    ),
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7.5V12l3 2"/>',
    "layers": (
        '<path d="m12 2.8 9 4.7-9 4.7-9-4.7Z"/>'
        '<path d="m3 12.4 9 4.7 9-4.7"/><path d="m3 17 9 4.7 9-4.7"/>'
    ),
    "logo": (
        '<path d="m7.5 4.3 9 5.1"/>'
        '<path d="M20.5 8.5a2 2 0 0 0-1-1.7l-6.6-3.8a2 2 0 0 0-2 0L4.3 6.8a2 2 0 0 0-1 1.7v7.4a2 2 0 0 0 1 1.7l6.6 3.8a2 2 0 0 0 2 0l6.6-3.8a2 2 0 0 0 1-1.7Z"/>'
        '<path d="m4 7.8 8 4.6 8-4.6"/><path d="M12 21.4V12.4"/>'
    ),
}

_FILL_ICONS: dict[str, str] = {
    "star": '<path d="M12 2.6l2.9 6 6.6.9-4.8 4.6 1.2 6.5-5.9-3.2-5.9 3.2 1.2-6.5L2.5 9.5l6.6-.9Z"/>',
    "sparkle": '<path d="M12 2.2 14.3 9 21 11.3 14.3 13.6 12 20.4 9.7 13.6 3 11.3 9.7 9Z"/>',
    "dot": '<circle cx="12" cy="12" r="5"/>',
}

_cache: dict[tuple[str, str, int], QIcon] = {}


def _svg_bytes(name: str, color: str) -> bytes:
    if name in _FILL_ICONS:
        body = _FILL_ICONS[name]
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{color}" '
            f'stroke="{color}" stroke-width="1" stroke-linejoin="round">{body}</svg>'
        ).encode()
    body = _STROKE_ICONS.get(name) or _STROKE_ICONS["package"]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
        f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    ).encode()


def pixmap(name: str, color: str, size: int = 18, ratio: float = 2.0) -> QPixmap:
    px = max(8, int(size * ratio))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(_svg_bytes(name, color)))
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name: str, color: str, size: int = 18) -> QIcon:
    key = (name, color, size)
    cached = _cache.get(key)
    if cached is not None:
        return cached
    result = QIcon(pixmap(name, color, size))
    _cache[key] = result
    return result


def clear_cache() -> None:
    _cache.clear()
