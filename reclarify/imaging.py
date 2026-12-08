"""图像处理核心：色阶 LUT、只调亮度的应用、直方图、自动黑白场。

所有函数只依赖 numpy / Pillow，不涉及 PDF，方便单独测试。
"""
from __future__ import annotations

import io

import numpy as np
from PIL import Image

from .model import LevelsParams

LUMA_R, LUMA_G, LUMA_B = 0.299, 0.587, 0.114
ANALYSIS_LONG_SIDE = 1000


def luma(rgb: np.ndarray) -> np.ndarray:
    """BT.601 亮度，float32，范围 0-255。"""
    f = np.asarray(rgb, dtype=np.float32)
    return f[..., 0] * LUMA_R + f[..., 1] * LUMA_G + f[..., 2] * LUMA_B


def build_lut(params: LevelsParams) -> np.ndarray:
    """256 项查表：输入黑/白场与 Gamma 映射到 0-255。"""
    v = np.arange(256, dtype=np.float32)
    span = max(params.white - params.black, 1e-6)
    t = np.clip((v - params.black) / span, 0.0, 1.0)
    out = np.power(t, 1.0 / params.gamma) * 255.0
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def apply_levels(rgb: np.ndarray, params: LevelsParams, strip: int = 512) -> np.ndarray:
    """把色阶只作用在亮度上：算出 Y'，再按 Y'/Y 等比缩放 RGB。

    这样色度（色相与饱和度）保持不变。按行分块处理以压低内存峰值。
    """
    src = np.ascontiguousarray(rgb, dtype=np.uint8)
    if params.is_default:
        return src.copy()

    h = src.shape[0]
    lut = build_lut(params)
    out = np.empty_like(src)

    for y0 in range(0, h, strip):
        block = src[y0:y0 + strip].astype(np.float32)
        lum = block[..., 0] * LUMA_R + block[..., 1] * LUMA_G + block[..., 2] * LUMA_B
        idx = np.clip(np.rint(lum), 0, 255).astype(np.uint8)
        target = lut[idx].astype(np.float32)

        scale = np.zeros_like(lum)
        np.divide(target, lum, out=scale, where=lum > 0.5)
        block *= scale[..., None]
        np.clip(block, 0, 255, out=block)
        out[y0:y0 + strip] = block.astype(np.uint8)

    return out


def histogram_luma(rgb: np.ndarray) -> np.ndarray:
    """亮度直方图，256 桶。"""
    idx = np.clip(np.rint(luma(rgb)), 0, 255).astype(np.uint8)
    return np.bincount(idx.ravel(), minlength=256).astype(np.int64)


def auto_levels(rgb: np.ndarray,
                gamma: float = 1.0,
                low_pct: float = 0.3,
                high_pct: float = 99.7) -> LevelsParams:
    """按百分位掐掉两端，其余映射到全范围。Gamma 保持不变。"""
    hist = histogram_luma(rgb)
    total = int(hist.sum())
    if total == 0:
        return LevelsParams.coerce(gamma=gamma)

    cum = np.cumsum(hist)
    black = int(np.searchsorted(cum, total * low_pct / 100.0, side="left"))
    white = int(np.searchsorted(cum, total * high_pct / 100.0, side="left"))
    return LevelsParams.coerce(black=min(black, 254), white=max(white, 1), gamma=gamma)


def analysis_image(rgb: np.ndarray, long_side: int = ANALYSIS_LONG_SIDE) -> np.ndarray:
    """固定长边的降采样图，用于直方图与自动色阶——与窗口大小无关，结果可复现。"""
    h, w = rgb.shape[:2]
    if max(h, w) <= long_side:
        return np.asarray(rgb, dtype=np.uint8)
    scale = long_side / float(max(h, w))
    size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
    im = Image.fromarray(np.asarray(rgb, dtype=np.uint8), "RGB").resize(size, Image.LANCZOS)
    return np.asarray(im, dtype=np.uint8)


def jpeg_bytes(rgb: np.ndarray, quality: int = 92) -> bytes:
    """编码为 4:4:4 JPEG。彩色文字页用 4:2:0 会在字边出彩边。"""
    buf = io.BytesIO()
    Image.fromarray(np.asarray(rgb, dtype=np.uint8), "RGB").save(
        buf, format="JPEG", quality=quality, subsampling=0, optimize=True)
    return buf.getvalue()
