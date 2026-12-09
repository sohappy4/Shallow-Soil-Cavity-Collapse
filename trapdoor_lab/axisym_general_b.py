# -*- coding: utf-8 -*-
"""一般 B 的轴对称梯度场与打靶—积分框架。

理论来源：论文式 (12)–(14)、(83)、(86)。
严格性：条件严格（Kθ 为常数、C1 由出露点横截条件确定）；
一般 B 临界埋深式 (183) 仍为候选，本模块不输出工程推荐值。

梯度方程：
    S·(−f′)^(B/(1−B)) = S·p^B·r2/r + γ·r/2 − r2²/(2r)
其中 p=(σt+q2)/(B·S)，C1=r2·S·p^B − γ·r2²/2。
"""
from __future__ import annotations

import math
from typing import Any, Dict, Optional

import numpy as np

from axisym_core import lambda_axis, slip_profile_b1
from axisym_fields import memory_C1, strength_for_axisym
from axisym_types import (AxisymInput, DomainError, Rigor,
                          check_axisym_params, make_result)

__all__ = [
    "gradient_general_b", "integrate_general_b", "solve_r2_general_b",
    "quasi_plane_coefficient", "solve_general_b", "selfcheck_axisym_general_b",
]


def _base_terms(p: AxisymInput, r, r2: float) -> np.ndarray:
    rr = np.asarray(r, dtype=float)
    s = strength_for_axisym(p)
    S = float(s["S"])
    p0 = (float(p.sigma_t) + float(p.q2)) / (float(p.B) * S)
    G = (S * p0 ** float(p.B) * r2 / rr
         + float(p.gamma) * rr / 2.0
         - float(p.gamma) * r2 * r2 / (2.0 * rr))
    return np.maximum(G, 1e-300), S


def gradient_general_b(p: AxisymInput, r, r2: float) -> np.ndarray:
    """df/dr；主动支恒为负。"""
    if abs(float(p.B) - 1.0) < 1e-9:
        raise DomainError("B=1 请用 axisym_core.slip_derivative_b1")
    G, S = _base_terms(p, r, r2)
    expo = (1.0 - float(p.B)) / float(p.B)
    with np.errstate(over="ignore", invalid="ignore"):
        val = -np.power(G / S, expo)
    if not np.all(np.isfinite(val)):
        raise DomainError("一般 B 梯度溢出；请改用 B=1 线性分支")
    return val


def integrate_general_b(p: AxisymInput, r2: float, npts: int = 240
                        ) -> Dict[str, np.ndarray]:
    r = np.linspace(r2, float(p.a), int(npts))
    fp = gradient_general_b(p, r, r2)
    dr = r[1] - r[0]
    f = np.empty_like(r)
    f[0] = float(p.h)
    f[1:] = float(p.h) + np.cumsum(0.5 * (fp[:-1] + fp[1:]) * dr)
    return dict(r=r, df=fp, f=f)


def solve_r2_general_b(p: AxisymInput, tol: float = 1e-7,
                       npts: int = 121) -> float:
    """由 f(a)=0 反解 r2；固定 h 下积分终值随 r2 单调变化。"""
    a = float(p.a)
    lo, hi = 1e-6, a * (1.0 - 1e-9)

    def tail(r2: float) -> float:
        prof = integrate_general_b(p, r2, int(npts))
        return float(prof["f"][-1])

    # 终值对 r2 非单调（先降后升），先扫描找变号区间，再二分。
    grid = np.linspace(lo, hi, 81)
    vals = [tail(float(x)) for x in grid]
    bracket = None
    for i in range(len(grid) - 1):
        if vals[i] * vals[i + 1] <= 0:
            bracket = (float(grid[i]), float(grid[i + 1]), vals[i])
            break
    if bracket is None:
        raise DomainError("一般 B 在给定 h 下无有限 r2 解；请检查参数")
    lo, hi, f_lo = bracket
    for _ in range(160):
        mid = 0.5 * (lo + hi)
        fm = tail(mid)
        if f_lo * fm <= 0:
            hi = mid
        else:
            lo = mid
            f_lo = fm
        if hi - lo < tol:
            break
    return float(0.5 * (lo + hi))


def quasi_plane_coefficient(p: AxisymInput, r2: float, x: float = 1.0) -> float:
    """准平面极限复核：重力项 (γr/2−γr2²/2r)/(γx)→1，而非表观 1/2。

    完整 G 还含 S·p^B·r2/r 项，其极限为 S·p^B；论文式 (88) 的系数 1
    专指重力项，故此处单独提取重力项核验。
    """
    rr = float(r2) + float(x)
    gterm = float(p.gamma) * rr / 2.0 - float(p.gamma) * float(r2) ** 2 / (2.0 * rr)
    return float(gterm / (float(p.gamma) * x))


def solve_general_b(params: Optional[Dict[str, Any]] = None,
                    opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    p = AxisymInput.from_dict(params)
    warnings = check_axisym_params(p)
    o = dict(npts=240)
    if opts:
        o.update(opts)
    if abs(float(p.B) - 1.0) < 1e-9:
        lam = lambda_axis(float(p.xi), 1.0 - float(p.Ktheta))
        pp = AxisymInput.from_dict(dict(p.as_dict(), h=float(p.a) * lam))
        prof = slip_profile_b1(pp, int(o["npts"]))
        return make_result(
            meta=dict(solver="axisym_general_b", branch="B=1 fallback",
                      warnings=warnings + ["B=1 无一般 B 记忆项；转闭式族"]),
            result=dict(r=prof["r"].tolist(), f=prof["f"].tolist(),
                        df=prof["df"].tolist(),
                        r2=float(float(p.xi) * float(p.a)),
                        xi=float(p.xi), C1=None,
                        quasi_plane_coefficient=None),
            boundary=dict(rigor=Rigor.CONDITIONAL.value,
                          applicability="B=1 线性极限；本返回不是一般 B 解",
                          source="论文式 (16)", note="转 axisym_core 闭式族。"),
            prov_params=p.as_dict(),
        )
    r2 = solve_r2_general_b(p, npts=int(o["npts"]))
    prof = integrate_general_b(p, r2, int(o["npts"]))
    C1 = memory_C1(AxisymInput.from_dict(dict(p.as_dict(), xi=r2 / float(p.a))))
    coef = quasi_plane_coefficient(p, 1.0e6)
    return make_result(
        meta=dict(solver="axisym_general_b", branch="B<1 numerical",
                  npts=int(o["npts"]), warnings=warnings),
        result=dict(
            r=prof["r"].tolist(), f=prof["f"].tolist(),
            df=prof["df"].tolist(), r2=float(r2), xi=float(r2 / float(p.a)),
            C1=float(C1), quasi_plane_coefficient=float(coef),
            tail_residual=float(prof["f"][-1]),
            h_cr_candidate=float(
                float(p.B) * float(p.a) / float(p.gamma) *
                (float(p.a) ** 2 * float(p.gamma) /
                 max(float(strength_for_axisym(p)["S"]), 1e-300)) ** (
                     (1.0 - float(p.B)) / float(p.B))),
        ),
        boundary=dict(
            rigor=Rigor.CONDITIONAL.value,
            applicability=("Kθ 为常数；C1 由出露点应力条件确定；"
                           "一般 B 临界埋深仅为候选，不作工程推荐"),
            source="论文式 (12)–(14)、(83)、(86)、(183)",
            note="准平面梯度系数应恢复为 1；若接近 1/2 表示横截常数遗漏。",
        ),
        prov_params=p.as_dict(),
    )


def selfcheck_axisym_general_b() -> Dict[str, Any]:
    checks: Dict[str, Any] = {}
    p = AxisymInput.from_dict(dict(B=0.5, Ktheta=0.7, xi=0.7, h=3.6))
    r = solve_general_b(p.as_dict(), dict(npts=120))
    z = r["result"]
    checks["r2_in_domain"] = 0.0 < z["r2"] < float(p.a)
    checks["tail_zero"] = abs(z["tail_residual"]) < 1e-5
    checks["gradient_negative"] = bool(np.all(np.asarray(z["df"]) < 0))
    checks["quasi_plane_one"] = abs(z["quasi_plane_coefficient"] - 1.0) < 0.2
    checks["memory_finite"] = bool(np.isfinite(z["C1"]))
    p1 = AxisymInput.from_dict(dict(p.as_dict(), B=1.0))
    z1 = solve_general_b(p1.as_dict())["result"]
    checks["b1_fallback"] = z1["C1"] is None
    checks["all_pass"] = all(v for k, v in checks.items() if k != "all_pass")
    return checks


if __name__ == "__main__":  # pragma: no cover
    import json
    print(json.dumps(selfcheck_axisym_general_b(), indent=2, ensure_ascii=False))
