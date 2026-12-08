"""左侧单列缩略图：页号、选中蓝框、已修改的折角。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget

from . import theme


class ThumbItem(QWidget):
    clicked = Signal(int)

    WIDTH = 198
    HEIGHT = 158
    THUMB_W = 104
    THUMB_H = 147
    THUMB_Y = 4

    def __init__(self, index: int, parent=None):
        super().__init__(parent)
        self.index = index
        self._image: QImage | None = None
        self._selected = False
        self._modified = False
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setCursor(Qt.PointingHandCursor)

    def set_image(self, image: QImage) -> None:
        self._image = image
        self.update()

    def set_selected(self, value: bool) -> None:
        if self._selected != value:
            self._selected = value
            self.update()

    def set_modified(self, value: bool) -> None:
        if self._modified != value:
            self._modified = value
            self.update()

    def _thumb_rect(self) -> QRectF:
        x = (self.WIDTH - self.THUMB_W) / 2 + 10
        return QRectF(x, self.THUMB_Y, self.THUMB_W, self.THUMB_H)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self._thumb_rect()

        if self._selected:
            p.setPen(QPen(theme.color(theme.ACCENT), 2))
            p.setBrush(theme.color(theme.ACCENT_SOFT))
            p.drawRoundedRect(r.adjusted(-4, -4, 4, 4), 7, 7)

        p.setPen(QPen(theme.color("#DDE1E7"), 1))
        p.setBrush(QColor("#FFFFFF"))
        p.drawRect(r)

        if self._image is not None and not self._image.isNull():
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(r, self._image)

        if self._modified:
            tr = r.topRight()
            p.setPen(Qt.NoPen)
            p.setBrush(theme.color(theme.ACCENT))
            p.drawPolygon(QPolygonF([tr + QPointF(-17, 0), tr, tr + QPointF(0, 17)]))

        p.setFont(theme.font(theme.SIZE_SMALL, self._selected))
        p.setPen(theme.color(theme.ACCENT if self._selected else theme.SUB))
        p.drawText(QRectF(0, r.top(), r.left() - 8, r.height()),
                   Qt.AlignRight | Qt.AlignVCenter, str(self.index + 1))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.index)


class ThumbPanel(QWidget):
    pageSelected = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(236)
        self._items: list[ThumbItem] = []
        self._current = -1

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 0)
        root.setSpacing(0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.container = QWidget()
        self.vbox = QVBoxLayout(self.container)
        self.vbox.setContentsMargins(0, 0, 6, 16)
        self.vbox.setSpacing(6)
        self.vbox.addStretch(1)
        self.scroll.setWidget(self.container)
        root.addWidget(self.scroll, 1)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.PANEL))
        p.setPen(QPen(theme.color(theme.BORDER), 1))
        p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())

    # ---- 内容 ----
    def build(self, page_count: int) -> None:
        for item in self._items:
            item.setParent(None)
            item.deleteLater()
        self._items.clear()
        self._current = -1
        for i in range(page_count):
            item = ThumbItem(i)
            item.clicked.connect(self.pageSelected)
            self.vbox.insertWidget(self.vbox.count() - 1, item)
            self._items.append(item)

    def set_page_image(self, index: int, image: QImage) -> None:
        if 0 <= index < len(self._items):
            self._items[index].set_image(image)

    def set_current(self, index: int) -> None:
        if self._current == index:
            return
        if 0 <= self._current < len(self._items):
            self._items[self._current].set_selected(False)
        self._current = index
        if 0 <= index < len(self._items):
            self._items[index].set_selected(True)
            self.scroll.ensureWidgetVisible(self._items[index], 0, 40)

    def set_modified(self, index: int, value: bool) -> None:
        if 0 <= index < len(self._items):
            self._items[index].set_modified(value)

    def refresh_modifiers(self, overridden: set[int]) -> None:
        for i, item in enumerate(self._items):
            item.set_modified(i in overridden)
