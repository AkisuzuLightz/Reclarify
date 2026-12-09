# -*- coding: utf-8 -*-
"""提交：彻底删除参数存档代码；最小窗口 1080x720。"""
import subprocess
import sys

ROOT = r"D:\Develop\Reclarify"
MSG = """Remove parameter archive code entirely; min window 1080x720

- Delete save_project / load_project / project_path_for / projects_dir /
  source_matches / PROJECT_VERSION and their imports from model.py
- Project.to_dict/from_dict kept (used only for the export-time snapshot)
- Drop the archive round-trip unit test (24 tests remain)
- Minimum window size 1080x720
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
