# -*- coding: utf-8 -*-
"""材料参数拟合与准则互换（方案 P2）。

三条输入通道：
  1. 直剪试验 (σ,τ) → 莫尔–库伦 c′,φ′ → 幂型 Hoek–Brown A′,B′（孙海朋老师论文第 5 节，
     式 91–102，**论文原有方法**，本模块按原文实现并做独立复算核验）；
  2. 活门荷载曲线 (h,q₁) → 四参数 least_squares 反演（**本程序扩展**，需报告可辨识性）；
  3. 准则互换：莫尔–库伦 ↔ 幂型 HB ↔ 普通（广义）HB（除论文给出的退化条件外，
     其余方向均标"扩展/近似"，不冒充论文原有结论）。

边界：拟合值不是"唯一真值"；论文表 1 的公布值与按式复算值并存，不静默改写。
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import least_squares

from collapse_kernel import solve, DEFAULT_PARAMS as L1_DEFAULT_PARAMS

__all__ = [
    "fit_direct_shear", "fit_load_curve", "convert_criterion",
    "selfcheck_params_fit", "PAPER_SHEAR_DATA",
]

# 论文表 1：原状土快速剪切试验数据（孙海朋老师《01浅埋土洞坍塌机理的理论分析》§5）
PAPER_SHEAR_DATA: List[Tuple[float, float]] = [
    (50.0, 100.5), (100.0, 138.1), (150.0, 152.4), (200.0, 153.6),
    (250.0, 203.8), (300.0, 239.1), (350.0, 250.4), (400.0, 281.6),
]
# 论文正文公布值（与按 c′,φ′ 复算略有差异，见 selfcheck）
PAPER_PUBLISHED = dict(c=75.33, phi_deg=27.0, sigma_cm=241.94,
                       sigma_tm=90.78, A=0.64, B=0.80)


def _validate_pairs(pairs: Sequence[Any], x_key: str, y_key: str) -> Tuple[np.ndarray, np.ndarray, List[str]]:
    """逐行校验，返回 (合法 x, 合法 y, 逐行提示)。"""
    notes: List[str] = []
    xs: List[float] = []
    ys: List[float] = []
    for i, row in enumerate(pairs, start=1):
        try:
            if isinstance(row, dict):
                xv, yv = row.get(x_key), row.get(y_key)
            elif isinstance(row, (list, tuple)) and len(row) >= 2:
                xv, yv = row[0], row[1]
            else:
                raise ValueError("格式错误")
            if xv is None or yv is None:
                raise ValueError("缺列")
            xv, yv = float(xv), float(yv)
            if not (math.isfinite(xv) and math.isfinite(yv)):
                raise ValueError("非数值")
            xs.append(xv)
            ys.append(yv)
        except (ValueError, TypeError) as exc:
            notes.append("第 %d 行：%s，已剔除" % (i, exc))
    return np.asarray(xs, float), np.asarray(ys, float), notes


def fit_direct_shear(sigma: Sequence[Any], tau: Optional[Sequence[Any]] = None,
                     min_points: int = 3) -> Dict[str, Any]:
    """论文式 91–102：直剪数据 → c′,φ′ → σ_cm,σ_tm → A′,B′。

    两种调用：fit_direct_shear(sigma_array, tau_array)，或
    fit_direct_shear([(σ,τ),...]) / fit_direct_shear([{"sigma":..,"tau":..},...])。
    """
    if tau is None:
        pairs = sigma
    else:
        if len(sigma) != len(tau):
            return dict(ok=False, error="sigma 与 tau 长度不一致",
                        notes=["长度不一致，未执行拟合"])
        pairs = list(zip(sigma, tau))
    xs, ys, notes = _validate_pairs(pairs, "sigma", "tau")
    # 取对数前置闸
    keep: List[bool] = []
    for xv, yv in zip(xs, ys):
        if yv <= 0:
            notes.append("σ=%.4g：τ≤0，对数域非法，已剔除" % yv)
            keep.append(False)
        else:
            keep.append(True)
    xs, ys = xs[np.asarray(keep)], ys[np.asarray(keep)]
    n_valid, n_total = len(xs), len(pairs)
    if n_valid < min_points:
        return dict(ok=False, error="有效数据点不足 %d 个" % min_points,
                    notes=notes, n_valid=n_valid, n_total=n_total)

    # 式(91)：τ = c′ + σ tanφ′
    slope, intercept = np.polyfit(xs, ys, 1)
    c = float(intercept)
    phi = float(np.degrees(np.arctan(slope)))
    if c <= 0 or slope <= 0:
        return dict(ok=False, error="回归得到 c′≤0 或 tanφ′≤0，物理上不可接受",
                    notes=notes, n_valid=n_valid, n_total=n_total,
                    c=c, phi_deg=phi)

    sp, cp = math.sin(math.radians(phi)), math.cos(math.radians(phi))
    sigma_cm = 2.0 * c * cp / (1.0 - sp)
    sigma_tm = 2.0 * c * cp / (1.0 + sp)
    if sigma_cm <= 0 or sigma_tm <= 0:
        return dict(ok=False, error="名义强度非正", notes=notes,
                    n_valid=n_valid, n_total=n_total)

    # 式(97)–(102)：x=ln(σ+σ_tm), y=lnτ, y=a+B′x
    xlog = np.log(xs + sigma_tm)
    ylog = np.log(ys)
    Bp, a = np.polyfit(xlog, ylog, 1)
    Ap = float(np.exp(a - (1.0 - Bp) * math.log(sigma_cm)))
    Bp = float(Bp)

    pred = Ap * sigma_cm ** (1.0 - Bp) * (xs + sigma_tm) ** Bp
    ss_res = float(np.sum((ys - pred) ** 2))
    ss_tot = float(np.sum((ys - np.mean(ys)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    return dict(
        ok=True, notes=notes, n_valid=n_valid, n_total=n_total,
        c_kPa=c, phi_deg=phi, sigma_cm_kPa=sigma_cm, sigma_tm_kPa=sigma_tm,
        A=Ap, B=Bp, r2=r2, rmse_kPa=math.sqrt(ss_res / n_valid),
        equation="tau = %.6f * %.6f^(1-%.6f) * (sigma + %.6f)^%.6f"
                 % (Ap, sigma_cm, Bp, sigma_tm, Bp),
        data=[dict(sigma=float(x), tau=float(y), fitted=float(p))
              for x, y, p in zip(xs, ys, pred)],
        method="孙海朋老师论文第5节式(91)–(102)，论文原有方法",
        boundary="由直剪包线等效确定名义单轴强度；非严格上下界；"
                 "公布值与按式复算值并存，不静默改写。",
    )


def fit_load_curve(points: Sequence[Dict[str, float]], mode: str = "active",
                   params0: Optional[Dict[str, float]] = None,
                   bounds: Optional[Dict[str, Tuple[float, float]]] = None) -> Dict[str, Any]:
    """由 (h,q₁) 曲线反演 σ_c,A,B,σ_t（**本程序扩展**，非论文方法）。"""
    if not points:
        return dict(ok=False, error="荷载曲线数据为空")
    hs: List[float] = []
    qs: List[float] = []
    notes: List[str] = []
    for i, row in enumerate(points, start=1):
        try:
            h, q = float(row["h"]), float(row["q1"])
            if h <= 0 or not math.isfinite(h) or not math.isfinite(q):
                raise ValueError("h>0 且数值有限")
            hs.append(h)
            qs.append(q)
        except (KeyError, ValueError, TypeError) as exc:
            notes.append("第 %d 行：%s，已剔除" % (i, exc))
    if len(hs) < 4:
        return dict(ok=False, error="有效点少于 4 个，四参数不可辨识", notes=notes)

    # 基座与 L1 默认工况一致，避免反演时 gamma/q2/l 与正演口径错配
    base = dict(L1_DEFAULT_PARAMS)
    if params0:
        base.update({k: v for k, v in params0.items() if k in base})
    lo = dict(sigma_c=1.0, A=1e-4, B=1e-4, sigma_t=0.0)
    hi = dict(sigma_c=1e5, A=5.0, B=1.0, sigma_t=1e4)
    if bounds:
        for k, (l, u) in bounds.items():
            if k in lo:
                lo[k], hi[k] = float(l), float(u)
    keys = ["sigma_c", "A", "B", "sigma_t"]
    x0 = np.asarray([base[k] for k in keys], float)
    lb = np.asarray([lo[k] for k in keys], float)
    ub = np.asarray([hi[k] for k in keys], float)

    def residual(x: np.ndarray) -> np.ndarray:
        p = dict(base)
        p.update(zip(keys, [float(v) for v in x]))
        out: List[float] = []
        for h, qobs in zip(hs, qs):
            p["h"] = h
            try:
                q = float(solve(p, mode).q1a if mode == "active" else solve(p, mode).q1b)
                out.append((q - qobs) / max(abs(qobs), 1.0))
            except Exception:
                out.append(1e6)
        return np.asarray(out, float)

    best = None
    for scale in (1.0, 0.6, 1.5):
        start = np.clip(x0 * scale, lb + 1e-9, ub - 1e-9)
        try:
            res = least_squares(residual, start, bounds=(lb, ub),
                                max_nfev=400, xtol=1e-10, ftol=1e-10)
            if best is None or res.cost < best.cost:
                best = res
        except Exception:
            continue
    if best is None:
        return dict(ok=False, error="反演求解失败", notes=notes)

    fitted = {k: float(v) for k, v in zip(keys, best.x)}
    pred = []
    for h, qobs in zip(hs, qs):
        p = dict(base)
        p.update(fitted)
        p["h"] = h
        try:
            r = solve(p, mode)
            q = float(r.q1a if mode == "active" else r.q1b)
        except Exception:
            q = float("nan")
        pred.append(dict(h=h, observed=qobs, fitted=q))
    y = np.asarray([p["observed"] for p in pred], float)
    yh = np.asarray([p["fitted"] for p in pred], float)
    ss_res = float(np.sum((y - yh) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    return dict(
        ok=True, notes=notes, params=fitted, mode=mode,
        r2=1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0,
        rmse_kPa=math.sqrt(max(ss_res, 0.0) / len(y)),
        cost=float(best.cost), data=pred,
        identifiability="四参数由单条曲线反演可能多解；已做三起点搜索，"
                        "仍需以直剪/三轴试验独立约束 A、B。",
        method="scipy.optimize.least_squares（本程序扩展，非论文方法）",
        boundary="扩展反演，不冒充论文方法；拟合值不是唯一真值。",
    )


def _hb_power_tau(sigma: np.ndarray, A: float, B: float,
                  sc: float, st: float) -> np.ndarray:
    return A * sc ** (1.0 - B) * (sigma + st) ** B


def convert_criterion(direction: str, params: Dict[str, float],
                      sigma_ref: float = 100.0,
                      sigma_range: Tuple[float, float] = (10.0, 500.0),
                      npts: int = 80) -> Dict[str, Any]:
    """四方向准则互换。除论文退化条件外均标扩展/近似。"""
    d = direction
    try:
        if d == "mc_to_power":
            c, phi = float(params["c"]), float(params["phi_deg"])
            sp, cp = math.sin(math.radians(phi)), math.cos(math.radians(phi))
            scm = 2.0 * c * cp / (1.0 - sp)
            stm = 2.0 * c * cp / (1.0 + sp)
            # B=1 精确退化：A=tanφ, σt=c/tanφ
            A = math.tan(math.radians(phi))
            st = c / A
            return dict(ok=True, direction=d, identity="论文精确退化（B=1）",
                        result=dict(A=A, B=1.0, sigma_c=scm, sigma_t=st,
                                    sigma_cm=scm, sigma_tm=stm),
                        note="B=1 时幂型 HB 退化为 τ=A(σ+σt)，令 A=tanφ′、Aσt=c′ 即 MC。",
                        boundary="仅 B=1 为论文精确退化；一般 B 需直剪数据按论文式(91–102)回归。")
        if d == "power_to_mc":
            A, B = float(params["A"]), float(params["B"])
            sc, st = float(params["sigma_c"]), float(params["sigma_t"])
            sref = float(sigma_ref)
            tau = float(_hb_power_tau(np.asarray([sref]), A, B, sc, st)[0])
            dtau = B * tau / (sref + st)
            c_eq = tau - sref * dtau
            phi_eq = math.degrees(math.atan(dtau))
            exact = abs(B - 1.0) < 1e-9
            return dict(ok=True, direction=d,
                        identity="论文精确退化" if exact else "局部切线等效（扩展/近似）",
                        result=dict(c=c_eq, phi_deg=phi_eq, sigma_ref=sref),
                        note="在 σ=%.4g kPa 处取切线得等效 c′、φ′。" % sref,
                        boundary="一般 B 的等效 MC 依赖参考围压，不是全域等价；"
                                 "B=1 时与论文退化条件一致。")
        if d == "standard_to_power":
            sci = float(params["sigma_ci"])
            mb, s = float(params["mb"]), float(params["s"])
            a = float(params.get("a", 0.5))
            if sci <= 0 or mb <= 0 or s <= 0:
                return dict(ok=False, error="σ_ci、m_b、s 必须 >0")
            lo, hi = float(sigma_range[0]), float(sigma_range[1])
            s3 = np.linspace(0.0, hi * 0.5, npts)
            sig1 = s3 + sci * (mb * s3 / sci + s) ** a
            centers = 0.5 * (sig1 + s3)
            radii = 0.5 * (sig1 - s3)
            sg = np.linspace(lo, hi, npts)
            tau_env = np.zeros_like(sg)
            for i, x in enumerate(sg):
                valid = np.abs(x - centers) <= radii
                if np.any(valid):
                    tau_env[i] = float(np.max(np.sqrt(np.maximum(
                        radii[valid] ** 2 - (x - centers[valid]) ** 2, 0.0))))
            st_est = sci * s / mb
            keep = (tau_env > 0) & (sg + st_est > 0)
            if np.count_nonzero(keep) < 5:
                return dict(ok=False, error="广义 HB 包点不足，无法拟合")
            xlog = np.log(sg[keep] + st_est)
            ylog = np.log(tau_env[keep])
            Bp, aa = np.polyfit(xlog, ylog, 1)
            Ap = float(np.exp(aa - (1.0 - Bp) * math.log(sci)))
            return dict(ok=True, direction=d, identity="扩展（本程序实现）",
                        result=dict(A=Ap, B=float(Bp), sigma_c=sci, sigma_t=st_est),
                        note="在 σ∈[%.4g,%.4g] kPa 内以广义 HB 的 Mohr 圆族上包点"
                             "做对数线性回归。" % (lo, hi),
                        boundary="非论文原有换算；上包点为数值构造，A/B 依赖拟合区间。")
        if d == "power_to_standard":
            A, B = float(params["A"]), float(params["B"])
            sc, st = float(params["sigma_c"]), float(params["sigma_t"])
            lo, hi = float(sigma_range[0]), float(sigma_range[1])
            sg = np.linspace(lo, hi, npts)
            tau = _hb_power_tau(sg, A, B, sc, st)
            st_est = st
            sci0 = max(sc, 1.0)

            def resid(x: np.ndarray) -> np.ndarray:
                sci, mb, ss = x
                if sci <= 0 or mb <= 0 or ss <= 0:
                    return np.full_like(sg, 1e6)
                s3 = np.linspace(0.0, hi * 0.5, npts)
                sig1 = s3 + sci * (mb * s3 / sci + ss) ** 0.5
                centers = 0.5 * (sig1 + s3)
                radii = 0.5 * (sig1 - s3)
                pred = np.zeros_like(sg)
                for i, xx in enumerate(sg):
                    valid = np.abs(xx - centers) <= radii
                    if np.any(valid):
                        pred[i] = float(np.max(np.sqrt(np.maximum(
                            radii[valid] ** 2 - (xx - centers[valid]) ** 2, 0.0))))
                return (pred - tau) / np.maximum(tau, 1.0)

            res = least_squares(resid, [sci0, 1.0, 0.1],
                                bounds=([1.0, 1e-4, 1e-6], [1e6, 100.0, 10.0]),
                                max_nfev=300)
            return dict(ok=True, direction=d, identity="扩展（本程序实现，欠定）",
                        result=dict(sigma_ci=float(res.x[0]), mb=float(res.x[1]),
                                    s=float(res.x[2]), a=0.5, sigma_t=st_est),
                        note="固定 a=0.5 后拟合 σ_ci,m_b,s；在 σ∈[%.4g,%.4g] kPa 内匹配幂型包线。" % (lo, hi),
                        boundary="欠定反演，需给出拟合区间与残差；不冒充论文换算。")
        return dict(ok=False, error="未知转换方向：%r" % d)
    except (KeyError, ValueError, TypeError) as exc:
        return dict(ok=False, error="参数错误：%s" % exc)


def selfcheck_params_fit() -> Dict[str, Any]:
    """内核自检：论文算例复算、校验闸、退化与往返一致性。"""
    checks: Dict[str, Any] = {}
    r = fit_direct_shear(PAPER_SHEAR_DATA)
    checks["paper_fit_ok"] = bool(r["ok"])
    if r["ok"]:
        checks["paper_c_phi"] = abs(r["c_kPa"] - 75.32) < 0.05 and abs(r["phi_deg"] - 26.99) < 0.05
        checks["paper_A_B"] = abs(r["A"] - 0.6338) < 0.01 and abs(r["B"] - 0.8066) < 0.01
        checks["published_within_2pct"] = abs(r["A"] - PAPER_PUBLISHED["A"]) / PAPER_PUBLISHED["A"] < 0.02 and abs(r["B"] - PAPER_PUBLISHED["B"]) / PAPER_PUBLISHED["B"] < 0.02
    else:
        checks["paper_c_phi"] = checks["paper_A_B"] = checks["published_within_2pct"] = False
    bad = fit_direct_shear([(50.0, 0.0), (100.0, -3.0), (150.0, 152.4),
                            (200.0, 153.6), (250.0, 203.8)])
    # 5 点中 2 点 τ≤0 应被对数域闸剔除，剩 3 点仍可拟合；验证"剔除"而非"拒绝拟合"
    checks["log_guard"] = (bad["n_valid"] == 3 and len(bad["notes"]) >= 2)
    mc2 = convert_criterion("mc_to_power", dict(c=75.33, phi_deg=27.0))
    checks["mc_to_power_b1"] = mc2["ok"] and abs(mc2["result"]["B"] - 1.0) < 1e-12
    p2mc = convert_criterion("power_to_mc", dict(A=math.tan(math.radians(27.0)), B=1.0,
                                                 sigma_c=241.94, sigma_t=75.33/math.tan(math.radians(27.0))))
    checks["power_to_mc_b1"] = p2mc["ok"] and abs(p2mc["result"]["phi_deg"] - 27.0) < 0.01
    s2p = convert_criterion("standard_to_power", dict(sigma_ci=500.0, mb=1.0, s=0.1, a=0.5))
    checks["standard_to_power"] = bool(s2p["ok"]) and 0 < s2p["result"]["B"] <= 1.2
    p2s = convert_criterion("power_to_standard", dict(A=0.6, B=0.5, sigma_c=500.0, sigma_t=50.0))
    checks["power_to_standard"] = bool(p2s["ok"]) and p2s["result"]["sigma_ci"] > 0
    checks["identity_labels"] = ("论文" in mc2.get("identity", "") and "扩展" in s2p.get("identity", ""))
    checks["all_pass"] = all(v for k, v in checks.items() if k != "all_pass")
    return checks


if __name__ == "__main__":
    import json
    print(json.dumps(selfcheck_params_fit(), indent=2, ensure_ascii=False))
    print(json.dumps(fit_direct_shear(PAPER_SHEAR_DATA), indent=2, ensure_ascii=False))
