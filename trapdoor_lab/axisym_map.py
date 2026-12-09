# -*- coding: utf-8 -*-
"""(Ω,Kθ) 解析骨架的数值展开。

论文 §9.3 明确：形态分区由单参数 Ω 扩展为二维 (Ω,Kθ) 骨架，但完整定量
图版尚未导出。本模块只输出可复算骨架与遮罩；未导出区域不得插值补齐。
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Sequence

from axisym_core import lambda_axis
from axisym_types import AxisymInput, Rigor, check_axisym_params, make_result

__all__ = ["solve_axisym_map", "selfcheck_axisym_map"]


def solve_axisym_map(params: Optional[Dict[str, Any]] = None,
                     opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    p = AxisymInput.from_dict(params)
    warnings = check_axisym_params(p)
    o = dict(omega=[0.2, 0.5, 1.0, 2.0, 4.0],
             ktheta=[0.50, 0.60, 0.70, 0.80, 0.90],
             xi=float(p.xi), B=float(p.B))
    if opts:
        o.update(opts)
    omegas = [float(v) for v in o["omega"]]
    kthetas = [float(v) for v in o["ktheta"]]
    xi = float(o["xi"])
    B = float(o["B"])
    exported = abs(B - 1.0) < 1e-9
    grid = []
    for KT in kthetas:
        m = 1.0 - KT
        if not (0.0 < m < 1.0):
            continue
        lam = lambda_axis(xi, m)
        row = []
        for om in omegas:
            row.append(dict(
                Omega=om, Ktheta=KT, xi=xi, B=B,
                lambda_cr=float(lam), eta=float(lam),
                direction="内倾（主动）" if xi < 1.0 else "外张（被动）",
                exported=bool(exported),
                status=("解析骨架可复算" if exported
                        else "未导出：一般 B 定量图版待数值试验"),
            ))
        grid.append(row)
    return make_result(
        meta=dict(solver="axisym_map", shape=[len(kthetas), len(omegas)],
                  B=B, warnings=warnings),
        result=dict(
            omega=omegas, ktheta=kthetas, xi=xi, grid=grid,
            exported=bool(exported),
            note=("本表是论文 §9.3 所说解析骨架的数值展开，不是已完成图版；"
                  "未导出区必须由遮罩标出，不得插值补齐。"),
        ),
        boundary=dict(
            rigor=Rigor.NOT_EXPORTED.value if not exported else Rigor.CONDITIONAL.value,
            applicability="B=1 可复算；一般 B 仅骨架，不给出定量设计值",
            source="论文 §9.3、表 9、图 10",
        ),
        prov_params=dict(p.as_dict(), omega=omegas, ktheta=kthetas,
                         map_B=B, map_xi=xi),
    )


def selfcheck_axisym_map() -> Dict[str, Any]:
    r = solve_axisym_map(dict(B=1.0), dict(omega=[0.5], ktheta=[0.7], xi=0.7))
    z = r["result"]
    checks: Dict[str, Any] = {}
    checks["shape"] = len(z["grid"]) == 1 and len(z["grid"][0]) == 1
    checks["exported_b1"] = z["exported"] is True
    checks["lambda_positive"] = z["grid"][0][0]["lambda_cr"] > 0
    r2 = solve_axisym_map(dict(B=0.5), dict(omega=[0.5], ktheta=[0.7], xi=0.7))
    checks["masked_general_b"] = r2["result"]["exported"] is False
    checks["all_pass"] = all(v for k, v in checks.items() if k != "all_pass")
    return checks


if __name__ == "__main__":  # pragma: no cover
    import json
    print(json.dumps(selfcheck_axisym_map(), indent=2, ensure_ascii=False))
