# -*- coding: utf-8 -*-
"""离心试验相似律（方案 P5）：N 倍重力下的几何/应力/时间缩放。

身份声明（重要）：
  * 本模块是**程序扩展**，横向引用岩土离心模型试验的通用相似律，
    **专著无对应公式**，不得冒充专著原有结论。
  * 相似律只做量纲/物理量缩放，不替代 L1/L2 力学求解；
    原型参数经缩放后仍由 collapse_kernel 求解，输出再换回原型量纲。
  * 与 Dewoolkar 等离心机锚点只做核验对照，不用锚点反拟合相似律系数。

标准离心相似律（g 场提高到 N 倍，模型几何缩小至 1/N）：
  长度    L_m = L_p / N
  加速度  a_m = N · a_p
  应力    σ_m = σ_p        （同应力水平，模型中 σ=ρ·a_m·L_m = ρ·N·g·L_p/N = 原型）
  应变    ε_m = ε_p
  位移    u_m = u_p / N
  时间    t_m = t_p / N^0.5  （动力/固结时间，扩散或波动控制）
  速度    v_m = v_p / N^0.5
  频率    f_m = N^0.5 · f_p
  质量    M_m = M_p / N^3
  能量    E_m = E_p / N^3
这些都是量纲分析结论，不是本程序推导的新理论。
"""
from __future__ import annotations

import math
from typing import Any, Dict, List

from benchmarks import LITERATURE_ANCHORS

__all__ = ["scale_to_model", "scale_to_prototype", "centrifuge_case",
           "selfcheck_centrifuge"]


def scale_to_model(params: Dict[str, float], N: float) -> Dict[str, float]:
    """原型 → N 倍重力模型：长度量按 1/N 缩放，应力类参数保持不变。"""
    if not (N > 0 and math.isfinite(N)):
        raise ValueError("N 必须为正有限数")
    m = dict(params)
    # 几何长度：洞半宽 l、覆土 h 缩至 1/N
    for k in ("l", "h"):
        if k in m:
            m[k] = float(m[k]) / N
    # 应力类（σ_c、σ_t、q2、c、σ_ci 等）保持原型应力水平，不改
    # 重度 γ 与密度 ρ 不变（材料同一），靠 a_m=N g 提供 N 倍体力
    return m


def scale_to_prototype(value: float, quantity: str, N: float) -> float:
    """模型量 → 原型量：按物理量类别应用相似比。quantity 见 SIMILITUDE。"""
    if not (N > 0 and math.isfinite(N)):
        raise ValueError("N 必须为正有限数")
    q = quantity.lower()
    exp = {
        "length": -1.0, "displacement": -1.0, "stress": 0.0,
        "strain": 0.0, "time": -0.5, "velocity": -0.5,
        "frequency": 0.5, "mass": -3.0, "energy": -3.0,
        "acceleration": 1.0,
    }.get(q)
    if exp is None:
        raise ValueError("未知物理量类别：%r" % quantity)
    # value 是模型量；回原型乘 N^(-exp)
    return float(value) * (N ** (-exp))


SIMILITUDE: List[Dict[str, str]] = [
    dict(quantity="length", model_to_prototype="L_p = N · L_m", note="几何长度"),
    dict(quantity="displacement", model_to_prototype="u_p = N · u_m", note="位移"),
    dict(quantity="stress", model_to_prototype="σ_p = σ_m", note="同应力水平，不缩放"),
    dict(quantity="strain", model_to_prototype="ε_p = ε_m", note="应变无量纲"),
    dict(quantity="time", model_to_prototype="t_p = √N · t_m", note="动力/固结时间"),
    dict(quantity="velocity", model_to_prototype="v_p = √N · v_m", note="速度"),
    dict(quantity="frequency", model_to_prototype="f_p = f_m / √N", note="频率"),
    dict(quantity="mass", model_to_prototype="M_p = N³ · M_m", note="质量"),
    dict(quantity="energy", model_to_prototype="E_p = N³ · E_m", note="能量"),
    dict(quantity="acceleration", model_to_prototype="a_p = a_m / N", note="离心加速度"),
]


def centrifuge_case(params: Dict[str, float], N: float,
                    mode: str = "active") -> Dict[str, Any]:
    """给定原型参数与离心加速度倍数，给出模型参数与相似比对照。"""
    try:
        model = scale_to_model(params, N)
    except (ValueError, TypeError) as exc:
        return dict(ok=False, error=str(exc))
    # 无量纲量在相似变换下不变：h/D、Ω、埋深比 n 等
    D_p = 2.0 * float(params.get("l", 0.0))
    D_m = 2.0 * model.get("l", 0.0)
    ratio_check = None
    if D_m > 0:
        ratio_check = abs((float(params.get("h", 0.0)) / D_p) -
                          (model.get("h", 0.0) / D_m))
    anchors = LITERATURE_ANCHORS.get("centrifuge", [])
    return dict(
        ok=True,
        N=float(N),
        prototype={k: float(params[k]) for k in ("l", "h", "gamma", "sigma_c", "A", "B", "sigma_t", "q2")
                   if k in params},
        model={k: float(v) for k, v in model.items()
               if k in ("l", "h", "gamma", "sigma_c", "A", "B", "sigma_t", "q2")},
        similitude=SIMILITUDE,
        invariant=dict(
            h_over_D_prototype=(float(params["h"]) / D_p) if D_p > 0 else None,
            h_over_D_model=(model["h"] / D_m) if D_m > 0 else None,
            max_abs_diff=ratio_check,
        ),
        anchors=[{k: a[k] for k in ("key", "label", "value", "unit", "effect", "source", "ref")}
                 for a in anchors],
        identity="程序扩展（横向引用离心模型通用相似律）",
        boundary="相似律为量纲分析结论，专著无对应公式；锚点只作核验，不拟合系数。"
                 "本模块不做力学求解，需把缩放后的模型参数送 L1/L2 求解器。",
    )


def selfcheck_centrifuge() -> Dict[str, Any]:
    checks: Dict[str, bool] = {}
    p = dict(l=2.5, h=3.0, gamma=18.0, sigma_c=100.0,
             A=0.6, B=0.6, sigma_t=5.0, q2=10.0)
    c = centrifuge_case(p, 100.0)
    checks["ok"] = bool(c["ok"])
    checks["length_scaled"] = abs(c["model"]["l"] - 0.025) < 1e-12
    checks["stress_invariant"] = abs(c["model"]["sigma_c"] - p["sigma_c"]) < 1e-12
    checks["h_over_D_invariant"] = c["invariant"]["max_abs_diff"] < 1e-12
    # 时间：模型 1s → 原型 √100 = 10s
    checks["time_scaling"] = abs(scale_to_prototype(1.0, "time", 100.0) - 10.0) < 1e-12
    # 质量：模型 1kg → 原型 100³ = 1e6 kg
    checks["mass_scaling"] = abs(scale_to_prototype(1.0, "mass", 100.0) - 1e6) < 1e-6
    checks["bad_N_rejected"] = (not centrifuge_case(p, 0.0)["ok"])
    checks["anchors_present"] = len(c["anchors"]) >= 4
    checks["identity_marked"] = "扩展" in c["identity"]
    return dict(checks=checks, all_pass=all(checks.values()))


if __name__ == "__main__":
    import json
    print(json.dumps(selfcheck_centrifuge(), indent=2, ensure_ascii=False))
