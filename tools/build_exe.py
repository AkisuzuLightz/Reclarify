"""用 PyInstaller 打包成 dist/Reclarify/。

用法： python tools/build_exe.py
产物： dist/Reclarify/Reclarify.exe（onedir，启动比 onefile 快）
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR = os.path.join(ROOT, "vendor")

sys.path.insert(0, VENDOR)
sys.path.insert(0, ROOT)

import PyInstaller.__main__  # noqa: E402


def main() -> int:
    dist = os.path.join(ROOT, "dist")
    work = os.path.join(ROOT, "build")
    console = "--console" in sys.argv
    if "--lean" in sys.argv:
        dist = os.path.join(ROOT, "dist_lean")
        work = os.path.join(ROOT, "build_lean")
    if console:
        dist = os.path.join(ROOT, "dist_dbg")
        work = os.path.join(ROOT, "build_dbg")

    args = [
        os.path.join(ROOT, "run.py"),
        "--name", "Reclarify",
        "--noconfirm",
        "--clean",
        "--console" if console else "--windowed",
        "--paths", VENDOR,
        "--paths", ROOT,
        "--add-data", f"{os.path.join(ROOT, 'assets')}{os.pathsep}assets",
        "--hidden-import", "pymupdf.mupdf",
        "--hidden-import", "PySide6.QtSvg",
        # pymupdf 自带 ONNX 版面分析模型和开发用 .lib，渲染用不到
        "--exclude-module", "pymupdf.layout",
        "--exclude-module", "pymupdf4llm",
        "--exclude-module", "pandas",
        "--exclude-module", "openpyxl",
        "--exclude-module", "lxml",
        "--exclude-module", "yaml",
        "--distpath", dist,
        "--workpath", work,
        "--specpath", work,
    ]
    icon_file = os.path.join(ROOT, "assets", "icons", "main.ico")
    if os.path.exists(icon_file):
        args += ["--icon", icon_file]
    print("PyInstaller", " ".join(args), flush=True)
    PyInstaller.__main__.run(args)

    exe = os.path.join(dist, "Reclarify", "Reclarify.exe")
    if not os.path.exists(exe):
        print("打包失败：找不到", exe)
        return 1
    size = sum(os.path.getsize(os.path.join(dp, f))
               for dp, _, fs in os.walk(os.path.dirname(exe)) for f in fs)
    print(f"完成：{exe}")
    print(f"目录总大小：{size / 1e6:.0f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
