"""生成一个用于开发和验证的示例 PDF（浅灰底 + 彩色元素，便于看色阶效果）。"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import reclarify  # noqa: E402,F401  把 vendor/ 放进 sys.path
import pymupdf  # noqa: E402

OUT = os.path.join(ROOT, "samples", "sample.pdf")


def build() -> str:
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    doc = pymupdf.open()
    for i in range(6):
        page = doc.new_page(width=595, height=842)  # A4
        # 浅灰底，模拟扫描件的灰底
        page.draw_rect(pymupdf.Rect(0, 0, 595, 842), color=None, fill=(0.86, 0.86, 0.84))

        page.insert_text((72, 92), "Reclarify sample document", fontsize=20,
                         fontname="hebo", color=(0.15, 0.15, 0.17))
        page.insert_text((72, 118), f"page {i + 1} / 6  -  levels demo", fontsize=10,
                         fontname="helv", color=(0.35, 0.35, 0.38))

        y = 160
        for k in range(14):
            width = [420, 440, 400, 380, 450, 430, 410, 300, 445, 420, 390, 440, 360, 430][k]
            page.draw_rect(pymupdf.Rect(72, y, 72 + width, y + 6),
                           color=None, fill=(0.55, 0.55, 0.55))
            y += 18

        # 彩色块与折线
        colors = [(0.23, 0.51, 0.96), (0.96, 0.62, 0.04), (0.06, 0.72, 0.51)]
        for k, c in enumerate(colors):
            page.draw_rect(pymupdf.Rect(80 + k * 70, 470, 130 + k * 70, 560),
                           color=None, fill=c)

        pts = [(340, 540), (380, 500), (420, 520), (460, 470), (500, 490)]
        for a, b in zip(pts, pts[1:]):
            page.draw_line(a, b, color=(0.94, 0.55, 0.23), width=3)

        # 印章
        page.draw_circle((470, 700), 46, color=(0.84, 0.27, 0.27), width=3)
        page.draw_circle((470, 700), 38, color=(0.84, 0.27, 0.27), width=1)

        page.insert_text((72, 780), "Generated for UI smoke tests.", fontsize=9,
                         fontname="helv", color=(0.4, 0.4, 0.4), rotate=0)

    doc.set_metadata({"title": "Reclarify sample", "author": "Reclarify"})
    doc.save(OUT, garbage=3, deflate=True)
    doc.close()
    return OUT


if __name__ == "__main__":
    print(build())
