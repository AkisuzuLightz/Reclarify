# -*- coding: utf-8 -*-
"""提交：移除参数存档、恢复缩放条居中、最小窗口 1280x720。"""
import subprocess
import sys

ROOT = r"D:\Develop\Reclarify"
MSG = """Remove parameter persistence; center zoom bar; min window 1280x720

- Parameters are no longer saved between sessions: reopening a file always
  starts from defaults, so a badly edited file can be reset by reopening it.
- Revert the zoom-bar offset logic; keep it centered. Hint text may be
  partially covered at narrow widths, which is acceptable.
- Minimum window size set to 1280x720 (start at that size).
"""
sys.stdout.reconfigure(encoding="utf-8")

for args in (["git", "add", "-A"], ["git", "commit", "-m", MSG]):
    r = subprocess.run(args, cwd=ROOT, text=True, capture_output=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print("FAILED", args, r.stderr[:800])
        raise SystemExit(1)
    if r.stdout.strip():
        print(r.stdout.strip()[:400])

print(subprocess.run(["git", "log", "--oneline", "-1"], cwd=ROOT, text=True,
                     capture_output=True, encoding="utf-8").stdout.strip())
