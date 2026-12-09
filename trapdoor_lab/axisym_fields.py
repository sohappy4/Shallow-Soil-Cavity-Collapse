# -*- coding: utf-8 -*-
"""轴对称剪应力场、剪胀角场、法向应力记忆项。

严格性分级（论文表 9）：
- 局部剪应力场 τ(r)：严格（对一般 B 成立，不依赖法向应力解耦）；
- 局部剪胀角 ψ(r)：条件严格（几何恒等式严格，代入 B=1 闭式族受 B=1 限制）；
- 法向应力 σn(r)：条件严格，含记忆项 C1/r；C1≠0 时平面解耦失效。
"""
from __future__ import annotations

import math
from typing import Any, Dict, Optional

import numpy as np

from axisym_types import (AxisymInput, DomainError, Rigor,
                          check_axisym_params, make_result)
from axisym_core import boundary_residual, lambda_axis, slip_profile_b1

try:
    from collapse_kernel import strength_S
except Exception:  # pragma: no cover
    def strength_S(sigma_c, A, B):
        return sigma_c * A ** (1.0 / (1.0 - B)) * B ** (B / (1.0 - B))

__all__ = [
    "strength_for_axisym", "shear_stress", "dilatancy_angle",
    "memory_C1", "normal_stress", "dissipation_density",
    "solve_axisym_fields", "selfcheck_axisym_fields",
]


def strength_for_axisym(p: AxisymInput) -> Dict[str, float]:
    """返回强度尺度口径。B=1 用线性极限尺度 S_lin=σc·A。"""
    if abs(float(p.B) - 1.0) < 1e-9:
        return dict(S_lin=float(p.sigma_c) * float(p.A), S=None,
                    branch="B=1 线性极限")
    S = strength_S(float(p.sigma_c), float(p.A), float(p.B))
    if S is None or not np.isfinite(S) or S <= 0:
        raise DomainError("幂型强度尺度 S 非有限；检查 A、B 取值")
    return dict(S_lin=None, S=float(S), branch="B≠1 幂型")


def shear_stress(p: AxisymInput, fprime) -> np.ndarray:
    """论文式 (104)：τ = S·|f′|^(B/(1−B))；B=1 取线性极限 τ=σc·A·|f′|。"""
    q = np.abs(np.asarray(fprime, dtype=float))
    s = strength_for_axisym(p)
    if s["S"] is None:
        return np.asarray(s["S_lin"] * q, dtype=float)
    expo = float(p.B) / (1.0 - float(p.B))
    # |f′|>1 且 B→1 时指数很大；用对数域防止溢出
    with np.errstate(over="ignore", invalid="ignore"):
        val = np.where(q > 0, float(s["S"]) * np.power(q, expo), 0.0)
    if not np.all(np.isfinite(val)):
        raise DomainError("剪应力场溢出；B 过接近 1 时请使用 B=1 线性分支")
    return val


def dilatancy_angle(p: AxisymInput, fprime, degrees: bool = False) -> np.ndarray:
    """论文式 (111)：ψ = arctan(1/|f′|)。"""
    q = np.abs(np.asarray(fprime, dtype=float))
    q = np.where(q < 1e-300, 1e-300, q)
    psi = np.arctan(1.0 / q)
    return np.degrees(psi) if degrees else psi


def memory_C1(p: AxisymInput) -> float:
    """论文式 (83)：C1 = r2·S·p^B − γ·r2²/2，p=(σt+q2)/(B·S)。"""
    check_axisym_params(p)
    s = strength_for_axisym(p)
    r2 = float(p.xi) * float(p.a)
    if s["S"] is None:
        p0 = (float(p.sigma_t) + float(p.q2)) / max(float(s["S_lin"]), 1e-300)
        return float(r2 * float(s["S_lin"]) * p0 -
                     0.5 * float(p.gamma) * r2 * r2)
    S = float(s["S"])
    p0 = (float(p.sigma_t) + float(p.q2)) / (float(p.B) * S)
    return float(r2 * S * p0 ** float(p.B) -
                 0.5 * float(p.gamma) * r2 * r2)


def normal_stress(p: AxisymInput, r, C1: Optional[float] = None) -> np.ndarray:
    """论文式 (201) 的一般 B 法向应力；B=1 用静水型简化。"""
    rr = np.asarray(r, dtype=float)
    if C1 is None:
        C1 = memory_C1(p)
    if abs(float(p.B) - 1.0) < 1e-9:
        # B=1 的应力闭合未由论文给出；这里只作静水型机制示意，标条件严格。
        prof = slip_profile_b1(p, max(120, len(rr)))
        f = np.interp(rr, prof["r"], prof["f"])
        return np.asarray(float(p.q2) + float(p.gamma) *
                          np.maximum(float(p.h) - f, 0.0), dtype=float)
    s = strength_for_axisym(p)
    S = float(s["S"])
    base = float(p.gamma) * rr / 2.0 + float(C1) / rr
    base = np.maximum(base, 1e-300)
    val = float(p.B) * S ** (1.0 / (1.0 - float(p.B))) * base ** (1.0 / float(p.B))
    return np.asarray(val - float(p.sigma_t), dtype=float)


def dissipation_density(p: AxisymInput, fprime) -> np.ndarray:
    """环元耗散密度 Φ = τ·|f′|（供虚功积分使用）。"""
    q = np.abs(np.asarray(fprime, dtype=float))
    return shear_stress(p, q) * q


def solve_axisym_fields(params: Optional[Dict[str, Any]] = None,
                        opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    p = AxisymInput.from_dict(params)
    warnings = check_axisym_params(p)
    o = dict(npts=160)
    if opts:
        o.update(opts)
    if abs(float(p.B) - 1.0) < 1e-9:
        # 用与 h/a 一致的 ξ 构造 B=1 剖面
        lam = lambda_axis(float(p.xi), 1.0 - float(p.Ktheta))
        pp = AxisymInput.from_dict(dict(p.as_dict(), h=float(p.a) * lam))
        prof = slip_profile_b1(pp, int(o["npts"]))
        rigor = Rigor.CONDITIONAL.value
        note = "ψ(r) 由 B=1 闭式族代入；τ(r) 走线性极限。"
    else:
        # 一般 B：用 B=1 几何作为场函数自变量网格，仅作数值框架演示
        lam = lambda_axis(float(p.xi), 1.0 - float(p.Ktheta))
        pp = AxisymInput.from_dict(dict(p.as_dict(), B=1.0,
                                        h=float(p.a) * lam))
        prof = slip_profile_b1(pp, int(o["npts"]))
        rigor = Rigor.CONDITIONAL.value
        note = "一般 B 的独立滑面见 axisym_general_b；此处场函数用同一斜率网格。"
    df = prof["df"]
    tau = shear_stress(p, df)
    psi = dilatancy_angle(p, df, degrees=True)
    C1 = memory_C1(p)
    sig = normal_stress(p, prof["r"], C1)
    phi = dissipation_density(p, df)
    return make_result(
        meta=dict(solver="axisym_fields", mode=p.mode.value, B=float(p.B),
                  npts=int(o["npts"]), warnings=warnings),
        result=dict(
            r=prof["r"].tolist(), f=prof["f"].tolist(), df=df.tolist(),
            tau_kPa=tau.tolist(), psi_deg=psi.tolist(),
            sigma_n_kPa=sig.tolist(), phi_kPa=phi.tolist(),
            C1=float(C1), decoupling_lost=bool(abs(C1) > 1e-8),
            strength=strength_for_axisym(p),
        ),
        boundary=dict(
            rigor=rigor,
            applicability=("τ(r) 对一般 B 成立；ψ(r) 代入 B=1 闭式族受 B=1 限制；"
                           "σn(r) 含记忆项，须独立标定 C1"),
            source="论文式 (18)、(20)、(83)、(201)",
            note=note,
        ),
        prov_params=p.as_dict(),
    )


def selfcheck_axisym_fields() -> Dict[str, Any]:
    p = AxisymInput.from_dict(dict(B=1.0, Ktheta=0.7, xi=0.7))
    r = solve_axisym_fields(p.as_dict())
    z = r["result"]
    checks: Dict[str, Any] = {}
    checks["tau_positive_finite"] = bool(np.all(np.isfinite(z["tau_kPa"])) and
                                         np.all(np.asarray(z["tau_kPa"]) > 0))
    checks["psi_in_range"] = bool(np.all(np.asarray(z["psi_deg"]) > 0) and
                                  np.all(np.asarray(z["psi_deg"]) < 90))
    checks["memory_nonzero"] = abs(z["C1"]) > 1e-8
    checks["decoupling_flag"] = z["decoupling_lost"] is True
    p2 = AxisymInput.from_dict(dict(B=0.5, Ktheta=0.7, xi=0.7))
    z2 = solve_axisym_fields(p2.as_dict())["result"]
    checks["general_b_finite"] = bool(np.all(np.isfinite(z2["tau_kPa"])) and
                                      np.all(np.isfinite(z2["sigma_n_kPa"])))
    checks["all_pass"] = all(v for k, v in checks.items() if k != "all_pass")
    return checks


if __name__ == "__main__":  # pragma: no cover
    import json
    print(json.dumps(selfcheck_axisym_fields(), indent=2, ensure_ascii=False))
