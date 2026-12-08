"""导出：逐页渲染 → 调色阶 → 编码 JPEG → 写回单个 PDF。"""
from __future__ import annotations

import os
import shutil
import tempfile
import time
from dataclasses import dataclass, field

import pymupdf as fitz

from .imaging import apply_levels, jpeg_bytes
from .model import Project, temp_dir
from .renderer import PdfDocument

DPI = 300.0
JPEG_QUALITY = 92


class ExportCancelled(RuntimeError):
    pass


@dataclass
class ExportResult:
    path: str
    pages: int
    size_bytes: int
    skipped: list[int] = field(default_factory=list)


@dataclass
class ExportOptions:
    dpi: float = DPI
    quality: int = JPEG_QUALITY


def export_name_for(source_path: str) -> str:
    stem, _ = os.path.splitext(os.path.basename(source_path))
    return f"{stem}_adjusted.pdf"


def export_pdf(doc: PdfDocument,
               project: Project,
               out_path: str,
               options: ExportOptions | None = None,
               progress=None,
               cancel=None) -> ExportResult:
    """progress(done, total) 每页回调一次；cancel() 返回 True 时中止。"""
    opt = options or ExportOptions()
    total = doc.page_count
    out = fitz.open()
    skipped: list[int] = []

    try:
        for i in range(total):
            if cancel and cancel():
                raise ExportCancelled("导出已取消")

            try:
                rgb = doc.render(i, opt.dpi)
                rgb = apply_levels(rgb, project.params_for(i))
                data = jpeg_bytes(rgb, opt.quality)
                w_pt, h_pt = doc.page_size_pt(i)
                page = out.new_page(width=w_pt, height=h_pt)
                page.insert_image(page.rect, stream=data, keep_proportion=True)
            except ExportCancelled:
                raise
            except Exception:  # noqa: BLE001 —— 单页失败不影响其他页
                skipped.append(i)
                continue

            if progress:
                progress(i + 1, total)

        if not out.page_count:
            raise RuntimeError("没有任何页面渲染成功。")

        pages = out.page_count
        os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
        out.save(out_path, garbage=4, deflate=True)
    finally:
        out.close()

    return ExportResult(path=out_path, pages=pages,
                        size_bytes=os.path.getsize(out_path), skipped=skipped)


def _temp_candidates(source_path: str) -> list[str]:
    stamp = f"{int(time.time())}-{os.getpid()}"
    return [
        os.path.join(temp_dir(), stamp),                                    # 应用数据目录
        os.path.join(tempfile.gettempdir(), "Reclarify", stamp),            # 系统临时目录
        os.path.join(os.path.dirname(os.path.abspath(source_path)),          # 源文件旁边
                     ".reclarify_tmp", stamp),
    ]


def temp_output_path(source_path: str) -> str:
    """拖出导出需要一个真实文件。依次尝试几个可写位置，避免某个目录被策略拒绝就整个失败。"""
    name = export_name_for(source_path)
    errors: list[str] = []
    for folder in _temp_candidates(source_path):
        try:
            os.makedirs(folder, exist_ok=True)
            probe = os.path.join(folder, ".write_probe")
            with open(probe, "w", encoding="utf-8") as fp:
                fp.write("ok")
            os.remove(probe)
        except OSError as exc:
            errors.append(f"{folder}\n    {exc}")
            continue
        return os.path.join(folder, name)
    raise PermissionError("没有可写的临时目录，已尝试：\n" + "\n".join(errors))


def copy_to(path: str, destination_dir: str) -> str:
    os.makedirs(destination_dir, exist_ok=True)
    target = os.path.join(destination_dir, os.path.basename(path))
    shutil.copy2(path, target)
    return target


def session_dir_of(path: str) -> str | None:
    """从导出文件路径反推本次会话的临时目录（<temp>/<时间戳-pid>/xxx.pdf）。"""
    if not path:
        return None
    folder = os.path.dirname(os.path.abspath(path))
    root = os.path.abspath(temp_dir())
    try:
        if os.path.commonpath([folder, root]) == root and folder != root:
            return folder
    except ValueError:
        pass
    return None


def cleanup_session(path: str | None) -> None:
    """退出时删掉本次会话的临时目录。已复制出去的文件不受影响。"""
    folder = session_dir_of(path or "")
    if not folder:
        return
    shutil.rmtree(folder, ignore_errors=True)


def _pid_alive(pid: int) -> bool:
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = ctypes.c_void_p
        handle = k32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return False
        k32.CloseHandle(ctypes.c_void_p(handle))
        return True
    except Exception:  # noqa: BLE001
        return False


def sweep_old_temp(keep: str | None = None) -> None:
    """清理残留的临时目录。

    启动时调用：keep 传当前会话目录（通常还没有），其余一律删除——
    能留到这里的基本都是上次异常退出、或者从别的目录（例如旧版本）遗留下来的。
    目录名末尾带着创建者的 pid，进程还活着就跳过，避免两个实例互相删。
    """
    root = temp_dir()
    if not os.path.isdir(root):
        return
    keep_abs = os.path.abspath(keep) if keep else None
    for name in os.listdir(root):
        path = os.path.join(root, name)
        try:
            if not os.path.isdir(path):
                os.remove(path)
                continue
            if keep_abs and os.path.abspath(path) == keep_abs:
                continue
            tail = name.rsplit("-", 1)[-1]
            if tail.isdigit() and _pid_alive(int(tail)):
                continue
            if not os.listdir(path):
                os.rmdir(path)
                continue
            shutil.rmtree(path, ignore_errors=True)
        except OSError:
            pass
