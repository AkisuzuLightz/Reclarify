"""按钮图标：把 assets/icons 里的 SVG 挂到按钮上，并跟随主/次样式配色。"""
from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QPushButton

from . import theme
from .icons import CACHE

# 名称 → 图标（按钮原文案以注释保留，方便回退）
ICON_OPEN = "open"          # 打开 PDF
ICON_RENDER = "render"      # 渲染 PDF
ICON_SAVE = "save"          # 保存到…
ICON_AUTO = "auto"          # 自动
ICON_RESET = "reset"        # 重置本页
ICON_APPLY = "copy"         # 全部应用（叠放/复制）


def _color_for(button: QPushButton) -> str:
    return "#FFFFFF" if button.objectName() == "primary" else theme.TEXT


def attach(button: QPushButton, name: str, size: int = 16) -> None:
    """给按钮挂图标；资源缺失时静默跳过，保持纯文字。"""
    icon = CACHE.get(name, _color_for(button))
    if icon is None:
        return
    button.setIcon(icon)
    button.setIconSize(QSize(size, size))


def refresh(button: QPushButton, name: str, size: int = 16) -> None:
    """状态切换后重新加载（例如主按钮颜色变了）。"""
    attach(button, name, size)
