"""主窗口：状态机、三栏布局、拖放导入/导出、导出线程。"""
from __future__ import annotations

import os
import shutil

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QDrag, QImage, QLinearGradient,
                           QPainter, QPen, QPixmap, QPolygonF)
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QMainWindow, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

from ..exporter import (ExportCancelled, ExportResult, cleanup_session,
                        export_name_for, export_pdf, sweep_old_temp,
                        temp_output_path)
from ..imaging import analysis_image, apply_levels, auto_levels, histogram_luma, jpeg_bytes
from ..model import (LevelsParams, Project, load_project, project_path_for,
                     save_project)
from ..renderer import PdfDocument, PdfError, PdfPasswordError, open_pdf
from . import button_icons, theme
from .icons import title_logo_pixmap
from .canvas import Canvas
from .dialogs import (ExportProgress, choose, confirm_apply_all,
                      error as show_error,
                      info as show_info, success as show_success,
                      pending as show_pending, unsaved_choice)
from .levels_panel import LevelsPanel
from .thumb_panel import ThumbPanel
from .widgets import np_to_qimage

PREVIEW_DPI = 150.0
THUMB_DPI = 34.0
JPEG_QUALITY = 92
EXPORT_DPI = 300.0
HEADER_BUTTON_W = 120   # 顶栏按钮统一宽度
HEADER_TITLE_H = 32     # 顶栏大标题（title_pic.png）高度


# ---------------------------------------------------------------- 线程

class ThumbWorker(QThread):
    ready = Signal(int, object)

    def __init__(self, path: str, count: int, parent=None):
        super().__init__(parent)
        self.path = path
        self.count = count
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        try:
            doc = open_pdf(self.path)
        except PdfError:
            return
        try:
            for i in range(self.count):
                if self._stop:
                    break
                try:
                    self.ready.emit(i, np_to_qimage(doc.render(i, THUMB_DPI)))
                except Exception:  # noqa: BLE001
                    continue
        finally:
            doc.close()


class ExportWorker(QThread):
    progress = Signal(int, int)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, path: str, project: Project, out_path: str, parent=None):
        super().__init__(parent)
        self.path = path
        self.project = project
        self.out_path = out_path
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        doc = None
        try:
            doc = open_pdf(self.path)
            result = export_pdf(doc, self.project, self.out_path,
                                progress=lambda d, t: self.progress.emit(d, t),
                                cancel=lambda: self._cancel)
            self.succeeded.emit(result)
        except ExportCancelled:
            self.failed.emit("__cancelled__")
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
        finally:
            if doc is not None:
                doc.close()


# ---------------------------------------------------------------- 视图

class EmptyView(QWidget):
    activated = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_StyledBackground, False)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(theme.CANVAS))

        w, h = 380, 300
        rect = QRectF((self.width() - w) / 2, (self.height() - h) / 2 - 10, w, h)
        pen = QPen(QColor("#C7CDD6"), 2, Qt.DashLine)
        pen.setDashPattern([6, 5])
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, 12, 12)

        cx = rect.center().x()
        cy = rect.center().y() - 26
        p.setPen(QPen(QColor("#B6BDC8"), 4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx - 22, cy), QPointF(cx + 22, cy))
        p.drawLine(QPointF(cx, cy - 22), QPointF(cx, cy + 22))

        p.setPen(QColor(theme.TEXT))
        p.setFont(theme.font(theme.SIZE_TITLE, True))
        p.drawText(QRectF(rect.left(), cy + 58, w, 30), Qt.AlignHCenter, "拖入 PDF 开始")
        p.setPen(QColor(theme.SUB))
        p.setFont(theme.font(theme.SIZE_BODY))
        p.drawText(QRectF(rect.left(), cy + 94, w, 20), Qt.AlignHCenter,
                   "或点击右上角「打开 PDF」")

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.activated.emit()


class DragTile(QWidget):
    """可拖出的 PDF 图标。"""

    dragged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(116, 136)
        self.setCursor(Qt.OpenHandCursor)
        self._path: str | None = None
        self._press: QPointF | None = None

    def set_path(self, path: str) -> None:
        self._path = path
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(10, 8, 96, 120)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 26))
        p.drawRoundedRect(rect.adjusted(2, 5, 2, 5), 8, 8)
        p.setBrush(QColor("#FFFFFF"))
        p.setPen(QPen(QColor("#E0E3E8"), 1))
        p.drawRoundedRect(rect, 8, 8)

        p.setBrush(QColor(theme.DANGER))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(rect.left() + 12, rect.top() + 12, 34, 18), 3, 3)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(theme.font(theme.SIZE_SMALL, True))
        p.drawText(QRectF(rect.left() + 12, rect.top() + 12, 34, 18), Qt.AlignCenter, "PDF")

        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#D4D9E0"))
        for k, w in enumerate((68, 80, 58, 74, 46)):
            p.drawRect(QRectF(rect.left() + 12, rect.top() + 44 + k * 14, w, 4))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._press = event.position()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._press is None or not self._path:
            return
        if (event.position() - self._press).manhattanLength() < 8:
            return
        self._press = None
        drag = QDrag(self)
        mime = self._mime()
        drag.setMimeData(mime)
        drag.setPixmap(self.grab())
        drag.setHotSpot(event.position().toPoint())
        action = drag.exec(Qt.CopyAction)
        if action != Qt.IgnoreAction:
            self.dragged.emit()

    def _mime(self):
        from PySide6.QtCore import QMimeData
        mime = QMimeData()
        if self._path:
            mime.setUrls([QUrl.fromLocalFile(self._path)])
        return mime

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._press = None


class DoneView(QWidget):
    backRequested = Signal()
    openFolderRequested = Signal()
    openNewRequested = Signal()
    draggedOut = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addStretch(1)

        row = QHBoxLayout()
        row.addStretch(1)
        self.tile = DragTile()
        self.tile.dragged.connect(self.draggedOut)
        row.addWidget(self.tile)
        row.addStretch(1)
        lay.addLayout(row)

        self.title = QLabel("拖进任意文件夹即可保存")
        self.title.setFont(theme.font(theme.SIZE_TITLE, True))
        self.title.setAlignment(Qt.AlignCenter)
        lay.addSpacing(20)
        lay.addWidget(self.title)

        self.sub = QLabel("或点击「保存到…」选择位置，也可拖入新 PDF 开始新的编辑")
        self.sub.setFont(theme.font(theme.SIZE_BODY))
        self.sub.setStyleSheet(f"color: {theme.SUB};")
        self.sub.setAlignment(Qt.AlignCenter)
        lay.addSpacing(6)
        lay.addWidget(self.sub)

        self.open_new = QPushButton("打开新 PDF")
        self.open_new.setObjectName("ghost")
        self.open_new.setCursor(Qt.PointingHandCursor)
        self.open_new.setFocusPolicy(Qt.NoFocus)
        self.open_new.setFixedHeight(30)
        self.open_new.clicked.connect(self.openNewRequested)

        self.back = QPushButton("← 返回调整")
        self.back.setObjectName("ghost")
        self.back.setCursor(Qt.PointingHandCursor)
        self.back.setFocusPolicy(Qt.NoFocus)
        self.back.setFixedHeight(30)
        self.back.clicked.connect(self.backRequested)

        self.open_folder = QPushButton("打开临时文件夹")
        self.open_folder.setObjectName("ghost")
        self.open_folder.setCursor(Qt.PointingHandCursor)
        self.open_folder.setFocusPolicy(Qt.NoFocus)
        self.open_folder.setFixedHeight(30)
        self.open_folder.clicked.connect(self.openFolderRequested)

        links = QHBoxLayout()
        links.setSpacing(20)
        links.addStretch(1)
        links.addWidget(self.open_folder)
        links.addWidget(self.open_new)
        links.addWidget(self.back)
        links.addStretch(1)

        lay.addSpacing(24)
        lay.addLayout(links)
        lay.addStretch(1)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.CANVAS))

    def set_file(self, path: str) -> None:
        self.tile.set_path(path)


# ---------------------------------------------------------------- 主窗口

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Reclarify")
        # 启动即为最小尺寸；最小尺寸按“右栏不挤压”收紧（左栏 236 + 右栏 340 + 画布 380）
        self.setMinimumSize(980, 680)
        self.resize(self.minimumSize())
        self.setAcceptDrops(True)
        self.setStyleSheet(theme.STYLESHEET)
        self.setFont(theme.font(theme.SIZE_BODY))

        self.doc: PdfDocument | None = None
        self.project: Project | None = None
        self.current = 0
        self._raw: np.ndarray | None = None
        self._adjusted_rgb: np.ndarray | None = None
        self._thumb_worker: ThumbWorker | None = None
        self._export_worker: ExportWorker | None = None
        self._progress: ExportProgress | None = None
        self._output_path: str | None = None
        self._output_saved = False
        self._pending_params: LevelsParams | None = None
        self._thumb_gen = 0
        self._export_state = "idle"

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(25)
        self._preview_timer.timeout.connect(self._flush_preview)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(700)
        self._save_timer.timeout.connect(self._save_project)

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_header())

        self.stack = QStackedWidget()
        self.empty = EmptyView()
        self.empty.activated.connect(self.open_dialog)
        self.canvas = Canvas()
        self.thumbs = ThumbPanel()
        self.levels = LevelsPanel()
        self.editor = QWidget()
        ed = QHBoxLayout(self.editor)
        ed.setContentsMargins(0, 0, 0, 0)
        ed.setSpacing(0)
        ed.addWidget(self.thumbs)
        ed.addWidget(self.canvas, 1)
        ed.addWidget(self.levels)
        self.done = DoneView()

        for view in (self.empty, self.editor, self.done):
            self.stack.addWidget(view)
        root.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self._wire()
        self._show_empty()
        sweep_old_temp()

    # ---- 构建 ----
    def _build_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("header")
        header.setFixedHeight(52)
        header.setStyleSheet(
            f"#header {{ background: {theme.PANEL}; border-bottom: 1px solid {theme.BORDER}; }}")
        lay = QHBoxLayout(header)
        lay.setContentsMargins(24, 0, 24, 0)
        lay.setSpacing(8)

        # 大标题整体用 title_pic.png（文字标题不再显示；窗口标题栏仍叫 Reclarify）
        title_pm = title_logo_pixmap(HEADER_TITLE_H)
        if title_pm is not None:
            title = QLabel()
            title.setPixmap(title_pm)
            title.setFixedSize(title_pm.size())
            title.setStyleSheet("background: transparent;")
            title.setToolTip("Reclarify")
        else:
            title = QLabel("Reclarify")
            title.setFont(theme.font(theme.SIZE_TITLE, True))

        self.lbl_file = QLabel("")
        self.lbl_file.setFont(theme.font(theme.SIZE_BODY))
        self.lbl_file.setStyleSheet(f"color: {theme.SUB};")

        lay.addWidget(title)
        lay.addSpacing(6)
        lay.addWidget(self.lbl_file)
        lay.addStretch(1)

        self.btn_open = QPushButton("打开 PDF")
        self.btn_open.setObjectName("secondary")
        self.btn_open.setFixedSize(HEADER_BUTTON_W, 30)
        self.btn_open.setCursor(Qt.PointingHandCursor)
        self.btn_open.setFocusPolicy(Qt.NoFocus)

        self.btn_export = QPushButton("渲染 PDF")
        self.btn_export.setObjectName("primary")
        self.btn_export.setFixedSize(HEADER_BUTTON_W, 30)
        self.btn_export.setCursor(Qt.PointingHandCursor)
        self.btn_export.setFocusPolicy(Qt.NoFocus)
        self.btn_export.setEnabled(False)

        button_icons.attach(self.btn_open, button_icons.ICON_OPEN, 16)
        button_icons.attach(self.btn_export, button_icons.ICON_RENDER, 16)

        lay.addWidget(self.btn_open)
        lay.addWidget(self.btn_export)
        return header

    def _wire(self) -> None:
        self.btn_open.clicked.connect(self.open_dialog)
        self.btn_export.clicked.connect(self._on_export_clicked)
        self.thumbs.pageSelected.connect(self.select_page)
        self.canvas.pageStepRequested.connect(self._on_wheel_page_step)
        self.levels.paramsChanged.connect(self._on_params_changed)
        self.levels.paramsCommitted.connect(self._on_params_committed)
        self.levels.autoRequested.connect(self._on_auto)
        self.levels.resetRequested.connect(self._on_reset)
        self.levels.applyAllRequested.connect(self._on_apply_all)
        self.done.backRequested.connect(self._back_to_editor)
        self.done.openFolderRequested.connect(self._open_output_folder)
        self.done.openNewRequested.connect(self._open_new_from_done)
        self.done.draggedOut.connect(self._mark_output_saved)

    # ---- 状态 ----
    def _show_empty(self) -> None:
        self.stack.setCurrentWidget(self.empty)
        self.btn_export.setText("渲染 PDF")
        button_icons.attach(self.btn_export, button_icons.ICON_RENDER, 16)
        self.btn_export.setEnabled(True)
        self.btn_export.setVisible(False)   # 没有文档时不显示
        self.lbl_file.setText("")

    def _show_editor(self) -> None:
        self.stack.setCurrentWidget(self.editor)
        self.btn_export.setText("渲染 PDF")
        button_icons.attach(self.btn_export, button_icons.ICON_RENDER, 16)
        self.btn_export.setEnabled(True)
        self.btn_export.setVisible(True)

    def _show_done(self, path: str) -> None:
        self.done.set_file(path)
        self.stack.setCurrentWidget(self.done)
        self.btn_export.setText("保存到…")
        button_icons.attach(self.btn_export, button_icons.ICON_SAVE, 16)
        self.btn_export.setEnabled(True)
        self.btn_export.setVisible(True)
        self._output_saved = False

    # ---- 打开 ----
    def open_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "打开 PDF", "", "PDF 文件 (*.pdf)")
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> None:
        path = os.path.abspath(path)
        try:
            doc = open_pdf(path)
        except PdfPasswordError as exc:
            show_error(self, "无法打开", str(exc))
            return
        except PdfError as exc:
            show_error(self, "无法打开", str(exc))
            return

        # 新文件打开成功后再关旧的：打不开时不会把当前文档弄丢
        if self.doc is not None:
            self._close_document()

        self.doc = doc
        name = os.path.basename(path)
        self.lbl_file.setText("· " + self.lbl_file.fontMetrics().elidedText(
            name, Qt.ElideMiddle, 520))
        self.lbl_file.setToolTip(path)

        project = load_project(path)
        if project is not None and project.page_count == doc.page_count:
            self.project = project
        else:
            if os.path.exists(project_path_for(path)):
                show_pending(self, "参数已重置",
                             "源文件已变化，之前的参数无法套用，已重新开始。")
            st = os.stat(path)
            self.project = Project(path, st.st_size, st.st_mtime, doc.page_count)

        self.thumbs.build(doc.page_count)
        self.thumbs.refresh_modifiers(set(self.project.overrides))
        self._start_thumbnails(path, doc.page_count)
        self._show_editor()
        self.select_page(0)

    def _start_thumbnails(self, path: str, count: int) -> None:
        if self._thumb_worker is not None:
            self._thumb_worker.stop()
            self._thumb_worker.wait(1500)
            self._thumb_worker = None
        # 代际编号：旧线程排队中的信号不会污染新文档的缩略图
        self._thumb_gen += 1
        gen = self._thumb_gen
        worker = ThumbWorker(path, count, self)
        worker.ready.connect(lambda i, img, g=gen: self._on_thumb_ready(g, i, img))
        worker.finished.connect(lambda w=worker: self._thumb_finished(w))
        self._thumb_worker = worker
        worker.start()

    def _on_thumb_ready(self, generation: int, index: int, image) -> None:
        if generation == self._thumb_gen:
            self.thumbs.set_page_image(index, image)

    def _thumb_finished(self, worker) -> None:
        if self._thumb_worker is worker:
            self._thumb_worker = None

    def _close_document(self) -> None:
        if self._thumb_worker is not None:
            self._thumb_worker.stop()
            self._thumb_worker.wait(1500)
            self._thumb_worker = None
        if self.doc is not None:
            self.doc.close()
            self.doc = None
        self._raw = None
        self._adjusted_rgb = None
        self.canvas.clear()

    # ---- 页面 ----
    def select_page(self, index: int) -> None:
        if self.doc is None or self.project is None:
            return
        index = max(0, min(self.doc.page_count - 1, index))
        self.current = index

        self.thumbs.set_current(index)
        self.canvas.set_page_label(index, self.doc.page_count)
        self.levels.set_params(self.project.params_for(index))

        try:
            raw = self.doc.render(index, PREVIEW_DPI)
        except Exception as exc:  # noqa: BLE001
            show_error(self, "渲染失败", f"第 {index + 1} 页无法渲染：{exc}")
            return

        self._raw = raw
        self.levels.set_histogram(histogram_luma(analysis_image(raw)))
        self.canvas.set_hints_visible(True)
        self._refresh_preview(self.project.params_for(index))
        self._update_estimate()

    def _on_wheel_page_step(self, delta: int) -> None:
        if self.doc is None:
            return
        self.select_page(self.current + delta)

    def _refresh_preview(self, params: LevelsParams) -> None:
        if self._raw is None:
            return
        adjusted = apply_levels(self._raw, params)
        self._adjusted_rgb = adjusted
        raw_img = np_to_qimage(self._raw)
        adjusted_img = np_to_qimage(adjusted)
        # 每次都整体替换：翻页后“原图”也必须跟着换，否则空格显示的是旧页
        self.canvas.set_images(raw_img, adjusted_img)

    def _on_params_changed(self, params: LevelsParams) -> None:
        if self.project is None:
            return
        self.project.set_params(self.current, params)
        self.thumbs.set_modified(self.current, self.project.is_overridden(self.current))
        self._pending_params = params
        self._preview_timer.start()
        self._save_timer.start()

    def _flush_preview(self) -> None:
        if self._pending_params is None:
            return
        self._refresh_preview(self._pending_params)
        self._pending_params = None

    def _on_params_committed(self) -> None:
        self._update_estimate()
        self._save_timer.start()

    def _on_auto(self) -> None:
        if self._raw is None:
            return
        params = auto_levels(analysis_image(self._raw), gamma=self.levels.params().gamma)
        self.levels.set_params(params)
        self._on_params_changed(params)
        self._flush_preview()
        self._update_estimate()

    def _on_reset(self) -> None:
        if self.project is None:
            return
        self.project.clear_override(self.current)
        self.thumbs.set_modified(self.current, False)
        params = self.project.params_for(self.current)
        self.levels.set_params(params)
        self._refresh_preview(params)
        self._update_estimate()
        self._save_project()

    def _on_apply_all(self) -> None:
        if self.project is None:
            return
        overridden = len(self.project.overrides)
        if not confirm_apply_all(self, self.project.page_count, overridden):
            return
        self.project.apply_to_all(self.levels.params())
        self.thumbs.refresh_modifiers(set())
        self._save_project()

    # ---- 预计体积 ----
    def _update_estimate(self) -> None:
        if self.project is None:
            return
        mb = None
        if self._adjusted_rgb is not None:
            try:
                size = len(jpeg_bytes(self._adjusted_rgb, JPEG_QUALITY))
                scale = (EXPORT_DPI / PREVIEW_DPI) ** 2
                mb = size * scale * self.project.page_count / 1e6
            except Exception:  # noqa: BLE001
                mb = None
        self.levels.estimate.set_estimate(mb)

    # ---- 导出 ----
    def _on_export_clicked(self) -> None:
        if self.stack.currentWidget() is self.done:
            self._save_as()
        else:
            self.start_export()

    def start_export(self) -> None:
        try:
            self._start_export()
        except Exception as exc:  # noqa: BLE001
            from ..diag import log_exception
            log_exception("error.log", exc)
            self._export_state = "failed"
            self.btn_export.setText("渲染 PDF")
            self.btn_export.setEnabled(True)
            show_error(self, "渲染失败",
                       f"{type(exc).__name__}: {exc}",
                       "详细信息已写入 error.log（数据目录下）。")

    def _start_export(self) -> None:
        if self.doc is None or self.project is None:
            return
        self._save_project()
        # 上一次导出的临时文件已经用不上了，先清掉
        cleanup_session(self._output_path)

        try:
            out = temp_output_path(self.project.source_path)
        except PermissionError as exc:
            # 三个临时目录都写不了：退而求其次，让用户选一个保存位置
            from ..diag import log
            log("error.log", f"no writable temp dir: {exc}")
            out, _ = QFileDialog.getSaveFileName(
                self, "无法写入临时目录，请选择保存位置",
                export_name_for(self.project.source_path), "PDF 文件 (*.pdf)")
            if not out:
                self.btn_export.setText("渲染 PDF")
                self.btn_export.setEnabled(True)
                return

        self._output_path = out
        self._export_state = "running"
        self._output_saved = False

        self._progress = ExportProgress(self)
        self._progress.cancelled.connect(self._cancel_export)
        self._progress.show()
        self._progress.raise_()
        self._progress.activateWindow()

        # 快照：导出期间用户即便改了参数，输出也应当对应点下按钮那一刻
        snapshot = Project.from_dict(self.project.to_dict())
        worker = ExportWorker(self.project.source_path, snapshot, out, self)
        worker.progress.connect(self._progress.set_page)
        worker.succeeded.connect(self._export_done)
        worker.failed.connect(self._export_failed)
        self._export_worker = worker
        self.btn_export.setText("正在渲染…")
        self.btn_export.setEnabled(False)
        worker.start()

    def _cancel_export(self) -> None:
        if self._export_worker is not None:
            self._export_worker.cancel()

    def _export_done(self, result: ExportResult) -> None:
        if self._progress is not None:
            self._progress.close()
            self._progress = None
        self._export_worker = None
        self.btn_export.setEnabled(True)
        self._export_state = "ok"
        self._show_done(result.path)
        if result.skipped:
            pages = "、".join(str(i + 1) for i in result.skipped[:12])
            more = " 等" if len(result.skipped) > 12 else ""
            show_error(
                self, "部分页面未渲染",
                f"第 {pages}{more} 页渲染失败，已跳过。",
                f"输出文件共 {result.pages} 页，比源文件少 {len(result.skipped)} 页。")

    def _export_failed(self, message: str) -> None:
        if self._progress is not None:
            self._progress.close()
            self._progress = None
        self._export_worker = None
        self.btn_export.setEnabled(True)
        if message != "__cancelled__":
            self._export_state = "failed"
        if message == "__cancelled__":
            self.btn_export.setText("渲染 PDF")
            return
        self.btn_export.setText("渲染 PDF")
        from ..diag import log
        log("error.log", f"export failed: {message}")
        show_error(self, "渲染失败", message, "详细信息已写入 error.log（数据目录下）。")

    def _mark_output_saved(self) -> None:
        self._output_saved = True

    def _save_as(self) -> bool:
        if not self._output_path or not os.path.exists(self._output_path):
            return False
        suggested = export_name_for(self.project.source_path if self.project else "output.pdf")
        path, _ = QFileDialog.getSaveFileName(self, "保存 PDF", suggested, "PDF 文件 (*.pdf)")
        if not path:
            return False
        return self._copy_output(path)

    def _copy_output(self, path: str) -> bool:
        try:
            shutil.copy2(self._output_path, path)
        except OSError as exc:
            from ..model import app_data_dir
            fallback = os.path.join(app_data_dir(), "output")
            detail = f"{type(exc).__name__}: {exc}"
            if isinstance(exc, PermissionError):
                detail += ("\n\n常见原因：目标文件夹被安全策略保护，"
                           "或者文件正被别的程序占用。")
            action = choose(
                self, "保存失败", f"无法写入：\n{path}", detail,
                [("retry", "重试", "primary"),
                 ("alt", "存到数据目录", "secondary"),
                 ("cancel", "取消", "secondary")])
            if action == "retry":
                return self._copy_output(path)
            if action == "alt":
                try:
                    os.makedirs(fallback, exist_ok=True)
                    target = os.path.join(fallback, os.path.basename(path))
                    shutil.copy2(self._output_path, target)
                except OSError as exc2:
                    show_error(self, "仍然失败", str(exc2))
                    return False
                self._output_saved = True
                show_success(self, "已保存", f"已保存到\n{target}")
                return True
            return False
        self._output_saved = True
        show_success(self, "已保存", f"已保存到\n{path}")
        return True

    def _back_to_editor(self) -> None:
        self._show_editor()

    def _open_output_folder(self) -> None:
        if self._output_path and os.path.exists(self._output_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self._output_path)))

    def _open_new_from_done(self) -> None:
        """完成态直接打开新 PDF：先把未保存的结果处理掉，避免悄悄丢弃。"""
        if self._has_unsaved_output():
            choice = unsaved_choice(self)
            if choice == "cancel":
                return
            if choice == "save" and not self._save_as():
                return
        cleanup_session(self._output_path)
        self._output_path = None
        self.open_dialog()

    # ---- 存档 ----
    def _save_project(self) -> None:
        if self.project is None:
            return
        try:
            save_project(self.project)
        except OSError:
            pass

    # ---- 拖放 ----
    @staticmethod
    def _pdf_from_mime(mime) -> str | None:
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            if url.isLocalFile() and url.toLocalFile().lower().endswith(".pdf"):
                return url.toLocalFile()
        return None

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if self._pdf_from_mime(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if self._pdf_from_mime(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        path = self._pdf_from_mime(event.mimeData())
        if path:
            event.acceptProposedAction()
            self.open_path(path)

    # ---- 键盘 ----
    def keyPressEvent(self, event) -> None:  # noqa: N802
        if self.doc is None:
            return super().keyPressEvent(event)
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self.canvas.set_show_original(True)
            event.accept()
            return
        if event.key() in (Qt.Key_PageDown, Qt.Key_Down):
            self.select_page(self.current + 1)
            event.accept()
            return
        if event.key() in (Qt.Key_PageUp, Qt.Key_Up):
            self.select_page(self.current - 1)
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self.canvas.set_show_original(False)
            event.accept()
            return
        super().keyReleaseEvent(event)

    # ---- 关闭 ----
    def _has_unsaved_output(self) -> bool:
        return bool(self._output_path and not self._output_saved
                    and os.path.exists(self._output_path))

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._has_unsaved_output():
            choice = unsaved_choice(self)
            if choice == "cancel":
                event.ignore()
                return
            if choice == "save" and not self._save_as():
                event.ignore()
                return

        self._save_project()
        if self._export_worker is not None:
            self._export_worker.cancel()
            if not self._export_worker.wait(5000):
                self._export_worker.terminate()
                self._export_worker.wait(1000)
        if self._thumb_worker is not None:
            self._thumb_worker.stop()
            if not self._thumb_worker.wait(3000):
                self._thumb_worker.terminate()
                self._thumb_worker.wait(1000)
        self._close_document()
        # 退出时删掉本次导出的临时目录；已经复制/拖出去的文件不受影响
        cleanup_session(self._output_path)
        self._output_path = None
        super().closeEvent(event)
