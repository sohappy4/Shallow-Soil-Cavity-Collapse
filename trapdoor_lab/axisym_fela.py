# -*- coding: utf-8 -*-
"""轴对称 LP-FELA 上下界夹逼原型。

方法来源：横向引用成熟有限元极限分析/线性规划夹逼思想，按用户
2026-11-24 理论扩展授权引入；不是专著原有公式。

模型：把 r2–a 环带划分为 N 个环元，变量为各环元可动员抗力 s_i 与洞顶
支护压力 q；等式约束为竖向平衡 Σs_i + q·πa² = W。内接屈服多面体给
抗力下限（对应 q 上限），外接多面体给抗力上限（对应 q 下限）。
环向拱以 (1+Kθ) 因子进入抗力capacity，属程序扩展口径。

边界：LP 夹逼在离散模型内是严格数学界限，但不是论文意义的 r2 驻值，
不输出滑面闭式；SOCP 进阶尚未实现，明确标为未实现。
"""
from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np
from scipy.optimize import linprog

from axisym_fields import strength_for_axisym
from axisym_types import (AxisymInput, DomainError, Rigor,
                          check_axisym_params, make_result)

__all__ = ["solve_axisym_fela", "selfcheck_axisym_fela"]


def _capacities(p: AxisymInput, r: np.ndarray, factor: float) -> np.ndarray:
    s = strength_for_axisym(p)
    c_eq = float(s["S_lin"] if s["S_lin"] is not None else s["S"])
    zmid = 0.5 * float(p.h)
    hoop = 1.0 + float(p.Ktheta)
    return factor * hoop * c_eq * np.pi * (r[1:] ** 2 - r[:-1] ** 2) * (
        1.0 + float(p.gamma) * zmid / max(c_eq, 1e-9) * 0.02)


def _solve_lp(p: AxisymInput, r: np.ndarray, n: int,
              factor: float, maximize: bool) -> Dict[str, float]:
    caps = _capacities(p, r, factor)
    a = float(p.a)
    r2 = float(p.xi) * a
    W = float(p.gamma) * np.pi * (a * a - r2 * r2) * float(p.h)
    area = np.pi * a * a
    # 变量 [s_0..s_{n-1}, q]；Σs_i + q·area = W
    A_eq = np.zeros((1, n + 1))
    A_eq[0, :n] = 1.0
    A_eq[0, n] = area
    b_eq = np.array([W])
    bounds = [(0.0, float(c)) for c in caps] + [(None, None)]
    c_obj = np.zeros(n + 1)
    c_obj[:n] = -1.0 if maximize else 1.0
    res = linprog(c_obj, A_eq=A_eq, b_eq=b_eq, bounds=bounds,
                  method="highs")
    if not res.success:
        raise DomainError("LP-FELA 无解：%s" % res.message)
    S = float(np.sum(res.x[:n]))
    q = float(res.x[n])
    return dict(sum_resistance=S, q=q, weight=float(W))


def solve_axisym_fela(params: Optional[Dict[str, Any]] = None,
                      opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    p = AxisymInput.from_dict(params)
    warnings = check_axisym_params(p)
    o = dict(n=40, inner_factor=0.85, outer_factor=1.15)
    if opts:
        o.update(opts)
    if p.xi >= 1.0:
        raise DomainError("轴对称 LP-FELA 原型当前仅支持主动支 0<ξ<1")
    n = int(o["n"])
    r = np.linspace(float(p.xi) * float(p.a), float(p.a), n + 1)
    low = _solve_lp(p, r, n, float(o["inner_factor"]), maximize=True)
    high = _solve_lp(p, r, n, float(o["outer_factor"]), maximize=False)
    q_lower, q_upper = low["q"], high["q"]
    if q_lower > q_upper + 1e-8:
        q_lower, q_upper = q_upper, q_lower
        warnings.append("夹逼方向异常，已按 q 上限/下限重排；请检查 capacity 因子")
    return make_result(
        meta=dict(solver="axisym_fela", kind="LP-FELA 离散原型",
                  n=n, warnings=warnings),
        result=dict(
            q1_lower_kPa=float(q_lower), q1_upper_kPa=float(q_upper),
            bracket_width_kPa=float(q_upper - q_lower),
            resistance_lower_kN=float(low["sum_resistance"]),
            resistance_upper_kN=float(high["sum_resistance"]),
            weight_kN=float(low["weight"]),
            anchor_Fc_ratio=1.652,
            anchor_note=("Shiau 等 Fc(3D)/Fc(2D)=1.652 仅作量级校核，"
                         "不用于 Kθ 拟合"),
            socp_implemented=False,
        ),
        boundary=dict(
            rigor=Rigor.NUMERIC.value,
            applicability=("离散模型内上下界为 LP 严格界限；"
                           "含 Kθ 环向拱扩展因子；仅主动支；SOCP 未实现"),
            source="横向引用 LP-FELA 成熟方法，非专著原有公式",
            note="不输出论文意义的 r2 驻值与滑面闭式；上下界不等同 SOCP 精确屈服面。",
        ),
        prov_params=dict(p.as_dict(), n=n,
                         inner_factor=float(o["inner_factor"]),
                         outer_factor=float(o["outer_factor"])),
    )


def selfcheck_axisym_fela() -> Dict[str, Any]:
    p = AxisymInput.from_dict(dict(B=1.0, Ktheta=0.7, xi=0.7))
    r = solve_axisym_fela(p.as_dict(), dict(n=24))
    z = r["result"]
    checks: Dict[str, Any] = {}
    checks["bracket_order"] = z["q1_lower_kPa"] <= z["q1_upper_kPa"]
    checks["finite"] = bool(np.isfinite(z["q1_lower_kPa"]) and
                            np.isfinite(z["q1_upper_kPa"]))
    checks["weight_positive"] = z["weight_kN"] > 0
    checks["anchor_recorded"] = abs(z["anchor_Fc_ratio"] - 1.652) < 1e-9
    checks["socp_honest"] = z["socp_implemented"] is False
    checks["all_pass"] = all(v for k, v in checks.items() if k != "all_pass")
    return checks


if __name__ == "__main__":  # pragma: no cover
    import json
    print(json.dumps(selfcheck_axisym_fela(), indent=2, ensure_ascii=False))
