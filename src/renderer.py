"""PDF 打开与页面渲染（PyMuPDF）。"""
from __future__ import annotations

import math
import os

import numpy as np

try:  # 允许从源码目录运行时使用 vendor/
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    from . import _bootstrap  # noqa: F401
    import pymupdf as fitz

MAX_PIXELS = 200_000_000     # 单页像素上限，超过则自动降 dpi


class PdfError(RuntimeError):
    pass


class PdfPasswordError(PdfError):
    pass


class PdfDocument:
    """一个打开的 PDF。渲染是单线程的：fitz 的 Document 不保证线程安全。"""

    def __init__(self, path: str):
        self.path = os.path.abspath(path)
        try:
            self.doc = fitz.open(self.path)
        except Exception as exc:  # noqa: BLE001
            raise PdfError(f"无法打开 PDF：{exc}") from exc

        if self.doc.needs_pass:
            if not self.doc.authenticate(""):
                self.doc.close()
                raise PdfPasswordError("该 PDF 有密码保护，无法打开。")
        if self.doc.page_count == 0:
            self.doc.close()
            raise PdfError("这个 PDF 没有页面。")

        self.page_count = self.doc.page_count

    # ---- 几何 ----
    def page_size_pt(self, index: int) -> tuple[float, float]:
        rect = self.doc.load_page(index).rect
        return float(rect.width), float(rect.height)

    def effective_dpi(self, index: int, dpi: float) -> float:
        """页面过大时按像素上限等比降 dpi。"""
        w, h = self.page_size_pt(index)
        px = (w / 72.0 * dpi) * (h / 72.0 * dpi)
        if px <= MAX_PIXELS or px <= 0:
            return dpi
        return dpi * math.sqrt(MAX_PIXELS / px)

    # ---- 渲染 ----
    def render(self, index: int, dpi: float = 300.0) -> np.ndarray:
        """渲染为 HxWx3 的 uint8 RGB 数组。"""
        page = self.doc.load_page(index)
        dpi = self.effective_dpi(index, dpi)
        zoom = dpi / 72.0
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom),
                              colorspace=fitz.csRGB, alpha=False, annots=True)
        arr = np.frombuffer(pix.samples, dtype=np.uint8)
        arr = arr.reshape(pix.height, pix.width, pix.n)
        if pix.n != 3:
            arr = arr[..., :3]
        return np.ascontiguousarray(arr)

    def close(self) -> None:
        try:
            self.doc.close()
        except Exception:  # noqa: BLE001
            pass


def open_pdf(path: str) -> PdfDocument:
    return PdfDocument(path)
