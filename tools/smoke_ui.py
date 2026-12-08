"""离屏冒烟测试：启动窗口、打开示例、调参数、截图。

QT_QPA_PLATFORM=offscreen，不需要真实桌面。
"""
from __future__ import annotations

import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import reclarify  # noqa: E402,F401  把 vendor/ 放进 sys.path
import numpy as np  # noqa: E402
from PySide6.QtGui import QFontDatabase  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from reclarify.imaging import analysis_image, histogram_luma  # noqa: E402
from reclarify.model import LevelsParams  # noqa: E402
from reclarify.ui import theme  # noqa: E402
from reclarify.ui.main_window import MainWindow  # noqa: E402

SHOTS = os.path.join(ROOT, "design")


def pump(app, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        guard_modal()
        time.sleep(0.008)


def guard_modal() -> None:
    """离屏环境下没人点按钮，遇到模态框直接关掉并记录。"""
    modal = QApplication.activeModalWidget()
    if modal is not None:
        print("modal dialog appeared:", modal.windowTitle(), flush=True)
        modal.close()


def main() -> int:
    os.makedirs(SHOTS, exist_ok=True)
    app = QApplication([])
    app.setStyleSheet(theme.STYLESHEET)
    app.setFont(theme.font(theme.SIZE_BODY))
    for path in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc"):
        if os.path.exists(path):
            QFontDatabase.addApplicationFont(path)

    win = MainWindow()
    win.resize(1440, 900)
    win.show()
    pump(app, 0.2)

    win.grab().save(os.path.join(SHOTS, "app_empty.png"))
    print("empty ok")

    sample = os.path.join(ROOT, "samples", "sample.pdf")
    win.open_path(sample)
    pump(app, 2.5)
    print("pages:", win.doc.page_count, "current:", win.current)
    hist = histogram_luma(analysis_image(win._raw))
    top = np.argsort(hist)[-5:][::-1]
    print("hist peaks:", [(int(i), int(hist[i])) for i in top], "sum", int(hist.sum()))
    win.grab().save(os.path.join(SHOTS, "app_editor.png"))

    params = LevelsParams(black=12, white=232, gamma=1.15)
    win.levels.set_params(params)
    win._on_params_changed(params)
    pump(app, 0.6)
    win.grab().save(os.path.join(SHOTS, "app_adjusted.png"))
    print("adjusted, overrides:", win.project.overridden_pages)

    # 最小窗口尺寸下的布局
    win.resize(1120, 720)
    pump(app, 0.6)
    win.grab().save(os.path.join(SHOTS, "app_small.png"))
    win.resize(1440, 900)
    pump(app, 0.5)

    win.select_page(2)
    pump(app, 0.8)
    win.grab().save(os.path.join(SHOTS, "app_page3.png"))
    print("page3 params:", win.levels.params())

    # 导出
    win.select_page(0)
    pump(app, 0.4)
    win.start_export()
    deadline = time.time() + 120
    while win._export_worker is not None and time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)
    pump(app, 0.6)
    win.grab().save(os.path.join(SHOTS, "app_done.png"))
    path = win._output_path
    print("export done:", path, os.path.getsize(path) if path and os.path.exists(path) else "MISSING")

    if path and os.path.exists(path):
        import pymupdf
        out = pymupdf.open(path)
        print("output pages:", out.page_count)
        for i in range(out.page_count):
            page = out.load_page(i)
            images = page.get_images(full=True)
            print(f"  p{i + 1}: size={page.rect.width:.1f}x{page.rect.height:.1f}"
                  f" images={len(images)} text={len(page.get_text().strip())}")
        out.close()

    # 应用到全部页（确认框在离屏环境里替换成直接同意）
    win._back_to_editor()
    pump(app, 0.3)
    import reclarify.ui.main_window as mw
    mw.confirm_apply_all = lambda *a, **k: True
    win._on_apply_all()
    pump(app, 0.3)
    print("after apply-all: overrides", win.project.overridden_pages,
          "global", win.project.global_params)

    # 空格对比
    win.canvas.set_show_original(True)
    same_as_raw = win.canvas.current_image() is not None
    win.canvas.set_show_original(False)
    print("space compare ok:", same_as_raw)

    # 空格对比：翻页后必须显示当页原图
    win.select_page(3)
    pump(app, 0.6)
    canvas = win.canvas
    canvas.set_show_original(True)
    pump(app, 0.2)
    original = canvas.current_image()
    shown = original.width() if original is not None else 0
    canvas.set_show_original(False)
    pump(app, 0.2)
    print("page5 raw size:", win._raw.shape[1], "canvas original width:", shown,
          "match:", shown == win._raw.shape[1])

    # 滚轮翻页
    before = win.current
    canvas.pageStepRequested.emit(+1)
    pump(app, 0.4)
    print("wheel page step:", before, "->", win.current)
    canvas.pageStepRequested.emit(-1)
    pump(app, 0.4)
    print("wheel back:", win.current)

    win.select_page(0)
    pump(app, 0.5)
    win.grab().save(os.path.join(SHOTS, "app_hints.png"))

    # 退出清理：关窗口后本次导出的临时目录应当被删掉
    print("unsaved prompt needed:", win._has_unsaved_output())
    win._mark_output_saved()
    print("unsaved prompt after save:", win._has_unsaved_output())
    temp_dir = os.path.dirname(win._output_path) if win._output_path else None
    win.close()
    app.processEvents()
    if temp_dir:
        print("temp cleaned on close:", not os.path.exists(temp_dir), temp_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
