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
    """assets/ 的位置：源码运行时在项目根目录，打包后在 _internal 里。"""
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
    """把 currentColor 换成实际颜色并去掉 class，交由 QSvgRenderer 渲染。"""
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


def app_icon_pixmap(size: int) -> QPixmap | None:
    """取程序图标并缩放到指定尺寸。

    main.ico 的小尺寸帧是浅灰线条、大尺寸帧才是纯黑，所以这里统一从最大帧
    缩放下来，保证标题栏、任务栏等处清晰锐利（这是刻意保留的例外）。
    """
    icon = app_icon()
    if icon is None:
        return None
    best = None
    for candidate in (256, 128, 64, 48, 32, 24):
        pm = icon.pixmap(candidate, candidate)
        if not pm.isNull():
            best = pm
            break
    if best is None:
        return None
    if best.width() == size:
        return best
    return best.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
