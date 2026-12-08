"""右侧参数面板：直方图 + 三个滑块 + 两组按钮 + 预计输出。"""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from ..model import GAMMA_MAX, GAMMA_MIN, LevelsParams
from . import button_icons, theme
from .widgets import HistogramWidget, ParamRow


class EstimateCard(QFrame):
    """预计输出：一行数值 + 一行估算说明。"""

    NOTE = "按当前页体积估算，可能有较大误差"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setStyleSheet(f"#card {{ background: #F7F8FA; border: 1px solid #EDEFF2;"
                           f" border-radius: 8px; }}")
        self.setFixedHeight(64)

        box = QVBoxLayout(self)
        box.setContentsMargins(16, 9, 16, 9)
        box.setSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.caption = QLabel("预计输出")
        self.caption.setFont(theme.font(theme.SIZE_BODY))
        self.caption.setStyleSheet(f"color: {theme.SUB};")
        self.value = QLabel("—")
        self.value.setFont(theme.font(theme.SIZE_BODY, True))
        top.addWidget(self.caption)
        top.addWidget(self.value)
        top.addStretch(1)
        box.addLayout(top)

        self.note = QLabel(self.NOTE)
        self.note.setFont(theme.font(theme.SIZE_BODY))
        self.note.setStyleSheet(f"color: {theme.MUTED};")
        box.addWidget(self.note)

    def set_estimate(self, megabytes: float | None) -> None:
        self.value.setText(f"约 {megabytes:.0f} MB" if megabytes else "—")


class LevelsPanel(QWidget):
    paramsChanged = Signal(object)
    paramsCommitted = Signal()
    autoRequested = Signal()
    resetRequested = Signal()
    applyAllRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("levelsPanel")
        self.setFixedWidth(340)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(
            f"#levelsPanel {{ background: {theme.PANEL};"
            f" border-left: 1px solid {theme.BORDER}; }}")
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)

        self._params = LevelsParams()
        self._syncing = False

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 24, 20, 24)
        root.setSpacing(0)

        self.histogram = HistogramWidget()
        self.histogram.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        root.addWidget(self.histogram, 2)

        root.addSpacing(20)
        self.row_black = ParamRow("黑场", 0.0, 254.0, 0.0, 0)
        self.row_gamma = ParamRow(
            "中间调", GAMMA_MIN, GAMMA_MAX, 1.00, 2,
            pos_from_value=lambda v: 0.5 ** v,
            value_from_pos=lambda p: math.log(max(p, 1e-6)) / math.log(0.5))
        self.row_white = ParamRow("白场", 1.0, 255.0, 255.0, 0)
        for row in (self.row_black, self.row_gamma, self.row_white):
            root.addWidget(row)
        root.addSpacing(16)

        actions = QHBoxLayout()
        actions.setSpacing(8)

        self.btn_auto = QPushButton("自动")
        self.btn_auto.setObjectName("secondary")
        self.btn_auto.setToolTip("按直方图自动定黑白场（0.3% / 99.7% 百分位）")
        self.btn_auto.setCursor(Qt.PointingHandCursor)
        self.btn_auto.clicked.connect(self.autoRequested)

        self.btn_reset = QPushButton("重置本页")
        self.btn_reset.setObjectName("secondary")
        self.btn_reset.setToolTip("清除本页的单独调整，恢复为全局参数")
        self.btn_reset.setCursor(Qt.PointingHandCursor)
        self.btn_reset.clicked.connect(self.resetRequested)

        self.btn_apply_all = QPushButton("全部应用")
        self.btn_apply_all.setObjectName("primary")
        self.btn_apply_all.setToolTip("把当前参数应用到全部页面，会覆盖已有的单页调整")
        self.btn_apply_all.setCursor(Qt.PointingHandCursor)
        self.btn_apply_all.clicked.connect(self.applyAllRequested)

        for btn in (self.btn_auto, self.btn_reset, self.btn_apply_all):
            btn.setFixedHeight(44)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            actions.addWidget(btn, 1)
        button_icons.attach(self.btn_auto, button_icons.ICON_AUTO, 14)
        button_icons.attach(self.btn_reset, button_icons.ICON_RESET, 14)
        button_icons.attach(self.btn_apply_all, button_icons.ICON_APPLY, 14)
        root.addLayout(actions)

        root.addStretch(1)
        self.estimate = EstimateCard()
        root.addWidget(self.estimate)

        # 联动
        self.histogram.paramsChanged.connect(self._from_histogram)
        self.histogram.dragFinished.connect(self.paramsCommitted)
        self.row_black.valueChanged.connect(lambda v: self._from_row("black", v))
        self.row_gamma.valueChanged.connect(lambda v: self._from_row("gamma", v))
        self.row_white.valueChanged.connect(lambda v: self._from_row("white", v))

    # ---- 外部接口 ----
    def params(self) -> LevelsParams:
        return self._params

    def set_params(self, params: LevelsParams) -> None:
        self._params = params
        self._syncing = True
        self._sync_widgets(params)
        self._syncing = False

    def _sync_widgets(self, params: LevelsParams) -> None:
        self.row_black.set_range(0.0, params.white - 8.0)
        self.row_white.set_range(params.black + 8.0, 255.0)
        self.histogram.set_params(params)
        self.row_black.set_value(params.black)
        self.row_gamma.set_value(params.gamma)
        self.row_white.set_value(params.white)

    def set_histogram(self, hist: np.ndarray) -> None:
        self.histogram.set_histogram(hist)

    def set_scanning_enabled(self, enabled: bool) -> None:
        for w in (self.histogram, self.row_black, self.row_gamma, self.row_white,
                  self.btn_auto, self.btn_reset, self.btn_apply_all):
            w.setEnabled(enabled)

    # ---- 内部 ----
    def _from_histogram(self, params: LevelsParams) -> None:
        if self._syncing:
            return
        self._syncing = True
        self._params = params
        self._sync_widgets(params)
        self._syncing = False
        self.paramsChanged.emit(params)

    def _from_row(self, which: str, value: float) -> None:
        if self._syncing:
            return
        p = self._params
        if which == "black":
            p = p.with_black(value)
        elif which == "gamma":
            p = p.with_gamma(value)
        else:
            p = p.with_white(value)
        self._params = p
        self._syncing = True
        self._sync_widgets(p)
        self._syncing = False
        self.paramsChanged.emit(p)
