"""把 PyMuPDF 与 PySide6 的 wheel 直接下载并解压到 vendor/。

沙箱环境下 pip 无法写临时目录，因此不用 pip。
用法： python tools/fetch_deps.py
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR = os.path.join(ROOT, "vendor")
CACHE = os.path.join(VENDOR, "_wheels")


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "reclarify-setup"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def pick_wheel(files: list[dict]) -> dict | None:
    def score(fn: str) -> int:
        s = 0
        if "win_amd64" in fn:
            s += 10
        if "abi3" in fn:
            s += 6
        if "cp312" in fn:
            s += 4
        if fn.endswith("-none-any.whl"):
            s += 1
        if "win32" in fn or "manylinux" in fn or "macosx" in fn:
            s -= 50
        return s

    wheels = [f for f in files if f["filename"].endswith(".whl")]
    wheels.sort(key=lambda f: score(f["filename"]), reverse=True)
    return wheels[0] if wheels else None


def download(url: str, dest: str) -> None:
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        print(f"  已缓存 {os.path.basename(dest)}")
        return
    print(f"  下载 {os.path.basename(dest)} ...")
    req = urllib.request.Request(url, headers={"User-Agent": "reclarify-setup"})
    with urllib.request.urlopen(req, timeout=300) as r, open(dest + ".part", "wb") as fp:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            fp.write(chunk)
            done += len(chunk)
    os.replace(dest + ".part", dest)
    print(f"    {os.path.getsize(dest) / 1e6:.1f} MB")


def install(name: str, version: str | None = None) -> str:
    meta = fetch_json(f"https://pypi.org/pypi/{name}/json")
    ver = version or meta["info"]["version"]
    files = meta["releases"].get(ver) or []
    wheel = pick_wheel(files)
    if not wheel:
        raise RuntimeError(f"{name} {ver} 没有可用的 wheel")
    dest = os.path.join(CACHE, wheel["filename"])
    download(wheel["url"], dest)
    with zipfile.ZipFile(dest) as zf:
        zf.extractall(VENDOR)
    print(f"  已解压到 vendor/")
    return ver


def main() -> int:
    os.makedirs(VENDOR, exist_ok=True)
    print("PyMuPDF")
    install("pymupdf")

    print("PySide6-Essentials")
    pyside_ver = install("PySide6-Essentials")
    print(f"  → PySide6 {pyside_ver}")

    print("shiboken6")
    install("shiboken6", pyside_ver)

    print("完成。vendor:", VENDOR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
