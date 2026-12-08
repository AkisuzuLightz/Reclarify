"""参数模型与项目存档。

色阶参数只有三个：输入黑场、中间调（Gamma）、输入白场。
输出范围固定 0-255，因此不存在输出黑/白场。
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import time
from dataclasses import dataclass, field, replace

MIN_SPAN = 8.0          # 白场与黑场之间的最小间隔
GAMMA_MIN, GAMMA_MAX = 0.01, 9.99
GAMMA_SLIDER_MIN, GAMMA_SLIDER_MAX = 0.10, 3.00   # 滑块可拖范围（对数刻度）
BLACK_MAX = 254.0
WHITE_MIN = 1.0


def gamma_to_fraction(gamma: float) -> float:
    """Gamma → 中间调的相对位置（0..1，左=提亮，与 PS 一致）。

    按 0.10–3.00 取对数铺满轨道：gamma=1 落在 0.5，
    gamma=0.10 → 0，gamma=3.00 → 1。比 PS 的 0.5^gamma 更宽，
    能覆盖常用区间并让 1.0 附近更细腻。
    """
    g = _clamp(gamma, GAMMA_SLIDER_MIN, GAMMA_SLIDER_MAX)
    lo, hi = math.log(GAMMA_SLIDER_MIN), math.log(GAMMA_SLIDER_MAX)
    frac = (math.log(g) - lo) / (hi - lo)
    return _clamp(frac, 0.0, 1.0)


def fraction_to_gamma(frac: float) -> float:
    lo, hi = math.log(GAMMA_SLIDER_MIN), math.log(GAMMA_SLIDER_MAX)
    return _clamp(math.exp(lo + _clamp(frac, 0.0, 1.0) * (hi - lo)),
                  GAMMA_SLIDER_MIN, GAMMA_SLIDER_MAX)

PROJECT_VERSION = 1


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


@dataclass(frozen=True)
class LevelsParams:
    """一页的色阶参数。不可变，修改一律返回新对象。"""

    black: float = 0.0
    white: float = 255.0
    gamma: float = 1.0

    # ---- 约束下的修改 ----
    def with_black(self, v: float) -> "LevelsParams":
        return replace(self, black=_clamp(v, 0.0, min(BLACK_MAX, self.white - MIN_SPAN)))

    def with_white(self, v: float) -> "LevelsParams":
        return replace(self, white=_clamp(v, max(WHITE_MIN, self.black + MIN_SPAN), 255.0))

    def with_gamma(self, v: float) -> "LevelsParams":
        return replace(self, gamma=_clamp(v, GAMMA_MIN, GAMMA_MAX))

    @property
    def is_default(self) -> bool:
        return (abs(self.black) < 1e-6
                and abs(self.white - 255.0) < 1e-6
                and abs(self.gamma - 1.0) < 1e-6)

    # ---- 序列化 ----
    @classmethod
    def coerce(cls, black=0.0, white=255.0, gamma=1.0) -> "LevelsParams":
        """从任意来源构造，并强制满足不变式 white - black >= MIN_SPAN。"""
        b = _clamp(float(black), 0.0, BLACK_MAX)
        w = _clamp(float(white), WHITE_MIN, 255.0)
        if w - b < MIN_SPAN:
            w = min(255.0, b + MIN_SPAN)
            b = min(b, w - MIN_SPAN)
        g = _clamp(float(gamma), GAMMA_MIN, GAMMA_MAX)
        return cls(b, w, g)

    def to_dict(self) -> dict:
        return {"black": round(self.black, 3),
                "white": round(self.white, 3),
                "gamma": round(self.gamma, 4)}

    @classmethod
    def from_dict(cls, d: dict | None) -> "LevelsParams":
        if not d:
            return cls()
        return cls.coerce(d.get("black", 0.0), d.get("white", 255.0), d.get("gamma", 1.0))


@dataclass
class Project:
    """一次作业：源 PDF + 全局参数 + 每页覆盖。"""

    source_path: str
    source_size: int = 0
    source_mtime: float = 0.0
    page_count: int = 0
    global_params: LevelsParams = field(default_factory=LevelsParams)
    overrides: dict[int, LevelsParams] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.overrides = {int(k): (v if isinstance(v, LevelsParams) else LevelsParams.from_dict(v))
                          for k, v in self.overrides.items()}

    # ---- 查询 ----
    def params_for(self, index: int) -> LevelsParams:
        return self.overrides.get(index, self.global_params)

    def is_overridden(self, index: int) -> bool:
        return index in self.overrides

    @property
    def overridden_pages(self) -> list[int]:
        return sorted(self.overrides)

    # ---- 修改 ----
    def set_params(self, index: int, params: LevelsParams) -> None:
        """只改某一页。与全局完全相同时自动移除覆盖，避免产生无意义的折角。"""
        if params == self.global_params:
            self.overrides.pop(index, None)
        else:
            self.overrides[index] = params

    def set_global(self, params: LevelsParams) -> None:
        """改全局值，同时把变回默认的覆盖清掉。"""
        self.global_params = params
        for i in [i for i, p in self.overrides.items() if p == params]:
            del self.overrides[i]

    def clear_override(self, index: int) -> None:
        self.overrides.pop(index, None)

    def apply_to_all(self, params: LevelsParams) -> None:
        """把参数设为全局值，并清空所有单页覆盖。"""
        self.global_params = params
        self.overrides.clear()

    # ---- 序列化 ----
    def to_dict(self) -> dict:
        return {
            "version": PROJECT_VERSION,
            "source": os.path.abspath(self.source_path),
            "source_size": self.source_size,
            "source_mtime": self.source_mtime,
            "page_count": self.page_count,
            "global": self.global_params.to_dict(),
            "overrides": {str(i): p.to_dict() for i, p in sorted(self.overrides.items())},
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        return cls(
            source_path=d.get("source", ""),
            source_size=int(d.get("source_size", 0)),
            source_mtime=float(d.get("source_mtime", 0.0)),
            page_count=int(d.get("page_count", 0)),
            global_params=LevelsParams.from_dict(d.get("global")),
            overrides={int(k): LevelsParams.from_dict(v)
                       for k, v in (d.get("overrides") or {}).items()},
        )

    def source_matches(self) -> bool:
        """源文件是否与记录一致（大小与修改时间）。"""
        try:
            st = os.stat(self.source_path)
        except OSError:
            return False
        return st.st_size == self.source_size and abs(st.st_mtime - self.source_mtime) < 1.0


# ---------------------------------------------------------------- 存档位置

_DATA_DIR: str | None = None


def _is_writable_dir(path: str) -> bool:
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".write_probe")
        with open(probe, "w", encoding="utf-8") as fp:
            fp.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


def app_data_dir() -> str:
    """数据目录。第一次调用时选一个真正可写的位置，之后缓存。

    优先 %LOCALAPPDATA%\\Reclarify；写不了（例如目录被管理员创建、当前账户无权限）
    就退到用户目录下的 Reclarify。RECLARIFY_HOME 可强制指定（测试与便携模式用）。
    """
    global _DATA_DIR
    if _DATA_DIR is not None:
        return _DATA_DIR

    override = os.environ.get("RECLARIFY_HOME")
    if override:
        _DATA_DIR = override
        return override

    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    candidates: list[str] = []
    if getattr(sys, "frozen", False):
        # 便携优先：exe 同目录通常是自己拥有的位置
        candidates.append(os.path.join(os.path.dirname(sys.executable), "data"))
    candidates.append(os.path.join(local, "Reclarify"))
    candidates.append(os.path.join(os.path.expanduser("~"), "Reclarify"))

    for path in candidates:
        if _is_writable_dir(path):
            _DATA_DIR = path
            return path

    _DATA_DIR = candidates[-1]
    return _DATA_DIR


def projects_dir() -> str:
    return os.path.join(app_data_dir(), "projects")


def temp_dir() -> str:
    return os.path.join(app_data_dir(), "temp")


def project_path_for(source_path: str) -> str:
    """按源文件绝对路径的哈希存放，避免污染源目录、也不必处理只读目录。"""
    digest = hashlib.sha1(os.path.abspath(source_path).lower().encode("utf-8")).hexdigest()[:16]
    return os.path.join(projects_dir(), f"{digest}.json")


def save_project(project: Project) -> str:
    path = project_path_for(project.source_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fp:
        json.dump(project.to_dict(), fp, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return path


def load_project(source_path: str) -> Project | None:
    path = project_path_for(source_path)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as fp:
            data = json.load(fp)
        if data.get("version") != PROJECT_VERSION:
            return None
        project = Project.from_dict(data)
    except (OSError, ValueError, TypeError):
        return None
    return project if project.source_matches() else None


def forget_project(source_path: str) -> None:
    try:
        os.remove(project_path_for(source_path))
    except OSError:
        pass


def new_session_temp_dir() -> str:
    path = os.path.join(temp_dir(), f"{int(time.time())}-{os.getpid()}")
    os.makedirs(path, exist_ok=True)
    return path
