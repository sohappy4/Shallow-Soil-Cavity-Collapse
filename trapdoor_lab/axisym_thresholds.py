# -*- coding: utf-8 -*-
"""轴对称临界埋深 h_cr、三维修正系数 η 与饱和埋深 h_sat。

公式来源：论文式 (26)、(27)、(28)。严格性：条件严格/机制一致。
口径提醒：η=1.652 是支护压力黏聚项稳定系数比，不是 h_cr 修正系数；
本模块的 η_lambda 才是临界埋深比（在 h_cr_plane=a 的归一化基准下）。
"""
from __future__ import annotations

import math
from typing import Any, Dict, Optional

from axisym_core import lambda_axis
from axisym_types import (AxisymInput, DomainError, Rigor,
                          check_axisym_params, make_result)

try:
    from collapse_kernel import h_critical as plane_h_critical
except Exception:  # pragma: no cover
    def plane_h_critical(sigma_c, sigma_t, q2, gamma, l, A, B):
        if abs(B - 1.0) < 1e-9:
            return l / A
        S = sigma_c * A ** (1.0 / (1.0 - B)) * B ** (B / (1.0 - B))
        t = (sigma_t + q2) / (B * S)
        return (B * S / gamma) * ((gamma * l / S + t ** B) ** (1.0 / B) - t)

__all__ = ["solve_thresholds", "selfcheck_axisym_thresholds"]


def _saturation_ratio(p: AxisymInput) -> Dict[str, Any]:
    if p.sigma_ref is not None and p.sigma_min is not None:
        ratio = float(p.sigma_ref) / float(p.sigma_min)
        source = "用户给定 sigma_ref/sigma_min"
        derived = False
    else:
        # 论文给出 Kθ≈0.8 时 hsat/D≈5；由此反推 log 比值为 2。
        ratio = math.exp(2.0 * (1.0 - float(p.Ktheta)) * 5.0)
        source = "按论文 Kθ≈0.8 → hsat/D≈5 反推的量级比，仅作机制对照"
        derived = True
    return dict(ratio=ratio, source=source, derived=derived)


def solve_thresholds(params: Optional[Dict[str, Any]] = None,
                     opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    p = AxisymInput.from_dict(params)
    warnings = check_axisym_params(p)
    a = float(p.a)
    m = 1.0 - float(p.Ktheta)
    xi = float(p.xi)
    lam = lambda_axis(xi, m)
    h_cr_axis = a * lam
    eta_lambda = lam
    try:
        h_cr_plane = float(plane_h_critical(
            float(p.sigma_c), float(p.sigma_t), float(p.q2),
            float(p.gamma), a, float(p.A), float(p.B)))
        eta_l1 = h_cr_axis / h_cr_plane if h_cr_plane > 0 else None
    except Exception as exc:  # pragma: no cover
        h_cr_plane, eta_l1 = None, None
        warnings.append("平面 h_cr 对照不可用：%s" % exc)

    sat = _saturation_ratio(p)
    if sat["ratio"] <= 1.0:
        raise DomainError("sigma_ref/sigma_min 必须 > 1")
    h_sat = 0.5 * (2.0 * a) / m * math.log(sat["ratio"])
    h_sat_over_D = h_sat / (2.0 * a)

    return make_result(
        meta=dict(solver="axisym_thresholds", mode=p.mode.value,
                  Ktheta=float(p.Ktheta), xi=xi, warnings=warnings),
        result=dict(
            lambda_cr=float(lam), h_cr_axis=float(h_cr_axis),
            h_cr_plane_l1=h_cr_plane, eta_lambda=float(eta_lambda),
            eta_vs_l1=eta_l1, h_sat=float(h_sat),
            h_sat_over_D=float(h_sat_over_D),
            saturation_ratio=float(sat["ratio"]),
            saturation_ratio_source=sat["source"],
            saturation_ratio_derived=sat["derived"],
            eta_typical_range=[1.4, 2.1],
            note_eta_1652=("1.652 是 Fc(3D)/Fc(2D) 稳定系数比，只作 Kθ 标定锚点，"
                           "不是本模块的 h_cr 修正系数。"),
        ),
        boundary=dict(
            rigor=Rigor.CONDITIONAL.value,
            applicability=("B=1 与一般 B 的 λ 来自条件严格框架；"
                           "h_sat 为机制一致，不能反推 Kθ；"
                           "η 依赖 Kθ 与 ξ 联合标定"),
            source="论文式 (26)、(27)、(28)",
        ),
        prov_params=p.as_dict(),
    )


def selfcheck_axisym_thresholds() -> Dict[str, Any]:
    checks: Dict[str, Any] = {}
    p = AxisymInput.from_dict(dict(B=1.0, Ktheta=0.8, xi=0.7))
    r = solve_thresholds(p.as_dict())["result"]
    checks["h_cr_positive"] = r["h_cr_axis"] > 0
    checks["eta_lambda_positive"] = r["eta_lambda"] > 0
    checks["hsat_over_D_about_5"] = abs(r["h_sat_over_D"] - 5.0) < 1e-6
    checks["derived_ratio_flagged"] = r["saturation_ratio_derived"] is True
    r2 = solve_thresholds(dict(p.as_dict(), Ktheta=0.6))["result"]
    checks["eta_depends_on_ktheta"] = abs(r2["eta_lambda"] - r["eta_lambda"]) > 1e-6
    checks["all_pass"] = all(v for k, v in checks.items() if k != "all_pass")
    return checks


if __name__ == "__main__":  # pragma: no cover
    import json
    print(json.dumps(selfcheck_axisym_thresholds(), indent=2, ensure_ascii=False))
