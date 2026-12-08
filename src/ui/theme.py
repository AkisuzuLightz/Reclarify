"""配色、字体与全局样式。"""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont

BG = "#F3F4F6"
PANEL = "#FFFFFF"
CANVAS = "#E9EBEF"
BORDER = "#E3E6EB"
TEXT = "#1F2329"
SUB = "#6B7280"
MUTED = "#9CA3AF"
ACCENT = "#2F6FE4"
ACCENT_HOVER = "#2559BE"
ACCENT_SOFT = "#EAF1FE"
ACCENT_DARK = "#1B4FA8"
HOVER = "#F5F6F8"
DANGER = "#D64545"

FONT_FAMILY = "Microsoft YaHei UI"

# 只有两档字号：18 用于标题与大数字，12 用于其余一切。
# 层级靠字重与颜色区分，不靠字号。
SIZE_LARGE = 18
SIZE_BODY = 12

# 兼容旧调用点
SIZE_TITLE = SIZE_LARGE
SIZE_SECTION = SIZE_LARGE
SIZE_SMALL = SIZE_BODY


def font(size: int = 12, bold: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(["Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "Arial"])
    f.setPixelSize(size)
    f.setBold(bold)
    return f


def color(value: str) -> QColor:
    return QColor(value)


STYLESHEET = f"""
QWidget {{
    color: {TEXT};
}}
QMainWindow, QDialog {{ background: {BG}; }}
QPushButton {{
    border-radius: 6px;
    padding: 0 14px;
}}
QPushButton#primary {{
    background: {ACCENT};
    color: #FFFFFF;
    border: none;
    font-weight: 600;
}}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: #C9D6EE; }}
QPushButton#secondary {{
    background: {PANEL};
    border: 1px solid #D6DAE1;
    color: {TEXT};
}}
QPushButton#secondary:hover {{ background: {HOVER}; }}
QPushButton#secondary:disabled {{ color: #B9BEC7; border-color: #E8EAEE; }}
QPushButton#ghost {{
    background: transparent;
    border: none;
    color: {ACCENT};
}}
QPushButton#ghost:hover {{ color: {ACCENT_HOVER}; }}
QPushButton#zoomBtn {{
    background: transparent;
    border: none;
    color: {SUB};
    font-size: 16px;
    padding: 0;
    border-radius: 12px;
}}
QPushButton#zoomBtn:hover {{ background: #F1F2F4; }}
QPushButton#link {{
    background: transparent;
    border: none;
    color: {MUTED};
    padding: 0;
}}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ width: 6px; background: transparent; margin: 0; }}
QScrollBar::handle:vertical {{ background: #C9CED6; border-radius: 3px; min-height: 40px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QProgressDialog {{ background: {PANEL}; }}
QProgressBar {{ border: 1px solid {BORDER}; border-radius: 4px; height: 10px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}
"""
