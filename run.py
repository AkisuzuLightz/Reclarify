"""开发期启动脚本： python run.py [file.pdf]

不安装成包也能直接跑；依赖在 vendor/ 里。
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from reclarify.app import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
