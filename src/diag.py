"""诊断日志：windowed 打包后没有控制台，异常只能落到文件里。"""
from __future__ import annotations

import os
import sys
import time
import traceback

from .model import app_data_dir, _is_writable_dir


def log_path(name: str) -> str:
    return os.path.join(app_data_dir(), name)


def log(name: str, text: str) -> None:
    try:
        os.makedirs(app_data_dir(), exist_ok=True)
        with open(log_path(name), "a", encoding="utf-8") as fp:
            fp.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {text}\n")
    except Exception:  # noqa: BLE001
        pass


def log_exception(name: str, exc: BaseException | None = None) -> None:
    if exc is None:
        text = traceback.format_exc()
    else:
        text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    log(name, "\n" + text)


def _integrity_level() -> str:
    """读取当前进程令牌的完整性级别（Low / Medium / High）。"""
    try:
        import ctypes
        from ctypes import wintypes

        adv = ctypes.WinDLL("advapi32", use_last_error=True)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                         ctypes.POINTER(wintypes.HANDLE)]
        adv.OpenProcessToken.restype = wintypes.BOOL
        adv.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                            wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        adv.GetTokenInformation.restype = wintypes.BOOL
        adv.GetSidSubAuthorityCount.argtypes = [ctypes.c_void_p]
        adv.GetSidSubAuthorityCount.restype = ctypes.POINTER(ctypes.c_ubyte)
        adv.GetSidSubAuthority.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        adv.GetSidSubAuthority.restype = ctypes.POINTER(wintypes.DWORD)

        token = wintypes.HANDLE()
        if not adv.OpenProcessToken(k32.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
            return "open-failed"

        size = wintypes.DWORD(0)
        adv.GetTokenInformation(token, 25, None, 0, ctypes.byref(size))  # TokenIntegrityLevel
        if size.value == 0:
            return "query-failed"
        buf = ctypes.create_string_buffer(size.value)
        if not adv.GetTokenInformation(token, 25, buf, size.value, ctypes.byref(size)):
            return "query-failed"

        sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
        count = adv.GetSidSubAuthorityCount(sid).contents.value
        rid = adv.GetSidSubAuthority(sid, count - 1).contents.value
        return {0x1000: "Low", 0x2000: "Medium", 0x3000: "High",
                0x4000: "System"}.get(rid, hex(rid))
    except Exception:  # noqa: BLE001
        return "error"


def write_startup_snapshot() -> None:
    """记录运行身份与各关键目录的可写性，排查“只能写自己目录”这类问题。"""
    try:
        elevated = False
        try:
            import ctypes
            elevated = bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:  # noqa: BLE001
            pass

        home = os.path.expanduser("~")
        probes = {
            "exe 目录": os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
            else os.path.dirname(os.path.abspath(sys.argv[0])),
            "桌面": os.path.join(home, "Desktop"),
            "文档": os.path.join(home, "Documents"),
            "用户目录": home,
            "TEMP": os.environ.get("TEMP", ""),
            "LOCALAPPDATA": os.environ.get("LOCALAPPDATA", ""),
            "数据目录": app_data_dir(),
        }
        lines = [
            f"exe={sys.executable}",
            f"frozen={getattr(sys, 'frozen', False)} admin={elevated} "
            f"integrity={_integrity_level()}",
            f"user={os.environ.get('USERDOMAIN')}\\{os.environ.get('USERNAME')} pid={os.getpid()}",
            f"cwd={os.getcwd()}",
        ]
        for name, path in probes.items():
            if not path:
                lines.append(f"{name}: <未设置>")
                continue
            lines.append(f"{name}: writable={_is_writable_dir(path)} path={path}")
        os.makedirs(app_data_dir(), exist_ok=True)
        with open(log_path("startup.log"), "w", encoding="utf-8") as fp:
            fp.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}]\n")
            fp.write("\n".join(lines) + "\n")
    except Exception:  # noqa: BLE001
        pass


def install_excepthook() -> None:
    """Qt 槽函数里未捕获的异常会走到这里。"""
    def hook(exc_type, exc, tb):
        try:
            os.makedirs(app_data_dir(), exist_ok=True)
            with open(log_path("error.log"), "a", encoding="utf-8") as fp:
                fp.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}]\n")
                fp.write("".join(traceback.format_exception(exc_type, exc, tb)))
        except Exception:  # noqa: BLE001
            pass
        if sys.__excepthook__ is not None:
            try:
                sys.__excepthook__(exc_type, exc, tb)
            except Exception:  # noqa: BLE001
                pass

    sys.excepthook = hook
