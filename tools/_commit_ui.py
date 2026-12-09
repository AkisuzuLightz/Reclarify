# -*- coding: utf-8 -*-
"""提交本轮改动。"""
import subprocess
import sys

ROOT = r"D:\Develop\Reclarify"
MSG = """UI: logo.svg title, start at minimum size, hint/zoom-bar overlap

- Title logo renders assets/icons/logo.svg (vector, crisp); PNG kept as fallback
- Window opens at minimum size; minimum reduced to 980x680 (right panel not squeezed)
- Bottom-left hints no longer overlapped by zoom bar at narrow widths
"""
sys.stdout.reconfigure(encoding="utf-8")

for args in (["git", "add", "-A"],
             ["git", "commit", "-m", MSG]):
    r = subprocess.run(args, cwd=ROOT, text=True, capture_output=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print("FAILED", args, r.stderr[:800])
        raise SystemExit(1)
    if r.stdout.strip():
        print(r.stdout.strip()[:400])

print(subprocess.run(["git", "log", "--oneline", "-1"], cwd=ROOT, text=True,
                     capture_output=True, encoding="utf-8").stdout.strip())
