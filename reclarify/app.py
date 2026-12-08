"""应用入口。"""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from . import APP_NAME
from .diag import install_excepthook, log, write_startup_snapshot
from .ui import theme
from .ui.main_window import MainWindow


def _selftest(argv: list[str]) -> int:
    """无界面自检：渲染并导出一个 PDF，结果写入临时目录的日志。

    打包后用它确认冻结的 exe 里 PyMuPDF / Pillow 是否都能正常工作：
        Reclarify.exe --selftest samples\\sample.pdf
    """
    import tempfile

    from .exporter import export_pdf
    from .model import LevelsParams, Project
    from .renderer import open_pdf

    pdf = next((a for a in argv[1:] if a.lower().endswith(".pdf")), None)
    log_path = os.path.join(tempfile.gettempdir(), "reclarify_selftest.log")
    lines: list[str] = []
    code = 0

    try:
        if not pdf or not os.path.isfile(pdf):
            raise RuntimeError(f"找不到 PDF：{pdf}")
        doc = open_pdf(pdf)
        try:
            project = Project(pdf, page_count=doc.page_count)
            project.set_params(0, LevelsParams(10, 240, 1.1))
            out = os.path.join(tempfile.gettempdir(), "reclarify_selftest.pdf")
            result = export_pdf(doc, project, out)
            lines.append(f"OK pages={result.pages} bytes={result.size_bytes} out={out}")
        finally:
            doc.close()
    except Exception as exc:  # noqa: BLE001
        lines.append(f"FAIL {exc!r}")
        code = 1

    with open(log_path, "w", encoding="utf-8") as fp:
        fp.write("\n".join(lines))
    return code


def _uitest(app: QApplication, window: MainWindow, argv: list[str]) -> int:
    """走完整界面流程跑一次导出，用于排查打包后“点导出没反应”。"""
    pdf = next((a for a in argv[1:] if a.lower().endswith(".pdf")), None)
    if not pdf or not os.path.isfile(pdf):
        log("uitest.log", f"no pdf: {pdf}")
        return 2

    # 无人值守：对话框一律不弹
    QMessageBox.critical = staticmethod(lambda *a, **k: None)
    QMessageBox.warning = staticmethod(lambda *a, **k: None)
    QMessageBox.information = staticmethod(lambda *a, **k: None)

    window.open_path(pdf)
    QTimer.singleShot(800, window.start_export)

    state = {"logged": False}

    def tick() -> None:
        if state["logged"]:
            return
        if window._export_state in ("ok", "failed"):
            state["logged"] = True
            out = window._output_path or ""
            size = os.path.getsize(out) if out and os.path.exists(out) else -1
            log("uitest.log", f"state={window._export_state} out={out} size={size}")
            app.quit()

    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(200)
    QTimer.singleShot(90000, app.quit)

    app.exec()
    if not state["logged"]:
        log("uitest.log", f"timeout state={window._export_state}")
        return 3
    return 0 if window._export_state == "ok" else 1


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    install_excepthook()
    write_startup_snapshot()

    if "--selftest" in argv:
        return _selftest(argv)

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setFont(theme.font(theme.SIZE_BODY))
    app.setStyleSheet(theme.STYLESHEET)

    from .ui.icons import app_icon
    icon = app_icon()
    if icon is not None:
        app.setWindowIcon(icon)

    window = MainWindow()
    window.show()

    if "--uitest" in argv:
        return _uitest(app, window, argv)

    for arg in argv[1:]:
        if os.path.isfile(arg) and arg.lower().endswith(".pdf"):
            window.open_path(arg)
            break

    return app.exec()
