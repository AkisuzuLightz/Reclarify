"""中间画布：预览、缩放（Ctrl+滚轮）、按住空格看原图。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QWidget)

from . import theme

MIN_ZOOM, MAX_ZOOM = 0.10, 4.00


class ZoomBar(QFrame):
    zoomOut = Signal()
    zoomIn = Signal()
    fitRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("zoombar")
        self.setStyleSheet(
            f"#zoombar {{ background: {theme.PANEL}; border: 1px solid {theme.BORDER};"
            f" border-radius: 17px; }}")
        self.setFixedHeight(34)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 16, 0)
        lay.setSpacing(2)

        self.btn_out = QPushButton("−")
        self.btn_in = QPushButton("+")
        for b in (self.btn_out, self.btn_in):
            b.setObjectName("zoomBtn")
            b.setFixedSize(24, 24)
            b.setCursor(Qt.PointingHandCursor)
        self.btn_out.clicked.connect(self.zoomOut)
        self.btn_in.clicked.connect(self.zoomIn)

        self.label = QLabel("100%")
        self.label.setFixedWidth(44)
        self.label.setFixedHeight(20)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setFont(theme.font(theme.SIZE_BODY))

        sep = QFrame()
        sep.setFixedSize(1, 14)
        sep.setStyleSheet(f"background: {theme.BORDER};")

        self.page = QLabel("1 / 1")
        self.page.setFixedHeight(20)
        self.page.setFont(theme.font(theme.SIZE_BODY))
        self.page.setStyleSheet(f"color: {theme.SUB}; background: transparent;")

        lay.addWidget(self.btn_out)
        lay.addWidget(self.label)
        lay.addWidget(self.btn_in)
        lay.addSpacing(6)
        lay.addWidget(sep)
        lay.addSpacing(8)
        lay.addWidget(self.page)

    def set_zoom(self, zoom: float) -> None:
        self.label.setText(f"{zoom * 100:.0f}%")

    def set_page(self, current: int, total: int) -> None:
        self.page.setText(f"{current + 1} / {total}")


class Canvas(QWidget):
    pageStepRequested = Signal(int)   # 滚轮翻页：+1 / -1

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_StyledBackground, False)

        self._raw: QImage | None = None
        self._adjusted: QImage | None = None
        self._show_original = False
        self._zoom = 1.0
        self._fit_mode = True
        self._pan = QPointF(0, 0)
        self._drag_from: QPointF | None = None
        self._drag_pan: QPointF | None = None
        self._wheel_accum = 0.0
        self._hints_visible = False

        self.zoom_bar = ZoomBar(self)
        self.zoom_bar.zoomOut.connect(lambda: self.zoom_at(self._zoom / 1.25))
        self.zoom_bar.zoomIn.connect(lambda: self.zoom_at(self._zoom * 1.25))
        self.zoom_bar.fitRequested.connect(self.fit)

    # ---- 图像 ----
    def set_images(self, raw: QImage, adjusted: QImage) -> None:
        first = self._raw is None
        self._raw = raw
        self._adjusted = adjusted
        if first:
            self._fit_mode = True
            self.fit()
        self.zoom_bar.set_zoom(self._zoom)
        self.update()

    def set_adjusted(self, adjusted: QImage) -> None:
        self._adjusted = adjusted
        self.update()

    def current_image(self) -> QImage | None:
        if self._raw is None:
            return None
        return self._raw if self._show_original else self._adjusted

    def set_show_original(self, show: bool) -> None:
        if self._show_original != show:
            self._show_original = show
            self.update()

    def set_page_label(self, current: int, total: int) -> None:
        self.zoom_bar.set_page(current, total)

    def set_hints_visible(self, visible: bool) -> None:
        if self._hints_visible != visible:
            self._hints_visible = visible
            self._reposition_zoom_bar()
            self.update()

    def _reposition_zoom_bar(self) -> None:
        bar = self.zoom_bar
        bar.adjustSize()
        bar_y = int(self.height() - bar.height() - 20)
        hints_w = self._hint_block_width() if self._hints_visible else 0
        left = hints_w + 8
        right = self.width() - 8
        span = right - left - bar.width()
        x = left + span / 2 if span > 0 else right - bar.width()
        bar.move(int(max(hints_w + 8, x)), bar_y)

    def clear(self) -> None:
        self._raw = None
        self._adjusted = None
        self._hints_visible = False
        self.update()

    # ---- 缩放 ----
    def fit(self) -> None:
        img = self._raw
        if img is None or img.isNull():
            return
        margin = 44
        avail_w = max(50, self.width() - margin * 2)
        avail_h = max(50, self.height() - margin * 2 - 32)
        self._zoom = max(MIN_ZOOM, min(MAX_ZOOM, min(avail_w / img.width(),
                                                       avail_h / img.height())))
        self._pan = QPointF((self.width() - img.width() * self._zoom) / 2,
                            (self.height() - img.height() * self._zoom) / 2 - 8)
        self._fit_mode = True
        if hasattr(self, "zoom_bar"):
            self.zoom_bar.set_zoom(self._zoom)
        self.update()

    def zoom_at(self, zoom: float, anchor: QPointF | None = None) -> None:
        img = self._raw
        if img is None:
            return
        zoom = max(MIN_ZOOM, min(MAX_ZOOM, zoom))
        if abs(zoom - self._zoom) < 1e-6:
            return
        anchor = anchor or QPointF(self.width() / 2, self.height() / 2)
        ix = (anchor.x() - self._pan.x()) / self._zoom
        iy = (anchor.y() - self._pan.y()) / self._zoom
        self._zoom = zoom
        self._pan = QPointF(anchor.x() - ix * zoom, anchor.y() - iy * zoom)
        self._fit_mode = False
        self.zoom_bar.set_zoom(zoom)
        self.update()

    # ---- 绘制 ----
    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.CANVAS))
        img = self.current_image()
        if img is None or img.isNull():
            return

        p.setRenderHint(QPainter.SmoothPixmapTransform)
        target = QRectF(self._pan.x(), self._pan.y(),
                        img.width() * self._zoom, img.height() * self._zoom)
        p.fillRect(target, QColor("#FFFFFF"))
        p.drawImage(target, img)

        p.setPen(QPen(QColor(0, 0, 0, 28), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(target.adjusted(-0.5, -0.5, 0.5, 0.5))
        self._paint_hints(p)

    HINTS = ("按住左键：拖动", "按住空格键：原图", "滚轮：翻页", "Ctrl + 滚轮：缩放")

    HINT_MARGIN = 20.0     # 说明文字左边距
    HINT_WIDTH = 150.0     # 说明文字区域宽度（用于给缩放条让位）
    HINT_BOTTOM = 16.0     # 距画布底部

    def _hint_block_width(self) -> float:
        """左下角说明区域占用的总宽度（含左右留白）。"""
        return self.HINT_MARGIN + self.HINT_WIDTH

    def _paint_hints(self, p: QPainter) -> None:
        if not self._hints_visible:
            return
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(theme.font(theme.SIZE_SMALL))
        fm = p.fontMetrics()
        line_h = fm.height() + 3
        x = self.HINT_MARGIN
        y = self.height() - self.HINT_BOTTOM - line_h * len(self.HINTS)
        p.setPen(theme.color(theme.MUTED))
        for text in self.HINTS:
            p.drawText(QRectF(x, y, self.HINT_WIDTH, line_h),
                       Qt.AlignLeft | Qt.AlignVCenter, text)
            y += line_h

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._fit_mode:
            self.fit()
        else:
            self._clamp_pan()
        bar = self.zoom_bar
        bar.adjustSize()
        bar_y = int(self.height() - bar.height() - 20)
        hints_w = self._hint_block_width() if self._hints_visible else 0
        # 在“说明文字右边 → 画布右边”之间居中；空间不够就贴右侧
        left = hints_w + 8
        right = self.width() - 8
        span = right - left - bar.width()
        x = left + span / 2 if span > 0 else right - bar.width()
        bar.move(int(max(hints_w + 8, x)), bar_y)

    def _clamp_pan(self) -> None:
        img = self._raw
        if img is None:
            return
        w = img.width() * self._zoom
        h = img.height() * self._zoom
        x = self._pan.x()
        y = self._pan.y()
        if w <= self.width():
            x = (self.width() - w) / 2
        else:
            x = min(0.0, max(self.width() - w, x))
        if h <= self.height():
            y = (self.height() - h) / 2
        else:
            y = min(0.0, max(self.height() - h, y))
        self._pan = QPointF(x, y)

    # ---- 交互 ----
    def wheelEvent(self, event) -> None:  # noqa: N802
        steps = event.angleDelta().y() / 120.0
        if event.modifiers() & Qt.ControlModifier:
            if abs(steps) < 0.01:
                return
            self.zoom_at(self._zoom * (1.2 ** steps), event.position())
            event.accept()
            return
        if abs(steps) < 0.01:
            return
        # 普通滚轮 = 翻页（累积到一格再翻，触控板不会一次翻好几页）
        self._wheel_accum += steps
        while self._wheel_accum >= 1.0:
            self._wheel_accum -= 1.0
            self.pageStepRequested.emit(+1)
        while self._wheel_accum <= -1.0:
            self._wheel_accum += 1.0
            self.pageStepRequested.emit(-1)
        event.accept()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self._raw is not None:
            self._drag_from = event.position()
            self._drag_pan = QPointF(self._pan)
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_from is not None and self._drag_pan is not None:
            delta = event.position() - self._drag_from
            self._pan = QPointF(self._drag_pan.x() + delta.x(), self._drag_pan.y() + delta.y())
            self._fit_mode = False
            self._clamp_pan()
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_from = None
        self._drag_pan = None
        self.unsetCursor()
