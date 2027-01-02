"""主题：调色板 + 全局 QSS。换肤走「冻结重绘 → 一次性 setStyleSheet → 解冻」三段式。"""

from __future__ import annotations

from string import Template

ACCENTS = {
    "green": {"dark": ("#2EA043", "#3FB950"), "light": ("#1F883D", "#1A7F37")},
    "blue": {"dark": ("#2F81F7", "#4C8DFF"), "light": ("#0969DA", "#0550AE")},
    "purple": {"dark": ("#8957E5", "#A371F7"), "light": ("#8250DF", "#6639BA")},
    "amber": {"dark": ("#C69026", "#DDA020"), "light": ("#9A6700", "#7D4E00")},
}

ACCENT_LABELS = {"green": "GitHub 绿", "blue": "深海蓝", "purple": "星云紫", "amber": "琥珀金"}

DARK = {
    "bg": "#0D1117",
    "sidebar": "#0A0D12",
    "surface": "#151A22",
    "surface_hover": "#1B222C",
    "surface_soft": "#11161D",
    "input_bg": "#0D1117",
    "border": "#252C37",
    "border_strong": "#39414E",
    "text": "#E6EDF3",
    "dim": "#9198A1",
    "muted": "#6B7381",
    "blue": "#4C8DFF",
    "blue_soft": "rgba(76, 141, 255, 0.14)",
    "danger": "#F85149",
    "danger_soft": "rgba(248, 81, 73, 0.14)",
    "warn": "#D29922",
    "ok": "#3FB950",
    "scroll": "#2B323D",
    "scroll_hover": "#3D4653",
    "hero_grad": (
        "qlineargradient(x1:0, y1:0, x2:1, y2:1,"
        " stop:0 #10202A, stop:0.5 #131A26, stop:1 #1B1627)"
    ),
    "card_grad": "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #171D26, stop:1 #151A22)",
}

LIGHT = {
    "bg": "#F1F4F8",
    "sidebar": "#FFFFFF",
    "surface": "#FFFFFF",
    "surface_hover": "#F2F5F9",
    "surface_soft": "#FAFBFC",
    "input_bg": "#FFFFFF",
    "border": "#DFE4EB",
    "border_strong": "#C4CBD6",
    "text": "#1B2027",
    "dim": "#5A6472",
    "muted": "#7D8896",
    "blue": "#1F6FEB",
    "blue_soft": "rgba(31, 111, 235, 0.10)",
    "danger": "#CF222E",
    "danger_soft": "rgba(207, 34, 46, 0.10)",
    "warn": "#9A6700",
    "ok": "#1F883D",
    "scroll": "#D3DAE3",
    "scroll_hover": "#B7C0CC",
    "hero_grad": (
        "qlineargradient(x1:0, y1:0, x2:1, y2:1,"
        " stop:0 #DFEAFB, stop:0.5 #EBF0FA, stop:1 #F2E8FA)"
    ),
    "card_grad": "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFFFF, stop:1 #FCFDFE)",
}


def make_palette(mode: str = "dark", accent: str = "green") -> dict[str, str]:
    base = dict(DARK if mode == "dark" else LIGHT)
    name = accent if accent in ACCENTS else "green"
    primary, hover = ACCENTS[name][mode if mode in ("dark", "light") else "dark"]
    base["accent"] = primary
    base["accent_hover"] = hover
    if mode == "dark":
        base["accent_soft"] = f"rgba({_rgb(primary)}, 0.16)"
        base["accent_border"] = f"rgba({_rgb(hover)}, 0.55)"
    else:
        base["accent_soft"] = f"rgba({_rgb(primary)}, 0.12)"
        base["accent_border"] = f"rgba({_rgb(primary)}, 0.45)"
    base["accent_text"] = "#FFFFFF" if mode == "dark" or name in ("green", "blue", "purple") else "#FFFFFF"
    base["mode"] = mode
    base["accent_name"] = name
    return base


def _rgb(hex_color: str) -> str:
    value = hex_color.lstrip("#")
    if len(value) != 6:
        return "46, 160, 67"
    return f"{int(value[0:2], 16)}, {int(value[2:4], 16)}, {int(value[4:6], 16)}"


_TEMPLATE = Template(
    """
* { outline: none; }

QWidget {
    color: $text;
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif;
    font-size: 13px;
}

/* ------------------------------ 对话框（无边框圆角） ------------------------------ */
QFrame#dialogCard {
    background-color: $surface;
    border: 1px solid $border_strong;
    border-radius: 14px;
}
QLabel#dialogTitle {
    color: $text;
    font-size: 17px;
    font-weight: 700;
}
QLabel#dialogText {
    color: $dim;
    font-size: 13px;
}
QLabel#updateTag {
    color: $ok;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
}

QToolTip {
    background-color: $surface_hover;
    color: $text;
    border: 1px solid $border_strong;
    border-radius: 8px;
    padding: 5px 9px;
    font-size: 12px;
}

/* ------------------------------ 窗口外壳 ------------------------------ */
QWidget#heroCarousel {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 14px;
}
QLabel#bannerTag {
    color: $ok;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
}
QLabel#bannerTitle {
    color: #FFFFFF;
    font-size: 22px;
    font-weight: 700;
}
QLabel#bannerSub {
    color: #C9D1D9;
    font-size: 12px;
}
QPushButton#bannerGo {
    background-color: rgba(255, 255, 255, 0.14);
    border: 1px solid rgba(255, 255, 255, 0.35);
    border-radius: 15px;
    color: #FFFFFF;
    font-size: 12px;
    padding: 0 14px;
}
QPushButton#bannerGo:hover {
    background-color: rgba(255, 255, 255, 0.26);
}
QLabel#bannerDot {
    border-radius: 4px;
    background-color: rgba(255, 255, 255, 0.35);
}
QLabel#bannerDot[active="true"] {
    background-color: #FFFFFF;
}
QPushButton#bannerArrow {
    background-color: rgba(1, 4, 9, 0.55);
    border: none;
    border-radius: 8px;
    color: #FFFFFF;
    font-size: 18px;
    padding: 0;
}
QPushButton#bannerArrow:hover {
    background-color: rgba(1, 4, 9, 0.8);
}

QFrame#windowRoot {
    background-color: $bg;
    border: 1px solid $border;
    border-radius: 14px;
}
QFrame#windowRoot[round="flat"] {
    border-radius: 0px;
}
QWidget#sidebarRoot[round="flat"] {
    border-top-left-radius: 0px;
    border-bottom-left-radius: 0px;
}
QWidget#titleBar[round="flat"] {
    border-top-right-radius: 0px;
}

QWidget#sidebarRoot {
    background-color: $sidebar;
    border-top-left-radius: 13px;
    border-bottom-left-radius: 13px;
}

QFrame#sidebarEdge {
    background-color: $border;
}

QLabel#brandTitle { font-size: 15px; font-weight: 700; color: $text; }
QLabel#brandSub { font-size: 11px; color: $muted; }

QPushButton#navBtn {
    background-color: transparent;
    border: none;
    border-radius: 10px;
    padding: 9px 12px 9px 20px;
    text-align: left;
    color: $dim;
    font-size: 13px;
}
QPushButton#navBtn:hover { background-color: $surface_hover; color: $text; }
QPushButton#navBtn[active="true"] {
    background-color: $accent_soft;
    color: $text;
    font-weight: 600;
}

QFrame#navActiveBar {
    background-color: $accent;
    border-radius: 2px;
}

/* ------------------------------ 标题栏 ------------------------------ */
QFrame#titleBar {
    background-color: transparent;
    border-bottom: 1px solid $border;
}
QLabel#pageTitle { font-size: 16px; font-weight: 700; }
QLabel#pageSub { font-size: 12px; color: $muted; }

QLineEdit#searchBox {
    background-color: $input_bg;
    border: 1px solid $border;
    border-radius: 10px;
    padding: 7px 12px;
    color: $text;
    font-size: 13px;
    selection-background-color: $blue;
}
QLineEdit#searchBox:focus { border: 1px solid $blue; background-color: $surface; }
QLineEdit#searchBox:disabled { color: $muted; }

QPushButton#winBtn {
    background-color: transparent;
    border: none;
    border-radius: 7px;
}
QPushButton#winBtn:hover { background-color: $surface_hover; }
QPushButton#winBtn[closeRole="true"]:hover { background-color: #E5484D; }

QPushButton#iconBtn {
    background-color: transparent;
    border: none;
    border-radius: 9px;
    padding: 6px;
}
QPushButton#iconBtn:hover { background-color: $surface_hover; }

/* ------------------------------ 按钮 ------------------------------ */
QPushButton#getBtn {
    background-color: $accent;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $accent, stop:1 $accent_hover);
    color: $accent_text;
    border: none;
    border-radius: 8px;
    padding: 6px 15px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#getBtn:hover { background-color: $accent_hover; }
QPushButton#getBtn[state="installed"] {
    background-color: transparent;
    color: $dim;
    border: 1px solid $border_strong;
}

QPushButton#primaryBtn {
    background-color: $accent;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $accent, stop:1 $accent_hover);
    color: $accent_text;
    border: none;
    border-radius: 10px;
    padding: 10px 18px;
    font-size: 13px;
    font-weight: 700;
}
QPushButton#primaryBtn:hover { background-color: $accent_hover; }
QPushButton#primaryBtn:disabled { background-color: $surface_hover; color: $muted; }

QPushButton#ghostBtn {
    background-color: $surface;
    color: $text;
    border: 1px solid $border;
    border-radius: 10px;
    padding: 9px 16px;
    font-size: 13px;
}
QPushButton#ghostBtn:hover { background-color: $surface_hover; border: 1px solid $border_strong; }

QPushButton#dangerGhost {
    background-color: $surface;
    color: $danger;
    border: 1px solid $border;
    border-radius: 10px;
    padding: 9px 16px;
    font-size: 13px;
}
QPushButton#dangerGhost:hover { background-color: $danger_soft; border: 1px solid $danger; }

QPushButton#linkBtn {
    background-color: transparent;
    border: none;
    color: $blue;
    padding: 3px 2px;
    font-size: 12px;
    text-align: left;
}
QPushButton#linkBtn:hover { color: $text; }

QPushButton#chip {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 15px;
    padding: 6px 15px;
    color: $dim;
    font-size: 12px;
}
QPushButton#chip:hover { color: $text; border: 1px solid $border_strong; }
QPushButton#chip[active="true"] {
    background-color: $accent_soft;
    border: 1px solid $accent_border;
    color: $accent_hover;
    font-weight: 700;
}

QPushButton#tabBtn {
    background-color: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 9px 2px;
    color: $dim;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#tabBtn:hover { color: $text; }
QPushButton#tabBtn[active="true"] {
    color: $text;
    border-bottom: 2px solid $accent;
}

QPushButton#dropdownBtn {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 9px;
    padding: 6px 30px 6px 12px;
    color: $dim;
    font-size: 12px;
    text-align: left;
}
QPushButton#dropdownBtn:hover { border: 1px solid $border_strong; color: $text; }

/* ------------------------------ 卡片 ------------------------------ */
QFrame#card {
    background-color: $card_grad;
    border: 1px solid $border;
    border-radius: 14px;
}
QFrame#card:hover { border: 1px solid $accent_border; background-color: $surface_hover; }
QFrame#card:hover QLabel#cardTitle { color: $accent_hover; }

QFrame#cardHoverLayer { background-color: transparent; border: none; }

QLabel#cardTitle { font-size: 14px; font-weight: 700; color: $text; }
QLabel#cardOwner { font-size: 11px; color: $muted; }
QLabel#cardDesc { font-size: 12px; color: $dim; }
QLabel#cardMeta { font-size: 11px; color: $muted; }
QLabel#cardLang { font-size: 11px; color: $dim; }

QFrame#skeletonCard {
    background-color: $surface_soft;
    border: 1px solid $border;
    border-radius: 14px;
}
QLabel#skeletonBlock { background-color: $surface_hover; border-radius: 6px; }

/* ------------------------------ 通用文本 ------------------------------ */
QLabel#sectionTitle { font-size: 15px; font-weight: 700; color: $text; }
QLabel#sectionSub { font-size: 12px; color: $muted; }
QLabel#hint { font-size: 12px; color: $muted; }
QLabel#wrap { font-size: 12px; color: $dim; }
QLabel#errorText { font-size: 13px; color: $danger; }
QLabel#emptyTitle { font-size: 15px; font-weight: 700; color: $dim; }
QLabel#statValue { font-size: 17px; font-weight: 700; color: $text; }
QLabel#statLabel { font-size: 11px; color: $muted; }
QLabel#heroTitle { font-size: 24px; font-weight: 800; color: $text; }
QLabel#heroSub { font-size: 13px; color: $dim; }
QLabel#detailTitle { font-size: 22px; font-weight: 800; color: $text; }
QLabel#detailOwner { font-size: 13px; color: $dim; }
QLabel#detailDesc { font-size: 13px; color: $dim; }

QLabel#pill {
    background-color: $surface_hover;
    color: $dim;
    border-radius: 7px;
    padding: 2px 7px;
    font-size: 11px;
}
QLabel#pill[platform="win"] { background-color: rgba(76, 141, 255, 0.16); color: $blue; }
QLabel#pill[platform="mac"] { background-color: rgba(163, 113, 247, 0.16); color: #A371F7; }
QLabel#pill[platform="linux"] { background-color: rgba(210, 153, 34, 0.18); color: $warn; }
QLabel#pill[tone="ok"] { background-color: rgba(63, 185, 80, 0.16); color: $ok; }
QLabel#pill[tone="warn"] { background-color: rgba(210, 153, 34, 0.16); color: $warn; }
QLabel#pill[tone="danger"] { background-color: $danger_soft; color: $danger; }

QFrame#hero {
    background-color: $hero_grad;
    border: 1px solid $border;
    border-radius: 16px;
}
QFrame#heroChip {
    background-color: rgba(255, 255, 255, 0.06);
    border: 1px solid $border;
    border-radius: 20px;
}

QFrame#groupCard {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 14px;
}
QLabel#groupTitle { font-size: 14px; font-weight: 700; color: $text; }
QLabel#groupDesc { font-size: 12px; color: $muted; }
QFrame#rowDivider { background-color: $border; }

/* 详情页：适配本机的推荐卡片 */
QFrame#deviceCard {
    background-color: $surface_soft;
    border: 1px solid $border;
    border-radius: 14px;
}
QLabel#deviceTitle { font-size: 14px; font-weight: 700; color: $ok; }
QFrame#softCard {
    background-color: $surface_hover;
    border: 1px solid $border;
    border-radius: 12px;
}

QLineEdit#field {
    background-color: $input_bg;
    border: 1px solid $border;
    border-radius: 9px;
    padding: 8px 11px;
    color: $text;
    font-size: 12px;
    selection-background-color: $blue;
}
QLineEdit#field:focus { border: 1px solid $blue; }

QComboBox#field {
    background-color: $input_bg;
    border: 1px solid $border;
    border-radius: 9px;
    padding: 7px 11px;
    color: $text;
    font-size: 12px;
}
QComboBox#field:hover { border: 1px solid $border_strong; }
QComboBox#field:focus { border: 1px solid $blue; }
QComboBox#field::drop-down {
    border: none;
    width: 24px;
}
QComboBox#field::down-arrow {
    image: none;
    width: 8px;
    height: 8px;
    margin-right: 10px;
    background-color: $muted;
    border-radius: 2px;
}
QComboBox#field QAbstractItemView {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 8px;
    color: $text;
    padding: 4px;
    selection-background-color: $surface_hover;
    selection-color: $text;
    outline: none;
}

QFrame#assetRow {
    background-color: $surface_soft;
    border: 1px solid $border;
    border-radius: 10px;
}
QFrame#assetRow:hover { border: 1px solid $border_strong; }

QFrame#releaseCard {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 12px;
}

/* ------------------------------ 滚动区 ------------------------------ */
QScrollArea { background-color: transparent; border: none; }
QScrollArea > QWidget > QWidget { background-color: transparent; }

QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px 1px 2px 0;
}
QScrollBar::handle:vertical {
    background-color: $scroll;
    border-radius: 4px;
    min-height: 32px;
}
QScrollBar::handle:vertical:hover { background-color: $scroll_hover; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; width: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }

QScrollBar:horizontal {
    background: transparent;
    height: 8px;
    margin: 0 2px 1px 2px;
}
QScrollBar::handle:horizontal {
    background-color: $scroll;
    border-radius: 4px;
    min-width: 32px;
}
QScrollBar::handle:horizontal:hover { background-color: $scroll_hover; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { height: 0; width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }

/* ------------------------------ 菜单 ------------------------------ */
QMenu {
    background-color: $surface;
    border: 1px solid $border_strong;
    border-radius: 10px;
    padding: 6px;
}
QMenu::item {
    padding: 7px 28px 7px 14px;
    border-radius: 7px;
    color: $text;
    font-size: 12px;
    background-color: transparent;
}
QMenu::item:selected { background-color: $surface_hover; }
QMenu::item:disabled { color: $muted; }
QMenu::separator { height: 1px; background-color: $border; margin: 5px 10px; }

/* ------------------------------ 其他 ------------------------------ */
QProgressBar {
    background-color: $surface_hover;
    border: none;
    border-radius: 3px;
    height: 6px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk { background-color: $accent; border-radius: 3px; }

QTextBrowser#readmeView {
    background-color: transparent;
    border: none;
    color: $dim;
    selection-background-color: $blue;
}

QStackedWidget { background-color: transparent; }
QDialog { background-color: $bg; }
QToolButton { border: none; background: transparent; }
"""
)


def build_qss(palette: dict[str, str]) -> str:
    return _TEMPLATE.substitute(palette)


def readme_html_style(palette: dict[str, str]) -> str:
    """QTextDocument 只支持 HTML 子集，这里用 inline style 控制排版。"""
    return f"""
      body {{ color: {palette['dim']}; font-size: 13px; }}
      h1 {{ color: {palette['text']}; font-size: 19px; font-weight: 700; margin: 16px 0 8px 0; }}
      h2 {{ color: {palette['text']}; font-size: 16px; font-weight: 700; margin: 14px 0 6px 0; }}
      h3 {{ color: {palette['text']}; font-size: 14px; font-weight: 700; margin: 12px 0 6px 0; }}
      h4, h5, h6 {{ color: {palette['text']}; font-size: 13px; font-weight: 700; margin: 10px 0 4px 0; }}
      p {{ margin: 6px 0; }}
      a {{ color: {palette['blue']}; text-decoration: none; }}
      code {{ color: {palette['text']}; background-color: {palette['surface_hover']}; }}
      ul, ol {{ margin: 4px 0; -qt-list-indent: 1; }}
      li {{ margin: 2px 0; }}
      pre {{ background-color: {palette['surface_soft']}; color: {palette['text']};
             padding: 8px; border: 1px solid {palette['border']}; }}
      blockquote {{ color: {palette['muted']}; }}
      table {{ border-collapse: collapse; }}
      th {{ background-color: {palette['surface_hover']}; color: {palette['text']}; padding: 4px 8px; }}
      td {{ padding: 4px 8px; border: 1px solid {palette['border']}; }}
      img {{ max-width: 100%; }}
      hr {{ color: {palette['border']}; }}
    """
