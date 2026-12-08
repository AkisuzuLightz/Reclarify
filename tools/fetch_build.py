"""下载打包用依赖（PyInstaller 及其依赖）到 vendor/。

用法： python tools/fetch_build.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fetch_deps import install  # noqa: E402

PACKAGES = [
    "pyinstaller",
    "pyinstaller-hooks-contrib",
    "altgraph",
    "packaging",
    "pefile",
    "pywin32-ctypes",
    "setuptools",
]


def main() -> int:
    for name in PACKAGES:
        print(name)
        try:
            version = install(name)
            print(f"  → {version}")
        except Exception as exc:  # noqa: BLE001
            print(f"  失败：{exc}")
            return 1
    print("完成。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
