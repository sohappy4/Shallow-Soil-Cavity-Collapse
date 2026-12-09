# -*- coding: utf-8 -*-
"""Kθ–ξ 联合标定与顺序依赖路径。

数据来源：论文 §6 表 6 由 Shiau 等公开轴对称 FELA 稳定系数反演的
Kθ–ξ 联合标定带。本模块不重新拟合论文数据，只做查表/插值与口径检查。

边界：反演得到的 Kθ 为等效/表观值，不是 FELA 应力场的面积加权平均；
标定限于纯黏聚 B=1 退化支；数字化读数误差约 ±2%，标定带为量级带。
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from axisym_core import lambda_axis
from axisym_types import (AxisymInput, DomainError, Rigor,
                          check_axisym_params, make_result)

__all__ = [
    "PUBLISHED_KTHETA_BAND", "calibrate_from_published", "path_table",
    "check_calibration_source", "solve_calibration", "selfcheck_axisym_calib",
]

# 论文表 6：给定 η 时的 Kθ–ξ 联合标定带。
PUBLISHED_KTHETA_BAND: Dict[float, Dict[float, float]] = {
    1.652: {0.60: 0.672, 0.70: 0.782, 0.80: 0.860},
    2.000: {0.60: 0.805, 0.70: 0.859, 0.80: 0.906},
    5.795: {0.60: 0.981, 0.70: 0.985, 0.80: 0.989},
}
PUBLISHED_XI_LOWER_BOUND = 0.518


def calibrate_from_published(eta: float, xi: float) -> Dict[str, Any]:
    """按论文表 6 在 ξ 方向线性插值 Kθ；不做外推。"""
    if xi < min(PUBLISHED_KTHETA_BAND[1.652]) or xi > max(PUBLISHED_KTHETA_BAND[1.652]):
        raise DomainError("published 标定仅覆盖 ξ∈[0.60,0.80]；外推须重新标定")
    keys = sorted(PUBLISHED_KTHETA_BAND.keys(),
                  key=lambda k: abs(k - float(eta)))
    eta_near = keys[0]
    band = PUBLISHED_KTHETA_BAND[eta_near]
    xis = sorted(band)
    if xi <= xis[0]:
        k = band[xis[0]]
    elif xi >= xis[-1]:
        k = band[xis[-1]]
    else:
        for lo, hi in zip(xis[:-1], xis[1:]):
            if lo <= xi <= hi:
                w = (xi - lo) / (hi - lo)
                k = band[lo] * (1.0 - w) + band[hi] * w
                break
        else:  # pragma: no cover
            raise DomainError("ξ 插值失败")
    return dict(eta_requested=float(eta), eta_used=float(eta_near),
                xi=float(xi), Ktheta=float(k), m=float(1.0 - k),
                source="论文表 6（Shiau 等 FELA 稳定系数反演）")


def path_table(m: float = 0.3, xi_fixed: float = 0.8,
               seq: Sequence[float] = (0.3, 0.1, 0.03, 0.01)) -> Dict[str, Any]:
    """论文表 3 的三条双参数极限路径。"""
    if not (0.0 < m < 1.0):
        raise DomainError("0<m<1")
    path_a = [float(lambda_axis(xi_fixed, mm)) for mm in seq]
    path_b = [float(lambda_axis(1.0 - d, m)) for d in seq]
    path_c = [float(lambda_axis(1.0 - mm, mm)) for mm in seq]
    return dict(
        A=dict(operation="固定 ξ，m→0", params=list(seq), lambdas=path_a,
               limit="发散"),
        B=dict(operation="固定 m，ξ→1", params=list(seq), lambdas=path_b,
               limit="趋于 0"),
        C=dict(operation="联合标度 1−ξ=m", params=list(seq), lambdas=path_c,
               limit="√2≈1.41421356"),
        note="三条路径指向同一参数角点但极限不同，不可交换。",
    )


def check_calibration_source(source: str) -> List[str]:
    warnings: List[str] = []
    s = (source or "").lower()
    if "saturation" in s or "平台" in source or "饱和" in source:
        warnings.append("禁止用荷载饱和平台反推 Kθ 后再用 Kθ 解释平台（循环论证）")
    if "haar" in s or "von karman" in s or "莫尔" in source or "mohr" in s:
        warnings.append("Kθ 是输入型闭合参数，不能由 Haar–von Karman 假定或莫尔圆推出")
    if "k0" in s or "静止侧压" in source:
        warnings.append("Kθ 与静止侧压系数 K0 不同，不得混用")
    return warnings


def solve_calibration(params: Optional[Dict[str, Any]] = None,
                      opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    p = AxisymInput.from_dict(params)
    warnings = check_axisym_params(p)
    o = dict(eta=1.652, source="published_fela", xi=float(p.xi))
    if opts:
        o.update(opts)
    source = str(o["source"])
    warnings.extend(check_calibration_source(source))
    eta = float(o["eta"])
    xi = float(o["xi"])
    if source == "published_fela":
        cal = calibrate_from_published(eta, xi)
    else:
        # 独立测定模式：用户直接给 Kθ，η 只作报告，不参与反演
        cal = dict(eta_requested=eta, eta_used=None, xi=xi,
                   Ktheta=float(p.Ktheta), m=float(1.0 - p.Ktheta),
                   source=source or "independent_measurement")
    lam = lambda_axis(xi, cal["m"])
    return make_result(
        meta=dict(solver="axisym_calib", eta=eta, xi=xi, source=source,
                  warnings=warnings),
        result=dict(**cal, lambda_at_calibration=float(lam),
                    xi_lower_bound=PUBLISHED_XI_LOWER_BOUND,
                    paths=path_table(m=cal["m"], xi_fixed=xi)),
        boundary=dict(
            rigor=Rigor.CONDITIONAL.value,
            applicability=("Kθ 为等效/表观值；仅限纯黏聚 B=1 退化支；"
                           "ξ∈[0.60,0.80] 内插值，数字化读数误差约 ±2%"),
            source="论文 §6 表 6 / Shiau 等公开 FELA 稳定系数",
            note="标定带是量级带，不是精确值；不能用饱和平台反推。",
        ),
        prov_params=dict(p.as_dict(), eta=eta, source=source),
    )


def selfcheck_axisym_calib() -> Dict[str, Any]:
    checks: Dict[str, Any] = {}
    base = calibrate_from_published(1.652, 0.70)
    checks["paper_ktheta_0_7"] = abs(base["Ktheta"] - 0.782) < 1e-9
    checks["paper_ktheta_0_6"] = abs(calibrate_from_published(1.652, 0.60)["Ktheta"] - 0.672) < 1e-9
    checks["paper_ktheta_0_8"] = abs(calibrate_from_published(1.652, 0.80)["Ktheta"] - 0.860) < 1e-9
    pt = path_table()
    checks["path_a_larger_than_b"] = pt["A"]["lambdas"][-1] > pt["B"]["lambdas"][-1]
    checks["path_c_to_sqrt2"] = abs(pt["C"]["lambdas"][-1] - math.sqrt(2.0)) < 0.03
    checks["circular_warning"] = bool(check_calibration_source("荷载饱和平台反演"))
    checks["all_pass"] = all(v for k, v in checks.items() if k != "all_pass")
    return checks


if __name__ == "__main__":  # pragma: no cover
    import json
    print(json.dumps(selfcheck_axisym_calib(), indent=2, ensure_ascii=False))
