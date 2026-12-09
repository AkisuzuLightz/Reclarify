"""图标加载：SVG → 染色 → 多尺寸 QIcon。

不依赖资源文件和 QtSvg 以外的模块。assets/ 由构建脚本一起打包。
"""
from __future__ import annotations

import os
import re

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_ASSETS: str | None = None


def assets_dir() -> str:
    """assets 目录：源码运行时在项目根目录，打包后在 _internal 里。"""
    global _ASSETS
    if _ASSETS is not None:
        return _ASSETS

    import sys
    candidates: list[str] = []
    here = os.path.dirname(os.path.abspath(__file__))               # .../reclarify/ui
    candidates.append(os.path.join(os.path.dirname(os.path.dirname(here)), "assets"))
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
        candidates.append(os.path.join(base, "_internal", "assets"))
        candidates.append(os.path.join(getattr(sys, "_MEIPASS", ""), "assets"))
        candidates.append(os.path.join(base, "assets"))
    else:
        candidates.append(os.path.join(os.getcwd(), "assets"))

    for path in candidates:
        if path and os.path.isdir(path):
            _ASSETS = path
            return path
    _ASSETS = candidates[0]
    return _ASSETS


def icon_path(name: str) -> str | None:
    path = os.path.join(assets_dir(), "icons", f"{name}.svg")
    return path if os.path.exists(path) else None


def _colorize(data: bytes, color: str) -> bytes:
    # Replace currentColor with the target color, drop class attrs.
    text = data.decode("utf-8", "replace").replace("currentColor", color)
    return re.sub(r'\sclass="[^"]*"', "", text).encode("utf-8")


def render_pixmap(name: str, size: int, color: str) -> QPixmap | None:
    path = icon_path(name)
    if not path:
        return None
    try:
        with open(path, "rb") as fp:
            data = _colorize(fp.read(), color)
        renderer = QSvgRenderer(QByteArray(data))
        if not renderer.isValid():
            return None
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.Antialiasing)
        renderer.render(painter, QRectF(0, 0, size, size))
        painter.end()
        return pm
    except Exception:  # noqa: BLE001
        return None


def make_icon(name: str, color: str,
              sizes: tuple[int, ...] = (16, 20, 24, 32, 40, 48)) -> QIcon | None:
    icon = QIcon()
    added = False
    for size in sizes:
        pm = render_pixmap(name, size, color)
        if pm is not None and not pm.isNull():
            icon.addPixmap(pm)
            added = True
    return icon if added else None


def has_icon(name: str) -> bool:
    return icon_path(name) is not None


class IconCache:
    """按 (名称, 颜色) 缓存，避免重复解析 SVG。"""

    def __init__(self) -> None:
        self._cache: dict[tuple[str, str], QIcon | None] = {}

    def get(self, name: str, color: str) -> QIcon | None:
        key = (name, color)
        if key not in self._cache:
            self._cache[key] = make_icon(name, color)
        cached = self._cache[key]
        return cached


CACHE = IconCache()


def app_icon() -> QIcon | None:
    """程序图标：优先 assets/icons/main.ico，退回 assets/app/reclarify.png。"""
    candidates = [
        ("icons", "main.ico"),
        ("app", "reclarify.png"),
        ("app", "reclarify.ico"),
    ]
    for folder, name in candidates:
        path = os.path.join(assets_dir(), folder, name)
        if os.path.exists(path):
            icon = QIcon(path)
            if not icon.isNull():
                return icon
    return None


def title_logo_pixmap(height: int) -> QPixmap | None:
    """标题图：优先 assets/icons/logo.svg（矢量，清晰），退回 assets/pic/title_pic.png。

    SVG 没有固定像素尺寸，按目标高度和 viewBox 比例算出宽度后直接渲染，
    这样高 DPI 屏幕上也是锐利的。
    """
    svg_path = os.path.join(assets_dir(), "icons", "logo.svg")
    if os.path.exists(svg_path):
        try:
            with open(svg_path, "rb") as fp:
                data = fp.read()
            renderer = QSvgRenderer(QByteArray(data))
            if renderer.isValid():
                vb = renderer.viewBoxF()
                if vb.width() > 0 and vb.height() > 0:
                    width = max(1, int(round(height * vb.width() / vb.height())))
                else:
                    width = height * 3
                pm = QPixmap(width, height)
                pm.fill(Qt.transparent)
                painter = QPainter(pm)
                painter.setRenderHint(QPainter.Antialiasing)
                renderer.render(painter, QRectF(0, 0, width, height))
                painter.end()
                return pm
        except Exception:  # noqa: BLE001
            pass

    path = os.path.join(assets_dir(), "pic", "title_pic.png")
    if not os.path.exists(path):
        return None
    pm = QPixmap(path)
    if pm.isNull():
        return None
    return pm.scaledToHeight(height, Qt.SmoothTransformation)
