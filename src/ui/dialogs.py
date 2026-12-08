"""应用内统一的对话框：信息、错误、确认、渲染进度，全部与主界面同一套配色和字号。"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QProgressBar,
                               QPushButton, QVBoxLayout, QWidget)

from . import theme
from .icons import CACHE

_BUTTONS = {
    "primary": "primary",
    "secondary": "secondary",
}


class MessageDialog(QDialog):
    """标题 + 图标 + 正文 + 可选细节 + 一排按钮。按钮顺序从左到右。

    kind 决定标题左侧的图标：warning / pending / 其他（不显示）。
    """

    _ICON_FOR_KIND = {"warning": "warning", "pending": "pending",
                      "confirm": "confirm"}

    def __init__(self, parent: QWidget | None, title: str, message: str,
                 detail: str = "", buttons: list[tuple[str, str, str]] | None = None,
                 kind: str = "info"):
        super().__init__(parent)
        self._choice: str | None = None
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(460)
        self.setMaximumWidth(600)
        self.setStyleSheet(f"QDialog {{ background: {theme.PANEL}; }}")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 18)
        lay.setSpacing(10)

        head_row = QHBoxLayout()
        head_row.setContentsMargins(0, 0, 0, 0)
        head_row.setSpacing(10)

        head = QLabel(title)
        head.setFont(theme.font(theme.SIZE_LARGE, True))
        head.setWordWrap(True)

        icon_label = QLabel()
        icon_label.setFixedSize(24, 24)
        icon_label.setAlignment(Qt.AlignCenter)
        icon_label.setStyleSheet("background: transparent;")
        icon_name = self._ICON_FOR_KIND.get(kind)
        if icon_name:
            icon = CACHE.get(icon_name, theme.TEXT)
            if icon is not None:
                icon_label.setPixmap(icon.pixmap(24, 24))

        # 图标和标题都垂直居中：图标恰好对齐标题首行的视觉中心
        head_row.addWidget(icon_label, 0, Qt.AlignVCenter)
        head_row.addWidget(head, 1, Qt.AlignVCenter)
        lay.addLayout(head_row)

        body = QLabel(message)
        body.setFont(theme.font(theme.SIZE_BODY))
        body.setWordWrap(True)
        lay.addWidget(body)

        if detail:
            note = QLabel(detail)
            note.setFont(theme.font(theme.SIZE_BODY))
            note.setStyleSheet(f"color: {theme.SUB};")
            note.setWordWrap(True)
            note.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lay.addWidget(note)

        lay.addSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addStretch(1)
        for key, text, style in (buttons or [("ok", "好的", "primary")]):
            btn = QPushButton(text)
            btn.setObjectName(_BUTTONS.get(style, "secondary"))
            btn.setFixedHeight(34)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.clicked.connect(lambda _=False, k=key: self._finish(k))
            row.addWidget(btn)
        lay.addLayout(row)

    def _finish(self, key: str) -> None:
        self._choice = key
        self.accept()

    def choice(self) -> str | None:
        return self._choice

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        parent = self.parent()
        if isinstance(parent, QWidget):
            geo = parent.window().geometry()
            self.move(geo.center().x() - self.width() // 2,
                      geo.center().y() - self.height() // 2)


def choose(parent: QWidget | None, title: str, message: str, detail: str,
           buttons: list[tuple[str, str, str]], kind: str = "info") -> str:
    dlg = MessageDialog(parent, title, message, detail, buttons, kind=kind)
    dlg.adjustSize()
    dlg.exec()
    return dlg.choice() or buttons[-1][0]


def info(parent: QWidget | None, title: str, message: str, detail: str = "") -> None:
    choose(parent, title, message, detail, [("ok", "好的", "primary")])


def success(parent: QWidget | None, title: str, message: str, detail: str = "") -> None:
    """成功提示，标题左侧显示 confirm 图标。"""
    choose(parent, title, message, detail, [("ok", "好的", "primary")], kind="confirm")


def error(parent: QWidget | None, title: str, message: str, detail: str = "") -> None:
    """报错弹窗，标题左侧显示 warning 图标。"""
    choose(parent, title, message, detail, [("ok", "知道了", "primary")], kind="warning")


def pending(parent: QWidget | None, title: str, message: str, detail: str = "") -> None:
    """需要用户决定/等待的提示，标题左侧显示 pending 图标。"""
    choose(parent, title, message, detail, [("ok", "好的", "primary")], kind="pending")


def confirm(parent: QWidget | None, title: str, message: str, detail: str = "",
            ok: str = "继续", cancel: str = "取消") -> bool:
    return choose(parent, title, message, detail,
                  [("ok", ok, "primary"), ("cancel", cancel, "secondary")],
                  kind="pending") == "ok"


def confirm_apply_all(parent: QWidget, total: int, overridden: int) -> bool:
    text = f"将把当前参数应用到全部 {total} 页"
    if overridden:
        text += f"，其中 {overridden} 页已有单独调整，会被覆盖"
    return confirm(parent, "应用到全部页", text + "。", "此操作无法撤销。", ok="继续")


def unsaved_choice(parent: QWidget) -> str:
    return choose(
        parent,
        "还有未保存的文件",
        "本次渲染的 PDF 尚未保存，若直接关闭，临时文件将被删除。",
        "",
        [("save", "保存到…", "primary"),
         ("close", "直接关闭", "secondary"),
         ("cancel", "取消", "secondary")],
        kind="pending",
    )


class ExportProgress(QDialog):
    """渲染进行中的弹窗：loading 图标 + 文字 + 进度条 + 取消。"""

    cancelled = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setWindowTitle("渲染")
        self.setWindowModality(Qt.WindowModal)
        self.setFixedWidth(400)
        self.setStyleSheet(f"QDialog {{ background: {theme.PANEL}; }}")

        self._total = 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 18)
        lay.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(12)
        self._icon = QLabel()
        self._icon.setFixedSize(28, 28)
        self._icon.setAlignment(Qt.AlignCenter)
        icon = CACHE.get("loading", theme.ACCENT)
        if icon is not None:
            self._icon.setPixmap(icon.pixmap(28, 28))
        title = QLabel("正在渲染")
        title.setFont(theme.font(theme.SIZE_LARGE, True))
        head.addWidget(self._icon, 0, Qt.AlignTop)
        head.addWidget(title, 1)
        lay.addLayout(head)

        self.label = QLabel("准备中……")
        self.label.setFont(theme.font(theme.SIZE_BODY))
        self.label.setStyleSheet(f"color: {theme.SUB};")
        lay.addWidget(self.label)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        lay.addWidget(self.bar)

        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.setObjectName("secondary")
        self.btn_cancel.setFixedHeight(30)
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setFocusPolicy(Qt.NoFocus)
        self.btn_cancel.clicked.connect(self._on_cancel)
        row.addWidget(self.btn_cancel)
        lay.addLayout(row)

        # loading 图标缓慢旋转
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._spin)
        self._timer.start(90)

    def _spin(self) -> None:
        icon = CACHE.get("loading", theme.ACCENT)
        if icon is None or not self.isVisible():
            return
        pix = icon.pixmap(28, 28)
        self._angle = (self._angle + 30) % 360
        rotated = QPixmap(pix.size())
        rotated.fill(Qt.transparent)
        painter = QPainter(rotated)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.translate(pix.width() / 2, pix.height() / 2)
        painter.rotate(self._angle)
        painter.translate(-pix.width() / 2, -pix.height() / 2)
        painter.drawPixmap(0, 0, pix)
        painter.end()
        self._icon.setPixmap(rotated)

    def _on_cancel(self) -> None:
        self.btn_cancel.setEnabled(False)
        self.label.setText("正在取消……")
        self.cancelled.emit()

    def set_page(self, done: int, total: int) -> None:
        self._total = total
        self.bar.setRange(0, max(1, total))
        self.bar.setValue(done)
        self.label.setText(f"第 {done} / {total} 页")

    def closeEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        super().closeEvent(event)
