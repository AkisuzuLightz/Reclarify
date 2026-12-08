"""把工作区里的 vendor/ 加入 sys.path。

依赖不走 pip（沙箱里 pip 写不了临时目录），而是由 tools/fetch_deps.py
把 wheel 解压到 vendor/。打包成 exe 后这一段没有副作用。
"""
from __future__ import annotations

import os
import sys


def ensure_vendor() -> bool:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    vendor = os.path.join(root, "vendor")
    if os.path.isdir(vendor) and vendor not in sys.path:
        sys.path.insert(0, vendor)
        return True
    return False


ensure_vendor()
