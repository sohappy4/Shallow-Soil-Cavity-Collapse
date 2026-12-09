# -*- coding: utf-8 -*-
"""轴对称圆形土洞/活门分析的数据契约、域检查与溯源工具。

严格性枚举与字段命名来自论文
《圆形活门坍塌的轴对称变分极限分析：滑面族、剪应力场与三维修正临界埋深》
表 9 的分级；本模块只承载契约，不实现任何理论公式。

注意：Kθ 专指环向应力比 σθ/σr，是输入型闭合参数。程序已有的 K（侧向
土压力系数）、Ka/Kp（主动/被动侧压系数）与 Haar–von Karman 闭合量均不得
与本参数混用。
"""
from __future__ import annotations

import hashlib
import os
import subprocess
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence

__all__ = [
    "Rigor", "Mode", "DomainError", "DEFAULT_AXISYM_PARAMS",
    "AxisymInput", "check_axisym_params", "make_result", "provenance",
]


class Rigor(str, Enum):
    STRICT = "严格"
    CONDITIONAL = "条件严格"
    CANDIDATE = "候选"
    ENGINEERING = "工程近似"
    MECHANISM = "机制一致"
    NOT_EXPORTED = "未导出"
    NUMERIC = "数值解-非严格界限"


class Mode(str, Enum):
    ACTIVE = "active"
    PASSIVE = "passive"


class DomainError(ValueError):
    """参数越界或理论前提不成立。"""


DEFAULT_AXISYM_PARAMS: Dict[str, float] = dict(
    a=2.5,             # 圆形活门半径 (m)
    h=4.0,             # 洞顶覆土 (m)
    gamma=18.0,        # 重度 (kN/m3)
    q2=10.0,           # 地表超载 (kPa)
    sigma_c=100.0,     # 强度尺度 (kPa)
    sigma_t=20.0,      # 抗拉强度 (kPa)
    A=0.50,            # 幂型准则参数（B=1 时走线性极限分支）
    B=0.50,            # 幂型准则参数，0<B<=1
    Ktheta=0.80,       # 环向应力比 σθ/σr（输入型闭合参数）
    xi=0.70,           # 归一化出露半径 r2/a；主动 0<xi<1，被动 xi>1
)


@dataclass
class AxisymInput:
    """轴对称分析的统一输入。所有长度 m、应力 kPa、重度 kN/m3。"""
    a: float = DEFAULT_AXISYM_PARAMS["a"]
    h: float = DEFAULT_AXISYM_PARAMS["h"]
    gamma: float = DEFAULT_AXISYM_PARAMS["gamma"]
    q2: float = DEFAULT_AXISYM_PARAMS["q2"]
    sigma_c: float = DEFAULT_AXISYM_PARAMS["sigma_c"]
    sigma_t: float = DEFAULT_AXISYM_PARAMS["sigma_t"]
    A: float = DEFAULT_AXISYM_PARAMS["A"]
    B: float = DEFAULT_AXISYM_PARAMS["B"]
    Ktheta: float = DEFAULT_AXISYM_PARAMS["Ktheta"]
    xi: float = DEFAULT_AXISYM_PARAMS["xi"]
    mode: Mode = Mode.ACTIVE
    sigma_ref: Optional[float] = None
    sigma_min: Optional[float] = None
    notes: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, payload: Optional[Dict[str, Any]]) -> "AxisymInput":
        p = dict(DEFAULT_AXISYM_PARAMS)
        if payload:
            p.update({k: v for k, v in payload.items() if k in p})
        mode = Mode(str(payload.get("mode", "active")) if payload else "active")
        kw = {k: float(p[k]) for k in p}
        kw["mode"] = mode
        if payload and payload.get("sigma_ref") is not None:
            kw["sigma_ref"] = float(payload["sigma_ref"])
        if payload and payload.get("sigma_min") is not None:
            kw["sigma_min"] = float(payload["sigma_min"])
        if payload and payload.get("notes"):
            kw["notes"] = list(payload["notes"])
        return cls(**kw)

    def as_dict(self) -> Dict[str, Any]:
        d = {k: float(getattr(self, k)) for k in DEFAULT_AXISYM_PARAMS}
        d["mode"] = self.mode.value
        if self.sigma_ref is not None:
            d["sigma_ref"] = float(self.sigma_ref)
        if self.sigma_min is not None:
            d["sigma_min"] = float(self.sigma_min)
        return d


def check_axisym_params(p: AxisymInput) -> List[str]:
    """返回警告列表；越界则抛 DomainError。"""
    warnings: List[str] = []
    if p.a <= 0:
        raise DomainError("a（活门半径）必须 > 0")
    if p.h <= 0:
        raise DomainError("h（覆土厚度）必须 > 0")
    if p.gamma <= 0:
        raise DomainError("gamma 必须 > 0")
    if p.q2 < 0 or p.sigma_t < 0:
        raise DomainError("q2 与 sigma_t 不能为负")
    if p.sigma_c <= 0 or p.A <= 0:
        raise DomainError("sigma_c 与 A 必须 > 0")
    if not (0.0 < p.B <= 1.0):
        raise DomainError("B 必须落在 (0, 1]")
    if not (0.0 < p.Ktheta < 1.0):
        raise DomainError("Kθ 必须落在 (0, 1)；Kθ=1 是奇异极限，不能作为常规输入")
    if p.mode is Mode.ACTIVE and not (0.0 < p.xi < 1.0):
        raise DomainError("主动坍塌要求 0 < ξ = r2/a < 1")
    if p.mode is Mode.PASSIVE and p.xi <= 1.0:
        raise DomainError("被动顶起要求 ξ = r2/a > 1")

    m = 1.0 - p.Ktheta
    if m < 1e-3:
        warnings.append("Kθ 接近 1，固定 ξ 时 λ 发散；请检查联合标度 1−ξ≈m")
    if abs(p.B - 1.0) < 1e-9:
        warnings.append("B=1 走线性极限分支；不要用 B≠1 的强度尺度 S")
    if p.sigma_ref is not None and p.sigma_min is not None:
        if p.sigma_min <= 0 or p.sigma_ref <= p.sigma_min:
            raise DomainError("要求 0 < sigma_min < sigma_ref")
    return warnings


def _git_revision() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL
        ).decode().strip()
        return out or "unknown"
    except Exception:
        return "unknown"


def _file_sha256(path: str) -> str:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return "unavailable"


def provenance(params: Optional[Dict[str, Any]] = None,
               module_files: Sequence[str] = ()) -> Dict[str, Any]:
    """生成每次计算都可追溯的元数据。"""
    files = list(module_files)
    if not files:
        here = os.path.dirname(os.path.abspath(__file__))
        files = [os.path.join(here, "axisym_types.py")]
    return dict(
        params_snapshot=dict(params or {}),
        git_commit=_git_revision(),
        files=[{"path": f, "sha256": _file_sha256(f)} for f in files],
        python_version=os.sys.version.split()[0],
        timestamp=__import__("datetime").datetime.now().astimezone().isoformat(),
    )


def make_result(meta: Dict[str, Any], result: Dict[str, Any],
                boundary: Dict[str, Any],
                prov_params: Optional[Dict[str, Any]] = None,
                module_files: Sequence[str] = ()) -> Dict[str, Any]:
    """统一响应结构：meta / result / boundary / provenance 四段齐全。"""
    return dict(
        meta=dict(meta),
        result=dict(result),
        boundary=dict(boundary),
        provenance=provenance(prov_params, module_files),
    )


def rigor_of(value: Rigor | str) -> str:
    return value.value if isinstance(value, Rigor) else str(value)
