# -*- coding: utf-8 -*-
"""轴对称环单元弹塑性原型（定性—半定量）。

方法来源：横向引用成熟有限元/环单元应力更新思路，按用户 2026-11-24
理论扩展授权引入；不是专著原有公式。

本原型在 r–z 子午面划分环形单元，采用简化径向返回：
  1. σz 按自重线性分布，σr=Kθ·σz 作为输入型环向拱闭合；
  2. 剪应力随活门位移线性动员，达到轴对称剪应力场上限后进入塑性；
  3. 由环元虚功积分得到支护压力 q1。

边界：不是严格 FELA 上下界；DP 圆化/幂型 HB 与论文变分准则不同族；
小变形、网格较粗，仅用于应力路径与局部化的定性—半定量观察。
"""
from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from axisym_core import lambda_axis, slip_derivative_b1
from axisym_fields import shear_stress
from axisym_types import (AxisymInput, DomainError, Rigor,
                          check_axisym_params, make_result)

__all__ = ["solve_axisym_fem", "selfcheck_axisym_fem"]


def _slope_grid(p: AxisymInput, r: np.ndarray, npts: int = 160) -> np.ndarray:
    lam = lambda_axis(float(p.xi), 1.0 - float(p.Ktheta))
    pp = AxisymInput.from_dict(dict(p.as_dict(), h=float(p.a) * lam))
    prof = slip_derivative_b1(r, pp)
    return np.abs(prof)


def solve_axisym_fem(params: Optional[Dict[str, Any]] = None,
                     opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    p = AxisymInput.from_dict(params)
    warnings = check_axisym_params(p)
    o = dict(nr=24, nz=32, n_steps=24, max_disp_ratio=0.06,
             shear_modulus=2000.0)
    if opts:
        o.update(opts)
    nr, nz = int(o["nr"]), int(o["nz"])
    a = float(p.a)
    r2 = float(p.xi) * a
    r = np.linspace(r2, a, nr)
    z = np.linspace(0.0, float(p.h), nz)

    slope = _slope_grid(p, r)
    tau_y = shear_stress(p, slope)

    R, Z = np.meshgrid(r, z, indexing="ij")
    sigma_z = float(p.q2) + float(p.gamma) * (float(p.h) - Z)
    sigma_r = float(p.Ktheta) * sigma_z
    # 简化 DP 型等效应力：以偏应力与环向拱组合度量
    dev = np.sqrt(0.5 * ((sigma_z - sigma_r) ** 2 +
                         (sigma_r - sigma_z) ** 2))
    yield_margin = np.maximum(tau_y[:, None] - dev, 0.0)

    curve = []
    n_steps = int(o["n_steps"])
    max_d = float(o["max_disp_ratio"]) * a
    plastic_last = None
    tau_last = None
    for k in range(n_steps + 1):
        d = max_d * k / max(n_steps, 1)
        # 动员剪应力：线性上升，受屈服上限约束
        tau_lim = np.minimum(
            float(o["shear_modulus"]) * d / max(float(p.h), 1e-9),
            np.maximum(tau_y, 1e-9))
        tau_mob_field = np.broadcast_to(tau_lim[:, None], (nr, nz))
        tau_mob = tau_lim
        plastic = tau_mob_field >= tau_y[:, None] * (1.0 - 1e-9)
        # 环元虚功：环向拱以 (1+Kθ) 因子进入侧阻（程序扩展口径）
        resistance = (1.0 + float(p.Ktheta)) * (2.0 / (a * a)) * float(
            np.trapz(r * tau_mob, r))
        over = float(p.q2) + float(p.gamma) * float(p.h)
        q1 = over - resistance
        curve.append(dict(disp_m=float(d), q1_kPa=float(q1),
                          plastic_fraction=float(np.mean(plastic))))
        plastic_last, tau_last = plastic, tau_mob

    return make_result(
        meta=dict(solver="axisym_fem", kind="简化轴对称环单元弹塑性原型",
                  grid=[nr, nz], n_steps=n_steps, warnings=warnings),
        result=dict(
            r=r.tolist(), z=z.tolist(), sigma_z_kPa=sigma_z.tolist(),
            sigma_r_kPa=sigma_r.tolist(),
            deviatoric_kPa=dev.tolist(),
            yield_margin_kPa=yield_margin.tolist(),
            tau_y_kPa=tau_y.tolist(), tau_mobilized_kPa=tau_last.tolist(),
            plastic_zone=plastic_last.astype(bool).tolist(),
            plastic_fraction=float(np.mean(plastic_last)),
            curve=curve, q1_final_kPa=float(curve[-1]["q1_kPa"]),
        ),
        boundary=dict(
            rigor=Rigor.NUMERIC.value,
            applicability=("小变形、网格较粗；输入型 Kθ；"
                           "环向拱按 (1+Kθ) 因子进入侧阻为程序扩展"),
            source="横向引用成熟环单元弹塑性框架，非专著原有公式",
            note="不是严格 FELA 上下界；不输出论文意义的 r2 驻值。",
        ),
        prov_params=dict(p.as_dict(), nr=nr, nz=nz, n_steps=n_steps),
    )


def selfcheck_axisym_fem() -> Dict[str, Any]:
    p = AxisymInput.from_dict(dict(B=1.0, Ktheta=0.7, xi=0.7))
    r = solve_axisym_fem(p.as_dict(), dict(nr=12, nz=16, n_steps=12))
    z = r["result"]
    checks: Dict[str, Any] = {}
    checks["curve_finite"] = bool(np.all(np.isfinite([c["q1_kPa"] for c in z["curve"]])))
    checks["pressure_decreases"] = z["curve"][-1]["q1_kPa"] < z["curve"][0]["q1_kPa"]
    checks["plastic_grows"] = (z["curve"][-1]["plastic_fraction"] >=
                               z["curve"][0]["plastic_fraction"])
    checks["grid_shape"] = (len(z["plastic_zone"]) == 12 and
                            len(z["plastic_zone"][0]) == 16)
    checks["boundary_honest"] = "不是严格 FELA" in r["boundary"]["note"]
    checks["all_pass"] = all(v for k, v in checks.items() if k != "all_pass")
    return checks


if __name__ == "__main__":  # pragma: no cover
    import json
    print(json.dumps(selfcheck_axisym_fem(), indent=2, ensure_ascii=False))
