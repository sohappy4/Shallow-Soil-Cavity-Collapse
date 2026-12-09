# -*- coding: utf-8 -*-
"""B=1 轴对称圆锥—幂律复合滑面内核。

理论来源：论文《圆形活门坍塌的轴对称变分极限分析》式 (16)、(21)、(26)。
公式严格性：条件严格（B=1、Kθ 为常数输入、Kθ 与 ξ 联合确定）。

几何约定：r 自轴线向外，f(r) 为子午面滑面高度；洞顶 f(a)=0，
地表出露 f(r₂)=h；ρ=r/a，ξ=r₂/a，m=1−Kθ。

滑面族（论文式 16，根号由表格数值复核恢复）：
    A = sqrt((1−ξ²)/m)
    f(r)=a·[ρ^(−m)·A − sqrt((ρ²−ξ²)/m)]
满足 f(a)=0、f(r₂)=h，且 λ=h/a=ξ^(−m)·A。
"""
from __future__ import annotations

import math
from typing import Any, Dict, Optional

import numpy as np

from axisym_types import (AxisymInput, DomainError, Mode, Rigor,
                          check_axisym_params, make_result)

try:
    from collapse_kernel import strength_S, LINEAR_EPS
except Exception:  # pragma: no cover - 独立运行兜底
    LINEAR_EPS = 1e-9

    def strength_S(sigma_c, A, B):
        if abs(B - 1.0) < LINEAR_EPS:
            return None
        return sigma_c * A ** (1.0 / (1.0 - B)) * B ** (B / (1.0 - B))

__all__ = [
    "m_param", "lambda_axis", "solve_xi_from_lambda", "slip_profile_b1",
    "slip_derivative_b1", "boundary_residual", "solve_axisym_b1",
    "selfcheck_axisym_core",
]


def m_param(p: AxisymInput) -> float:
    return 1.0 - float(p.Ktheta)


def lambda_axis(xi: float, m: float) -> float:
    """论文式 (21)/(117)：λ = h/a = ξ^(−m)·sqrt((1−ξ²)/m)。"""
    if not (0.0 < xi < 1.0):
        raise DomainError("主动支 λ 要求 0 < ξ < 1")
    if not (0.0 < m < 1.0):
        raise DomainError("m=1−Kθ 必须落在 (0,1)")
    return float(xi ** (-m) * math.sqrt((1.0 - xi * xi) / m))


def solve_xi_from_lambda(lam: float, m: float, tol: float = 1e-12) -> float:
    """给定 λ=h/a 与 m 反解 ξ；λ 对 ξ 单调递减，二分稳定。"""
    if not (0.0 < m < 1.0) or lam <= 0:
        raise DomainError("solve_xi_from_lambda 要求 0<m<1 且 λ>0")
    lo, hi = 1e-12, 1.0 - 1e-12
    if lambda_axis(lo, m) < lam:
        raise DomainError("λ 超过固定 m 下的最大可达值")
    if lambda_axis(hi, m) > lam:
        raise DomainError("λ 小于固定 m 下的最小可达值")
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if lambda_axis(mid, m) > lam:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol:
            break
    return float(0.5 * (lo + hi))


def slip_derivative_b1(r, p: AxisymInput) -> np.ndarray:
    """df/dr，由式 (16) 解析微分。主动支恒为负（内倾）。"""
    rr = np.asarray(r, dtype=float)
    m = m_param(p)
    xi = float(p.xi)
    rho = rr / float(p.a)
    A = math.sqrt((1.0 - xi * xi) / m)
    inner = np.maximum(rho * rho - xi * xi, 1e-300)
    return -m * rho ** (-m - 1.0) * A - rho / (m * np.sqrt(inner / m))


def slip_profile_b1(p: AxisymInput, npts: int = 240,
                    r2: Optional[float] = None) -> Dict[str, np.ndarray]:
    """返回 r、f、f′；默认 r2=ξ·a。"""
    check_axisym_params(p)
    if p.mode is not Mode.ACTIVE:
        raise DomainError("B=1 闭式族当前仅实现主动坍塌支；被动支见 axisym_loads 候选实现")
    if abs(p.B - 1.0) >= 1e-9:
        raise DomainError("闭式族要求 B=1；一般 B 见 axisym_general_b")
    a = float(p.a)
    xi = float(p.xi) if r2 is None else float(r2) / a
    m = m_param(p)
    r = np.linspace(xi * a, a, int(npts))
    rho = r / a
    A = math.sqrt((1.0 - xi * xi) / m)
    f = a * (rho ** (-m) * A - np.sqrt((rho * rho - xi * xi) / m))
    df = slip_derivative_b1(r, AxisymInput.from_dict(
        dict(p.as_dict(), xi=float(xi))))
    return dict(r=r, f=f, df=df)


def boundary_residual(p: AxisymInput) -> Dict[str, float]:
    """闭式族边界与 λ 一致性残差（不含 Euler 偏导残差）。

    Euler 方程的完整 Φ(r,σ) 对一般 Kθ 尚未在论文中给出闭式；本函数不伪称
    给出 Euler 残差，只核验可由式 (16)/(21) 直接检验的驻值边界。
    """
    check_axisym_params(p)
    m = m_param(p)
    xi = float(p.xi)
    a = float(p.a)
    lam = lambda_axis(xi, m)
    A = math.sqrt((1.0 - xi * xi) / m)
    f_at_a = a * (1.0 * A - math.sqrt((1.0 - xi * xi) / m))
    f_at_r2 = a * (xi ** (-m) * A - 0.0)
    return dict(
        at_crown=float(f_at_a),
        at_outcrop=float(f_at_r2 - float(p.h)),
        lambda_vs_h_over_a=float(lam - float(p.h) / a),
    )


def solve_axisym_b1(params: Optional[Dict[str, Any]] = None,
                    opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """求解 B=1 主动坍塌的滑面、λ、临界埋深与边界残差。"""
    p = AxisymInput.from_dict(params)
    warnings = check_axisym_params(p)
    o = dict(npts=240)
    if opts:
        o.update(opts)
    m = m_param(p)
    xi = float(p.xi)
    a = float(p.a)
    lam = lambda_axis(xi, m)
    xi_from_h = solve_xi_from_lambda(float(p.h) / a, m)
    mismatch = abs(xi_from_h - xi)
    if mismatch > 1e-7:
        warnings.append(
            "给定 h/a 与 (Kθ,ξ) 不为同一相容组：ξ=%.4f，反解 ξ=%.4f；"
            "滑面按反解 ξ 重建，原 ξ 仅作对照。" % (xi, xi_from_h))
        p_use = AxisymInput.from_dict(dict(p.as_dict(), xi=xi_from_h))
        prof = slip_profile_b1(p_use, int(o["npts"]))
        resid = boundary_residual(p_use)
    else:
        p_use = p
        prof = slip_profile_b1(p, int(o["npts"]))
        resid = boundary_residual(p)
    xi_use = float(p_use.xi)
    h_cr = a * lam                       # 论文式 (26) 长度形式
    eta = lam                            # h_cr_plane=a, B=1 等宽比较
    modular = abs(float(p.h) / a - lam)
    return make_result(
        meta=dict(solver="axisym_b1", mode=p.mode.value, B=1.0,
                  npts=int(o["npts"]), warnings=warnings),
        result=dict(
            m=float(m), xi=float(xi), xi_from_h=float(xi_from_h),
            xi_used=float(xi_use), lambda_norm=float(lam),
            h_cr_axis=float(h_cr), eta=float(eta),
            h_over_a=float(lam), modular_ratio=float(modular),
            r=prof["r"].tolist(), f=prof["f"].tolist(),
            df=prof["df"].tolist(),
            r2=float(xi_use * a),
        ),
        boundary=dict(
            rigor=Rigor.CONDITIONAL.value,
            applicability=("B=1; Kθ 为常数输入; 0<Kθ<1; 主动支 0<ξ<1; "
                           "Kθ 与 ξ 必须联合标定; Kθ→1 须取联合标度"),
            source="论文式 (16)、(21)、(26)",
            residual=resid,
            note="闭式族边界残差按相容 ξ 计算；Euler 偏导残差需一般 Φ(r,σ)，本模块不虚构。",
        ),
        prov_params=p.as_dict(),
    )


def selfcheck_axisym_core() -> Dict[str, Any]:
    p = AxisymInput.from_dict(dict(B=1.0, Ktheta=0.7, xi=0.7,
                                   h=float(AxisymInput.from_dict(None).a) *
                                   lambda_axis(0.7, 0.3)))
    r = solve_axisym_b1(p.as_dict())
    res = r["result"]
    b = r["boundary"]["residual"]
    checks: Dict[str, Any] = {}
    checks["boundary_zero"] = (abs(b["at_crown"]) < 1e-9 and
                               abs(b["at_outcrop"]) < 1e-8 and
                               abs(b["lambda_vs_h_over_a"]) < 1e-9)
    checks["lambda_positive"] = res["lambda_norm"] > 0
    checks["slip_inclined"] = bool(np.all(np.asarray(res["df"]) < 0))
    checks["eta_dependence"] = bool(lambda_axis(0.8, 0.2) != lambda_axis(0.8, 0.3))
    # 路径 A：固定 ξ，m→0 时 λ 发散
    checks["path_a_diverges"] = lambda_axis(0.8, 0.003) > lambda_axis(0.8, 0.01)
    # 路径 B：固定 m，ξ→1 时 λ 趋零
    checks["path_b_vanishes"] = lambda_axis(0.999, 0.3) < lambda_axis(0.9, 0.3)
    checks["all_pass"] = all(v for k, v in checks.items() if k != "all_pass")
    return checks


if __name__ == "__main__":  # pragma: no cover
    import json
    print(json.dumps(selfcheck_axisym_core(), indent=2, ensure_ascii=False))
