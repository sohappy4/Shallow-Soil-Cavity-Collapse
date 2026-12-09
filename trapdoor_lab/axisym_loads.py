# -*- coding: utf-8 -*-
"""主动坍塌与被动顶起的非镜像荷载模块。

公式来源：论文式 (22)、(23)、(30)、(35)。
严格性：双支虚功式为严格恒等式；被动外扩量为候选；压力比为工程近似。
本模块明确废除平面镜像假设：u 与 v 分别求根，不互为镜像。
"""
from __future__ import annotations

import math
from typing import Any, Dict, Optional, Tuple

import numpy as np

from axisym_core import lambda_axis, slip_derivative_b1, slip_profile_b1
from axisym_fields import dissipation_density, shear_stress
from axisym_types import (AxisymInput, DomainError, Mode, Rigor,
                          check_axisym_params, make_result)

__all__ = [
    "solve_u", "solve_v", "mirror_threshold", "pressure_ratios",
    "virtual_work_loads", "solve_axisym_loads", "selfcheck_axisym_loads",
]


def _lhs_u(u: float, m: float) -> float:
    return u * (2.0 - u) / max((1.0 - u) ** (2.0 * m), 1e-300)


def _lhs_v(v: float, m: float) -> float:
    return v * (2.0 + v) / max((1.0 + v) ** (2.0 * m), 1e-300)


def solve_u(lam: float, m: float) -> float:
    """论文式 (22)：u(2−u)/(1−u)^(2m)=m·λ²，u∈(0,1) 唯一解。"""
    target = m * float(lam) ** 2
    lo, hi = 1e-12, 1.0 - 1e-12
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if _lhs_u(mid, m) < target:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-14:
            break
    return float(0.5 * (lo + hi))


def solve_v(lam: float, m: float) -> float:
    """论文式 (23)（候选）：v(2+v)/(1+v)^(2m)=m·λ²，v>0。"""
    target = m * float(lam) ** 2
    hi = 1.0
    while _lhs_v(hi, m) < target and hi < 1e8:
        hi *= 2.0
    lo = 0.0
    if _lhs_v(hi, m) < target:
        raise DomainError("被动外扩方程在数值上限内无解")
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if _lhs_v(mid, m) < target:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-14:
            break
    return float(0.5 * (lo + hi))


def mirror_threshold(z: float) -> float:
    """论文式 (126)：镜像成立的阈值 m*(z)。"""
    z = float(z)
    if not (0.0 < z < 1.0):
        raise DomainError("镜像阈值要求 0<z<1")
    num = math.log((2.0 + z) / (2.0 - z))
    den = 2.0 * math.log((1.0 + z) / (1.0 - z))
    return float(num / den)


def pressure_ratios(p: AxisymInput) -> Dict[str, float]:
    """论文式 (210)/(211)：锥形机构近似的主动/被动压力比。"""
    xi = float(p.xi)
    gh = float(p.gamma) * float(p.h)
    if gh <= 0:
        raise DomainError("gamma·h 必须 > 0")
    q2r = float(p.q2) / gh
    str_ = float(p.sigma_t) / gh
    rho_a = (xi * xi + xi + 1.0) / 3.0 + q2r * xi * xi - str_ * (1.0 - xi * xi)
    rho_b = (xi * xi + xi - 2.0) / 3.0 + q2r + str_ * (xi * xi - 1.0)
    return dict(rho_a=float(rho_a), rho_b=float(rho_b),
                rho_diff=float(rho_a - rho_b),
                rho_sum=float(rho_a + rho_b))


def virtual_work_loads(p: AxisymInput, npts: int = 240) -> Dict[str, Any]:
    """论文式 (30a)/(30b)：双支虚功荷载，保留 r 权重。"""
    a = float(p.a)
    m = 1.0 - float(p.Ktheta)
    lam = lambda_axis(float(p.xi), m)

    if p.mode is Mode.ACTIVE:
        pp = AxisymInput.from_dict(dict(p.as_dict(), h=a * lam))
        prof = slip_profile_b1(pp, npts)
        r = prof["r"]
        f = prof["f"]
        df = prof["df"]
        phi = dissipation_density(pp, df)
        w = float(p.gamma) * float(p.h)
        q1 = (r[0] * r[0] / (a * a)) * (float(p.q2) + w)
        q1 += (2.0 * float(p.gamma) / (a * a)) * float(np.trapz(r * f, r))
        q1 -= (2.0 / (a * a)) * float(np.trapz(r * phi, r))
        return dict(mode="active", q1=float(q1), r2=float(r[0]),
                    r=r, f=f, df=df, profile=prof, phi=phi,
                    lambda_norm=float(lam))

    # 被动：候选直线锥面 fb(r)=h(ρ−1)/(ξ−1)，ξ>1
    xi = float(p.xi)
    if xi <= 1.0:
        raise DomainError("被动虚功要求 ξ>1")
    r2 = xi * a
    r = np.linspace(a, r2, npts)
    rho = r / a
    fb = float(p.h) * (rho - 1.0) / (xi - 1.0)
    df = np.full_like(r, float(p.h) / (a * (xi - 1.0)))
    phi = dissipation_density(p, df)
    q1 = float(p.q2)
    q1 += (2.0 * float(p.gamma) / (a * a)) * float(np.trapz(r * (float(p.h) - fb), r))
    q1 += (2.0 / (a * a)) * float(np.trapz(r * phi, r))
    return dict(mode="passive", q1=float(q1), r2=float(r2),
                r=r, f=fb, df=df, phi=phi, lambda_norm=float(lam))


def solve_axisym_loads(params: Optional[Dict[str, Any]] = None,
                       opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    p = AxisymInput.from_dict(params)
    warnings = check_axisym_params(p)
    o = dict(npts=240)
    if opts:
        o.update(opts)
    m = 1.0 - float(p.Ktheta)
    if p.mode is Mode.ACTIVE:
        lam = lambda_axis(float(p.xi), m)
    else:
        # 论文式 (132) 被动支：λb = ξb^(−m)(ξb²−1)/m
        xi = float(p.xi)
        lam = xi ** (-m) * (xi * xi - 1.0) / m
    u = solve_u(lam, m)
    v = solve_v(lam, m)
    th = mirror_threshold(min(u, 0.999))
    w = virtual_work_loads(p, int(o["npts"]))
    pr = pressure_ratios(p) if p.mode is Mode.PASSIVE else pressure_ratios(
        AxisymInput.from_dict(dict(p.as_dict(), xi=max(min(float(p.xi), 0.999), 1e-6))))
    return make_result(
        meta=dict(solver="axisym_loads", mode=p.mode.value,
                  npts=int(o["npts"]), warnings=warnings),
        result=dict(
            m=float(m), lambda_norm=float(lam), u=float(u), v=float(v),
            u_minus_v=float(u - v), mirror_threshold=float(th),
            mirror_holds=bool(abs(m - th) < 1e-6),
            q1_kPa=float(w["q1"]), r2=float(w["r2"]),
            pressure_ratios=pr,
            r=w["r"].tolist() if hasattr(w["r"], "tolist") else list(w["r"]),
            f=w["f"].tolist() if hasattr(w["f"], "tolist") else list(w["f"]),
        ),
        boundary=dict(
            rigor=Rigor.CONDITIONAL.value,
            applicability=("主动 u 条件严格；被动 v、fb 与压力比为候选/工程近似；"
                           "镜像仅在 m=m*(z) 阈值曲线上成立"),
            source="论文式 (22)、(23)、(30)、(35)",
            note="双支分别积分，不使用平面镜像关系。",
        ),
        prov_params=p.as_dict(),
    )


def selfcheck_axisym_loads() -> Dict[str, Any]:
    checks: Dict[str, Any] = {}
    m = 0.3
    lam = lambda_axis(0.7, m)
    u, v = solve_u(lam, m), solve_v(lam, m)
    checks["u_positive_bounded"] = 0.0 < u < 1.0
    checks["v_positive"] = v > 0.0
    checks["non_mirror"] = abs(u - v) > 1e-6
    checks["threshold_in_range"] = 0.0 < mirror_threshold(min(u, 0.99)) < 1.0
    p = AxisymInput.from_dict(dict(B=1.0, Ktheta=0.7, xi=0.7))
    z = solve_axisym_loads(p.as_dict(), dict(npts=60))["result"]
    checks["q1_finite"] = bool(np.isfinite(z["q1_kPa"]))
    pr = pressure_ratios(AxisymInput.from_dict(dict(xi=0.7, q2=0.0)))
    checks["rho_diff_without_q2"] = abs(pr["rho_diff"] - 1.0) < 1e-9
    checks["all_pass"] = all(v for k, v in checks.items() if k != "all_pass")
    return checks


if __name__ == "__main__":  # pragma: no cover
    import json
    print(json.dumps(selfcheck_axisym_loads(), indent=2, ensure_ascii=False))
