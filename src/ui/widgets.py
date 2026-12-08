"""自绘控件：参数滑块行、直方图（含三个可拖三角）。"""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from ..model import (LevelsParams, fraction_to_gamma, gamma_to_fraction)
from . import theme


def np_to_qimage(rgb: np.ndarray) -> QImage:
    """numpy RGB → QImage（复制一份，避免缓冲区被回收）。"""
    data = np.ascontiguousarray(rgb, dtype=np.uint8)
    h, w = data.shape[:2]
    img = QImage(data.data, w, h, 3 * w, QImage.Format_RGB888)
    return img.copy()


class ParamRow(QWidget):
    """一行：标签 + 滑轨 + 手柄 + 数值框。

    marker_value 不为 None 时，滑轨上额外画一个小刻度（表示默认值的位置）。
    """

    valueChanged = Signal(float)

    def __init__(self, label: str, lo: float, hi: float, value: float,
                 decimals: int = 0, pos_from_value=None, value_from_pos=None,
                 marker_value: float | None = None, parent=None):
        super().__init__(parent)
        self.label = label
        self.lo, self.hi = lo, hi
        self.decimals = decimals
        self.marker_value = marker_value
        self._value = value
        self._to_pos = pos_from_value      # 值 → 0..1，非线性刻度用
        self._from_pos = value_from_pos    # 0..1 → 值
        self._dragging = False
        self.setFixedHeight(40)
        self.setMinimumWidth(220)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)

    # ---- 值 ----
    def value(self) -> float:
        return self._value

    def set_value(self, v: float, emit: bool = False) -> None:
        v = max(self.lo, min(self.hi, float(v)))
        if abs(v - self._value) < 1e-9:
            return
        self._value = v
        self.update()
        if emit:
            self.valueChanged.emit(v)

    def set_range(self, lo: float, hi: float) -> None:
        self.lo, self.hi = lo, max(hi, lo + 1e-6)
        self._value = max(self.lo, min(self.hi, self._value))
        self.update()

    # ---- 布局 ----
    def _track(self) -> QRectF:
        # 右侧留 76px：56px 数值框 + 16px 间隙 + 手柄半径，避免手柄压到数字
        return QRectF(96, self.height() / 2 - 1.5, self.width() - 96 - 76, 3)

    def _value_box(self) -> QRectF:
        return QRectF(self.width() - 56, self.height() / 2 - 10.5, 56, 21)

    def _ratio_of(self, value: float) -> float:
        if self._to_pos is not None:
            return max(0.0, min(1.0, float(self._to_pos(value))))
        span = max(1e-9, self.hi - self.lo)
        return max(0.0, min(1.0, (value - self.lo) / span))

    def _handle_x(self) -> float:
        t = self._track()
        return t.left() + t.width() * self._ratio_of(self._value)

    # ---- 绘制 ----
    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(theme.font(theme.SIZE_BODY))
        p.setPen(theme.color(theme.SUB))
        p.drawText(QRectF(0, 0, 90, self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.label)

        t = self._track()
        p.setPen(Qt.NoPen)
        p.setBrush(theme.color("#E1E4E9"))
        p.drawRoundedRect(t, 1.5, 1.5)

        hx = self._handle_x()
        p.setBrush(theme.color(theme.ACCENT))
        p.drawRoundedRect(QRectF(t.left(), t.center().y() - 1.5, hx - t.left(), 3), 1.5, 1.5)

        # 默认值刻度：一条细竖线，方便看出偏离了多少
        if self.marker_value is not None:
            mx = t.left() + t.width() * self._ratio_of(self.marker_value)
            p.setPen(QPen(theme.color("#9CA3AF"), 1))
            p.drawLine(QPointF(mx, t.center().y() - 4), QPointF(mx, t.center().y() + 4))
            p.setPen(Qt.NoPen)

        p.setBrush(theme.color("#FFFFFF"))
        p.setPen(QPen(theme.color(theme.ACCENT), 2))
        p.drawEllipse(QPointF(hx, t.center().y()), 5.0, 5.0)

        box = self._value_box()
        p.setPen(Qt.NoPen)
        p.setBrush(theme.color("#F5F6F8"))
        p.drawRoundedRect(box, 4, 4)
        p.setPen(theme.color(theme.TEXT))
        p.setFont(theme.font(theme.SIZE_SMALL))
        p.drawText(box.adjusted(0, 0, -7, 0), Qt.AlignVCenter | Qt.AlignRight,
                   f"{self._value:.{self.decimals}f}")

    # ---- 交互 ----
    def _apply_x(self, x: float) -> None:
        t = self._track()
        ratio = 0.0 if t.width() <= 0 else (x - t.left()) / t.width()
        ratio = max(0.0, min(1.0, ratio))
        if self._from_pos is not None:
            value = float(self._from_pos(ratio))
        else:
            value = self.lo + (self.hi - self.lo) * ratio
        self.set_value(value, emit=True)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._apply_x(event.position().x())

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._dragging:
            self._apply_x(event.position().x())

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._dragging = False


class HistogramWidget(QWidget):
    """直方图 + 黑白场渐变条 + 三个可拖三角。"""

    paramsChanged = Signal(object)   # LevelsParams
    dragFinished = Signal()

    MARGIN = 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hist = np.zeros(256, dtype=np.float64)
        self._params = LevelsParams()
        self._drag: str | None = None
        self.setMinimumHeight(210)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

    def set_histogram(self, hist: np.ndarray) -> None:
        h = np.asarray(hist, dtype=np.float64)
        peak = float(h.max()) if h.size else 0.0
        self._hist = h / peak if peak > 0 else h
        self.update()

    def params(self) -> LevelsParams:
        return self._params

    def set_params(self, params: LevelsParams) -> None:
        if params != self._params:
            self._params = params
            self.update()

    # ---- 几何 ----
    def _bar_rect(self) -> QRectF:
        return QRectF(0, 0, self.width(), max(40.0, self.height() - 56.0))

    def _strip(self) -> QRectF:
        return QRectF(self.MARGIN, self.height() - 46, self.width() - 2 * self.MARGIN, 12)

    def _x_for(self, value: float) -> float:
        s = self._strip()
        return s.left() + s.width() * max(0.0, min(255.0, value)) / 255.0

    def _gamma_fraction(self) -> float:
        # 与 Photoshop 的中间三角一致：γ 越大越靠左（左 = 提亮）
        return 0.5 ** self._params.gamma

    def _gamma_x(self) -> float:
        b = self._params.black / 255.0
        w = self._params.white / 255.0
        s = self._strip()
        return s.left() + s.width() * (b + (w - b) * self._gamma_fraction())

    # ---- 绘制 ----
    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        box = self._bar_rect()
        p.setPen(Qt.NoPen)
        p.setBrush(theme.color("#17191D"))
        p.drawRoundedRect(box, 6, 6)

        if self._hist.size == 256:
            inner = box.adjusted(8, 8, -8, -8)
            p.setPen(QPen(theme.color("#262A31"), 1))
            for k in range(1, 4):
                x = inner.left() + inner.width() * k / 4
                p.drawLine(QPointF(x, inner.top()), QPointF(x, inner.bottom()))

            curve = []
            bins = 160
            idx = np.linspace(0, 255, bins).astype(int)
            for k, i in enumerate(idx):
                x = inner.left() + inner.width() * k / (bins - 1)
                y = inner.bottom() - inner.height() * float(self._hist[i])
                curve.append(QPointF(x, y))

            poly = [QPointF(inner.left(), inner.bottom())] + curve + \
                   [QPointF(inner.right(), inner.bottom())]
            p.setPen(Qt.NoPen)
            p.setBrush(theme.color("#4A5464"))
            p.drawPolygon(QPolygonF(poly))

            p.setPen(QPen(theme.color("#C2C9D3"), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawPolyline(QPolygonF(curve))

        # 渐变条
        s = self._strip()
        grad = QLinearGradient(s.left(), 0, s.right(), 0)
        grad.setColorAt(0.0, QColor("#000000"))
        grad.setColorAt(1.0, QColor("#FFFFFF"))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(grad))
        p.drawRoundedRect(s, 2, 2)

        # 三角
        for key, x, fill in (
            ("black", self._x_for(self._params.black), "#111111"),
            ("gamma", self._gamma_x(), "#7C8592"),
            ("white", self._x_for(self._params.white), "#FFFFFF"),
        ):
            tri = QPolygonF([QPointF(x, s.bottom() + 1),
                             QPointF(x - 6, s.bottom() + 13),
                             QPointF(x + 6, s.bottom() + 13)])
            p.setBrush(theme.color(fill))
            p.setPen(QPen(theme.color("#5B6470"), 1))
            p.drawPolygon(tri)

        # 数值
        p.setFont(theme.font(theme.SIZE_SMALL))
        p.setPen(theme.color(theme.SUB))
        fm = p.fontMetrics()
        items = [(self._x_for(self._params.black), f"{self._params.black:.0f}"),
                 (self._gamma_x(), f"{self._params.gamma:.2f}"),
                 (self._x_for(self._params.white), f"{self._params.white:.0f}")]
        widths = [fm.horizontalAdvance(t) for _, t in items]

        # 三个数字可能挤在一起（比如黑场 0、白场 8）：从左往右依次排开，互不重叠
        order = sorted(range(len(items)), key=lambda i: items[i][0])
        pos = [x for x, _ in items]
        for k in range(1, len(order)):
            prev, cur = order[k - 1], order[k]
            pos[cur] = max(pos[cur], pos[prev] + (widths[prev] + widths[cur]) / 2 + 6)
        overflow = pos[order[-1]] + widths[order[-1]] / 2 - (self.width() - 4)
        if overflow > 0:
            for i in order:
                pos[i] -= overflow
        under = widths[order[0]] / 2 + 2 - pos[order[0]]
        if under > 0:
            for i in order:
                pos[i] += under

        for i, (_, text) in enumerate(items):
            p.drawText(QRectF(pos[i] - 30, s.bottom() + 15, 60, 16),
                       Qt.AlignHCenter | Qt.AlignTop, text)

    # ---- 交互 ----
    def _hit(self, x: float) -> str | None:
        candidates = [("black", self._x_for(self._params.black)),
                      ("gamma", self._gamma_x()),
                      ("white", self._x_for(self._params.white))]
        best = min(candidates, key=lambda c: abs(c[1] - x))
        return best[0] if abs(best[1] - x) <= 9 else None

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._drag = self._hit(event.position().x())

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if not self._drag:
            self.setCursor(Qt.PointingHandCursor)
            return
        s = self._strip()
        ratio = max(0.0, min(1.0, (event.position().x() - s.left()) / max(1.0, s.width())))
        value = ratio * 255.0
        p = self._params
        if self._drag == "black":
            p = p.with_black(value)
        elif self._drag == "white":
            p = p.with_white(value)
        else:
            b = p.black / 255.0
            w = p.white / 255.0
            frac = (ratio - b) / max(1e-6, w - b)
            frac = max(0.0005, min(0.9995, frac))
            p = p.with_gamma(math.log(frac) / math.log(0.5))
        if p != self._params:
            self._params = p
            self.update()
            self.paramsChanged.emit(p)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._drag:
            self._drag = None
            self.dragFinished.emit()
