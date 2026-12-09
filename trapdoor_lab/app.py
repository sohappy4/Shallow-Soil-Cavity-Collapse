# -*- coding: utf-8 -*-
"""
app.py —— 活门试验数值模拟程序 本地 Web 服务
=================================================
只用 Python 标准库 http.server，不依赖 Flask/PySide6（麒麟 aarch64 装不上）。
浏览器打开 http://127.0.0.1:8765 即可使用。

运行：  python3 app.py
退出：  终端按 Ctrl+C
"""
from __future__ import annotations

import json
import io
import os
import sys
import base64
import hashlib
import platform
import subprocess
import datetime
import webbrowser
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def provenance(params, mode: str = "active") -> dict:
    """可复现性元数据（方案第七章要求）：参数快照 + 代码指纹 + 依赖版本 + 时间。

    git commit 读不到时写 unknown，不伪造；代码指纹取全部计算模块的 sha256。
    """
    modules = ["app.py", "collapse_kernel.py", "plots.py", "l2_shooting.py",
               "l3_rate.py", "gtt.py", "benchmarks.py", "collapse_anim.py",
               "fem2d.py", "fem_anim.py", "fela.py", "dem2d.py",
               "dem_backend.py", "cone3d.py", "cases.py", "params_fit.py", "centrifuge.py"]
    digest = hashlib.sha256()
    for name in modules:
        path = os.path.join(HERE, name)
        if os.path.exists(path):
            with open(path, "rb") as f:
                digest.update(name.encode("utf-8"))
                digest.update(f.read())
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=os.path.dirname(HERE),
            stderr=subprocess.DEVNULL).decode("utf-8").strip()
    except Exception:
        commit = "unknown"
    import numpy
    import scipy
    import matplotlib
    return dict(
        timestamp=datetime.datetime.now().isoformat(timespec="seconds"),
        params=dict(params), mode=mode,
        git_commit=commit,
        code_sha256=digest.hexdigest(),
        dependencies=dict(python=platform.python_version(),
                          numpy=numpy.__version__, scipy=scipy.__version__,
                          matplotlib=matplotlib.__version__),
    )


def _fig_b64(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from collapse_kernel import (
    DEFAULT_PARAMS, PRESETS, solve, figure_data, reproduce_tables, ParamsError,
)
from plots import render_all
from l2_shooting import solve_shooting
from l3_rate import solve_rate, DEFAULT_RATE_PARAMS
from gtt import (
    tangent_params, table_13_2, check_table_13_2,
    dissipation_bracket, mechanism_scan, tau_envelope, chord_tau,
)
from benchmarks import (
    saturation_anchor, LITERATURE_ANCHORS, check_literature_anchors,
)
from collapse_anim import build_animation
from fem2d import solve_fem, DEFAULT_FEM_PARAMS, selfcheck_dp
from fem_anim import build_fem_animation
from fela import solve_fela, fela_figure_data
from dem2d import solve_dem, selfcheck_dem, DEFAULT_DEM_PARAMS
from dem_backend import run_backend, selfcheck_backend, make_request
from cone3d import solve_cone, critical_depth, selfcheck_cone, DEFAULT_CONE_PARAMS
from cases import (ENGINEERING_CASES, CASE_TEMPLATES, evaluate_case,
                   evaluate_all, case_summary, selfcheck_cases)
from params_fit import (fit_direct_shear, fit_load_curve, convert_criterion,
                        selfcheck_params_fit, PAPER_SHEAR_DATA, PAPER_PUBLISHED)
from centrifuge import centrifuge_case, selfcheck_centrifuge
from axisym_types import AxisymInput, provenance as ax_provenance
from axisym_core import solve_axisym_b1, selfcheck_axisym_core
from axisym_fields import solve_axisym_fields, selfcheck_axisym_fields
from axisym_calib import solve_calibration, selfcheck_axisym_calib
from axisym_thresholds import solve_thresholds, selfcheck_axisym_thresholds
from axisym_loads import solve_axisym_loads, selfcheck_axisym_loads
from axisym_general_b import solve_general_b, selfcheck_axisym_general_b
from axisym_map import solve_axisym_map, selfcheck_axisym_map
from axisym_fem import solve_axisym_fem, selfcheck_axisym_fem
from axisym_fela import solve_axisym_fela, selfcheck_axisym_fela

PORT = int(os.environ.get("TRAPDOOR_PORT", "8765"))

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>浅埋土洞活门试验数值模拟程序</title>
<style>
  :root { --bg:#f5f6f8; --card:#fff; --ink:#1c1e22; --muted:#666; --line:#dde1e6;
          --blue:#2f6fb0; --warn:#b36b00; --ok:#1a7f37; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--ink);
         font-family:"Noto Sans CJK SC","Microsoft YaHei",sans-serif; font-size:14px; }
  header { background:#fff; border-bottom:1px solid var(--line); padding:14px 22px; }
  header h1 { margin:0; font-size:19px; }
  header p { margin:4px 0 0; color:var(--muted); font-size:12px; }
  .wrap { display:grid; grid-template-columns:320px 1fr; gap:16px; padding:16px 22px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:8px; padding:14px 16px; }
  h2 { font-size:15px; margin:0 0 10px; padding-bottom:8px; border-bottom:1px solid var(--line); }
  label { display:block; margin:9px 0 3px; font-size:12px; color:var(--muted); }
  input, select, button { width:100%; padding:7px 9px; border:1px solid var(--line);
                          border-radius:5px; font-size:13px; background:#fff; font-family:inherit; }
  button { cursor:pointer; background:var(--blue); color:#fff; border:0; font-weight:600; margin-top:12px; }
  button.ghost { background:#eef2f7; color:var(--ink); margin-top:6px; }
  .row { display:grid; grid-template-columns:1fr 1fr; gap:8px; }
  .kv { display:grid; grid-template-columns:1fr 1fr; gap:6px 12px; font-size:13px; margin:6px 0; }
  .kv span:nth-child(odd) { color:var(--muted); }
  .banner { padding:10px 12px; border-radius:6px; margin:10px 0; font-size:13px; }
  .banner.ok { background:#e8f5ec; color:var(--ok); }
  .banner.warn { background:#fff4e0; color:var(--warn); }
  .grid { display:grid; grid-template-columns:1fr 1fr; gap:14px; }
  figure { margin:0; background:#fff; border:1px solid var(--line); border-radius:8px; padding:8px; }
  figure img { width:100%; display:block; }
  figcaption { text-align:center; font-size:12px; color:var(--muted); padding:4px 0; }
  table { border-collapse:collapse; width:100%; font-size:12px; margin-top:8px; }
  th,td { border:1px solid var(--line); padding:5px 7px; text-align:right; }
  th { background:#f0f2f5; }
  .note { color:var(--muted); font-size:12px; line-height:1.7; }
  details { margin-top:12px; }
  summary { cursor:pointer; color:var(--blue); }
  #err { color:#b00020; font-size:12px; min-height:16px; }
  nav#topnav { display:flex; flex-wrap:wrap; gap:6px; padding:10px 22px;
               background:#fff; border-bottom:1px solid var(--line); }
  nav#topnav button { width:auto; margin:0; padding:7px 12px; font-size:12px;
                      background:#eef2f7; color:var(--ink); font-weight:400; }
  nav#topnav button.active { background:var(--blue); color:#fff; font-weight:500; }
  .view { display:none; padding:16px 22px; }
  .view.on { display:block; }
  .view h2 { font-size:16px; }
  .home-hero { background:#fff; border:1px solid var(--line); border-radius:10px;
               padding:14px 18px; }
  .home-hero svg { width:100%; height:auto; display:block; background:#fbfcfe;
                   border:1px solid var(--line); border-radius:6px; }
  .home-ctrl { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-top:10px; }
  .home-ctrl button, .home-ctrl select { width:auto; margin:0; padding:6px 12px; font-size:12px; }
  .entry-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr));
                gap:12px; margin-top:14px; }
  .entry-card { background:#fff; border:1px solid var(--line); border-radius:8px;
                padding:14px; cursor:pointer; }
  .entry-card:hover { border-color:var(--blue); }
  .entry-card b { display:block; font-size:14px; margin-bottom:6px; }
  .entry-card span { font-size:12px; color:var(--muted); }
  .subtabs { display:flex; gap:6px; margin:10px 0; }
  .subtabs button { width:auto; margin:0; padding:6px 12px; font-size:12px; }
  .subtabs button.active { background:var(--blue); color:#fff; }
  .subview { display:none; }
  .subview.on { display:block; }
</style>
</head>
<body>
<header>
  <h1>浅埋土洞活门试验数值模拟程序</h1>
  <p>理论依据：专著《浅埋土洞坍塌：形态、临界埋深与统一变分理论》 / JRMGE 配套论文　·　单位：kPa、m、kN/m³</p>
</header>
<nav id="topnav">
  <button type="button" data-view="home" class="active">主界面</button>
  <button type="button" data-view="params">材料参数</button>
  <button type="button" data-view="active">主动坍塌模拟</button>
  <button type="button" data-view="passive">被动顶起模拟</button>
  <button type="button" data-view="numeric">数值计算</button>
  <button type="button" data-view="axisym">三维圆形土洞</button>
  <button type="button" data-view="one_g">1 g 试验</button>
  <button type="button" data-view="centrifuge">离心试验</button>
  <button type="button" data-view="dem">离散元试验</button>
  <button type="button" data-view="flow">颗粒流试验</button>
  <button type="button" data-view="knowledge">基础知识</button>
</nav>

<section id="view-home" class="view on">
  <div class="home-hero">
    <b>浅埋土洞 · 活门试验：主动塌落与被动顶起</b>
    <div class="note" style="margin:6px 0 10px">按论文 Fig. 1 图面语言绘制的持续演示动画。
      左：主动塌落（活门下移、滑面内倾）；右：被动顶起（底板抬升、滑面外倾）。</div>
    <svg id="heroSvg" viewBox="0 0 900 420" role="img" aria-label="主动坍塌与被动顶起往复示意动画"></svg>
    <div class="home-ctrl">
      <button type="button" onclick="setHeroMorph('funnel')">漏斗</button>
      <button type="button" onclick="setHeroMorph('urn')">瓮形</button>
      <button type="button" onclick="setHeroMorph('shaft')">井筒</button>
      <button type="button" onclick="toggleHero()">播放 / 暂停</button>
      <button type="button" onclick="stepHero()">单步</button>
      <span id="heroState" class="note">形态：瓮形 · 播放中</span>
    </div>
    <div class="note" style="margin-top:8px;color:#a00">
      <b>边界：</b>本图为运动学示意，不是有限元应力场、不是离散元颗粒接触求解，
      不输出任何应力/塑性区数值。三形态只改变示意曲率；物理形态由 Ω–ψ₀ 分区判别，
      在具体工况视图的结果面板给出。
    </div>
  </div>
  <div class="entry-grid">
    <div class="entry-card" onclick="showView('params')"><b>材料参数</b><span>直接设定 / 试验数据拟合 / 准则互换</span></div>
    <div class="entry-card" onclick="showView('active')"><b>主动坍塌模拟</b><span>解析解 / 计算结果 / 坍塌图示意</span></div>
    <div class="entry-card" onclick="showView('passive')"><b>被动顶起模拟</b><span>解析解 / 计算结果 / 顶起图示意</span></div>
    <div class="entry-card" onclick="showView('numeric')"><b>数值计算</b><span>FEM / FELA / 三维锥形极限平衡</span></div>
  </div>
</section>

<section id="view-params" class="view">
  <h2>材料参数</h2>
  <div class="note">八个 L1 主参数在此统一设定；ψ₀ 由式 (38) 从 Ω、A、B 反算，只读显示。
    拟合通道见子标签"试验数据拟合"。</div>
  <div class="subtabs">
    <button type="button" class="active" data-sub="p-set">直接设定</button>
    <button type="button" data-sub="p-fit">试验数据拟合</button>
    <button type="button" data-sub="p-conv">准则互换</button>
  </div>
  <div id="p-set" class="subview on"><div id="slot-params"></div></div>
  <div id="p-fit" class="subview">
    <div class="note">两条拟合通道。① 直剪数据 → c′/φ′ → 幂型 HB 的 A′/B′（论文第 5 节式 91–102，
      论文原有方法）；② 活门荷载曲线 (h,q₁) → 四参数反演（本程序扩展，非论文方法）。
      拟合值不是唯一真值，公布值与按式复算值并存。</div>
    <div class="subtabs" style="margin-top:6px">
      <button type="button" class="active" data-sub="f-shear">① 直剪拟合</button>
      <button type="button" data-sub="f-curve">② 荷载曲线反演</button>
    </div>
    <div id="f-shear" class="subview on">
      <label>直剪数据（每行一对：σ τ，单位 kPa；可粘贴 CSV / 空格分隔）</label>
      <textarea id="fitShearText" rows="7" style="width:100%;font-family:monospace;font-size:12px"
        placeholder="50 100.5&#10;100 138.1&#10;150 152.4&#10;..."></textarea>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px">
        <button type="button" onclick="loadPaperShear()">载入论文表 1 数据</button>
        <button type="button" onclick="runFit('direct_shear')">开始拟合</button>
        <button type="button" class="ghost" onclick="applyFitParams()">拟合结果写入主参数</button>
      </div>
      <div id="fitShearOut" class="note" style="margin-top:10px"></div>
    </div>
    <div id="f-curve" class="subview">
      <div class="note">由 (h,q₁) 曲线反演 σ_c、A、B、σ_t。四参数由单条曲线反演可能多解，
        需以直剪/三轴试验独立约束 A、B。</div>
      <label>荷载曲线数据（每行：h q₁，单位 m / kPa）</label>
      <textarea id="fitCurveText" rows="6" style="width:100%;font-family:monospace;font-size:12px"
        placeholder="1.0 620&#10;2.0 980&#10;3.0 1150&#10;..."></textarea>
      <label>工况</label>
      <select id="fitCurveMode"><option value="active">主动塌落</option>
        <option value="passive">被动顶起</option></select>
      <div style="margin-top:8px">
        <button type="button" onclick="runFit('load_curve')">开始反演</button>
        <button type="button" class="ghost" onclick="applyFitParams()">反演结果写入主参数</button>
      </div>
      <div id="fitCurveOut" class="note" style="margin-top:10px"></div>
    </div>
  </div>
  <div id="p-conv" class="subview">
    <div class="note">准则互换。仅「莫尔–库伦 ↔ 幂型 HB（B=1）」为论文精确退化；
      其余方向均为本程序扩展/近似，依赖参考围压与拟合区间，不冒充论文原有换算。</div>
    <label>转换方向</label>
    <select id="convDir" onchange="renderConvForm()">
      <option value="mc_to_power">莫尔–库伦 → 幂型 HB（B=1 精确退化）</option>
      <option value="power_to_mc">幂型 HB → 莫尔–库伦（局部切线等效）</option>
      <option value="standard_to_power">普通 HB → 幂型 HB（扩展）</option>
      <option value="power_to_standard">幂型 HB → 普通 HB（扩展·欠定）</option>
    </select>
    <div id="convForm"></div>
    <button type="button" onclick="runConvert()">执行转换</button>
    <div id="convOut" class="note" style="margin-top:10px"></div>
  </div>
</section>

<section id="view-active" class="view">
  <h2>主动坍塌模拟</h2>
  <div class="subtabs">
    <button type="button" class="active" data-sub="a-solve">解析解计算</button>
    <button type="button" data-sub="a-result">计算结果展示</button>
    <button type="button" data-sub="a-sketch">坍塌图示意</button>
  </div>
  <div id="a-solve" class="subview on"><div id="slot-active"></div></div>
  <div id="a-result" class="subview">
    <div class="note">本面板与「解析解计算」计算台同源：每次点「开始计算」后自动同步。
      整体 / 局部分支按 h 与 h_cr 判定，见顶部横幅。</div>
    <div id="a-result-banner"></div>
    <div class="kv" id="a-result-kv"></div>
    <div class="grid" id="a-result-figs"></div>
    <div class="note" style="margin-top:8px;color:#a00">
      <b>局部坍塌：</b>当 h&gt;h_cr 时不发生整体贯通塌落；专著对局部坍塌无闭式表达，
      此处只给静力 / 极限解，不输出虚构的局部形态数据。
    </div>
    <div style="margin-top:10px"><button type="button" class="ghost" onclick="mountCases('active')">算例库：专著第 19 章五工程案例</button></div>
    <div id="a-cases-mount"></div>
  </div>
  <div id="a-sketch" class="subview">
    <div class="note">由当前求解参数驱动的坍塌几何示意（调用 collapse_anim.py 逐帧几何），
      按论文 Fig.1 图面语言标注滑面、出露点与活门。属运动学演示，非应力场。</div>
    <div style="display:grid;grid-template-columns:minmax(0,1fr) 240px;gap:12px;align-items:start">
      <div>
        <svg id="sketchActiveSvg" viewBox="0 0 620 430" width="100%" style="background:#fbfcfe;border:1px solid var(--line);border-radius:4px"></svg>
        <input id="sketchActiveSlider" type="range" min="0" max="1000" value="0" oninput="drawSketch('active')" style="padding:0;width:100%">
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" onclick="runSketch('active')">由当前参数生成示意</button>
          <button type="button" class="ghost" onclick="toggleSketch('active')">播放 / 暂停</button>
        </div>
      </div>
      <div id="sketchActiveInfo" class="note" style="line-height:1.7"></div>
    </div>
  </div>
</section>

<section id="view-passive" class="view">
  <h2>被动顶起模拟</h2>
  <div class="subtabs">
    <button type="button" class="active" data-sub="v-solve">解析解计算</button>
    <button type="button" data-sub="v-result">计算结果展示</button>
    <button type="button" data-sub="v-sketch">顶起图示意</button>
  </div>
  <div id="v-solve" class="subview on"><div id="slot-passive"></div></div>
  <div id="v-result" class="subview">
    <div class="note">被动支按专著不设 h_cr 门控；顶起荷载 q₁ 为输出。本面板与计算台同源，自动同步。</div>
    <div id="v-result-banner"></div>
    <div class="kv" id="v-result-kv"></div>
    <div class="grid" id="v-result-figs"></div>
    <div class="note" style="margin-top:8px;color:#a00">
      <b>注意：</b>被动镜像是主动滑面关于洞中线的几何映射，用于校核；不输出与之不同的强度场。
    </div>
    <div style="margin-top:10px"><button type="button" class="ghost" onclick="mountCases('passive')">算例库：专著第 19 章五工程案例</button></div>
    <div id="v-cases-mount"></div>
  </div>
  <div id="v-sketch" class="subview">
    <div class="note">被动顶起几何示意：底板抬升、滑面外倾；由同组参数按被动工况驱动。
      属运动学演示，非应力场。</div>
    <div style="display:grid;grid-template-columns:minmax(0,1fr) 240px;gap:12px;align-items:start">
      <div>
        <svg id="sketchPassiveSvg" viewBox="0 0 620 430" width="100%" style="background:#fbfcfe;border:1px solid var(--line);border-radius:4px"></svg>
        <input id="sketchPassiveSlider" type="range" min="0" max="1000" value="0" oninput="drawSketch('passive')" style="padding:0;width:100%">
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" onclick="runSketch('passive')">由当前参数生成示意</button>
          <button type="button" class="ghost" onclick="toggleSketch('passive')">播放 / 暂停</button>
        </div>
      </div>
      <div id="sketchPassiveInfo" class="note" style="line-height:1.7"></div>
    </div>
  </div>
</section>

<section id="view-numeric" class="view">
  <h2>数值计算</h2>
  <div class="note">有限元力学场、极限分析上下界、三维锥形极限平衡。三者理论族不同，不做同一性对照。
    计算台（参数与按钮）在第一个子标签内；结果自动同步到各子标签镜像。</div>
  <div class="subtabs">
    <button type="button" class="active" data-sub="n-fem">① FEM 力学场</button>
    <button type="button" data-sub="n-fela">② FELA 上下界</button>
    <button type="button" data-sub="n-cone">③ 三维锥形</button>
  </div>
  <div id="n-fem" class="subview on">
    <div id="slot-numeric"></div>
    <div class="note" style="margin-top:10px;color:#a00">
      <b>边界：</b>FEM 为 DP 圆化本构的小变形理想弹塑性，非严格 FELA 上下界；
      应力/塑性区是数值解，定性—半定量扩展。
    </div>
    <div id="n-fem-mirror"></div>
  </div>
  <div id="n-fela" class="subview">
    <div class="note">线性规划极限分析：内接屈服多面体给抗力下限、外接给上限，主动支护压力夹逼方向反转。
      在第一个子标签的计算台点「FELA 极限分析上下界夹逼」即可计算，结果同步到此处。</div>
    <div class="note" style="color:#a00">
      <b>边界：</b>非 SOCP 圆锥规划；下限与 ψ 无关，Davis 折减单独报告；
      h/D&gt;1.4 标记 out-of-range，不给夹逼结论。
    </div>
    <div id="n-fela-mirror"></div>
  </div>
  <div id="n-cone" class="subview">
    <div class="note">轴对称三维极限平衡：漏斗 / 瓮形 / 井筒三形态，自重与侧摩阻积分求支护压力；
      在第一个子标签的计算台点「三维锥形极限平衡」即可计算，结果同步到此处。</div>
    <div class="note" style="color:#a00">
      <b>边界：</b>不是三维 FEM / FELA，仅为量级对照；与 L1 二维解不同族。
    </div>
    <div id="n-cone-mirror"></div>
  </div>
</section>

<section id="view-axisym" class="view">
  <h2>三维圆形土洞 · 轴对称变分与数值分析</h2>
  <div class="note">理论依据：圆形活门轴对称变分极限分析论文。Kθ 专指环向应力比 σθ/σr，
    不是程序已有侧压系数 K，也不是 K₀/Ka/Kp。Kθ 与 ξ 必须联合标定，禁止单参数退化。</div>
  <div class="grid" style="margin-top:10px">
    <div class="card">
      <div class="row">
        <div><label>活门半径 a (m)</label><input id="ax_a" type="number" value="2.5" step="0.1"></div>
        <div><label>覆土 h (m)</label><input id="ax_h" type="number" value="4.0" step="0.1"></div>
        <div><label>重度 γ (kN/m³)</label><input id="ax_gamma" type="number" value="18" step="0.5"></div>
        <div><label>地表超载 q₂ (kPa)</label><input id="ax_q2" type="number" value="10" step="1"></div>
        <div><label>σc (kPa)</label><input id="ax_sigma_c" type="number" value="100" step="5"></div>
        <div><label>σt (kPa)</label><input id="ax_sigma_t" type="number" value="20" step="1"></div>
        <div><label>A</label><input id="ax_A" type="number" value="0.5" step="0.05"></div>
        <div><label>B</label><input id="ax_B" type="number" value="1.0" step="0.05"></div>
        <div><label>Kθ = σθ/σr</label><input id="ax_Ktheta" type="number" value="0.80" step="0.01"></div>
        <div><label>ξ = r₂/a</label><input id="ax_xi" type="number" value="0.70" step="0.01"></div>
      </div>
      <label>工况</label>
      <select id="ax_mode"><option value="active">主动坍塌（ξ&lt;1）</option><option value="passive">被动顶起（ξ&gt;1）</option></select>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
        <button type="button" onclick="runAxisym('profile')">① 解析滑面与场</button>
        <button type="button" onclick="runAxisym('fields')">② τ / ψ / σn 场</button>
        <button type="button" onclick="runAxisym('calibrate')">③ Kθ–ξ 标定</button>
        <button type="button" onclick="runAxisym('paths')">④ 路径 A/B/C</button>
        <button type="button" onclick="runAxisym('thresholds')">⑤ h_cr / η / h_sat</button>
        <button type="button" onclick="runAxisym('loads')">⑥ 双支非镜像荷载</button>
        <button type="button" onclick="runAxisym('general-b')">⑦ 一般 B 数值场</button>
        <button type="button" onclick="runAxisym('map')">⑧ (Ω,Kθ) 骨架</button>
        <button type="button" onclick="runAxisym('fem')">⑨ 轴对称 FEM</button>
        <button type="button" onclick="runAxisym('fela')">⑩ 轴对称 FELA</button>
        <button type="button" onclick="runAxisym('report')">⑪ 汇总报告</button>
      </div>
    </div>
    <div class="card">
      <b>结果面板</b>
      <div id="ax-out" class="note">点击左侧任一按钮开始计算。</div>
      <svg id="axSvg" viewBox="0 0 520 300" role="img" aria-label="轴对称子午面示意" style="width:100%;height:auto"></svg>
      <div class="note" style="color:#a00;margin-top:8px">
        <b>边界：</b>B=1 闭式族为条件严格；被动外扩、压力比为候选/工程近似；
        一般 B 图版未导出；轴对称 FEM/FELA 不是论文意义的 r₂ 驻值求解。
      </div>
    </div>
  </div>
</section>

<section id="view-one_g" class="view">
  <h2>1 g 试验模拟</h2>
  <div class="note">定位：<b>工况复算 + 文献锚点对照</b>，不冒充能复现文献试验。
    用 L1/L2 按 1g 条件计算，与 benchmarks.py 的 10 项 1g 锚点（多为门槛/范围值）逐条对照；
    锚点只作核验，不用于拟合。</div>
  <button type="button" onclick="runBench2()">1g / 离心文献锚点核验</button>
  <button type="button" class="ghost" onclick="showView('active')">到主动工况计算台</button>
  <div id="one_g-mirror"></div>
  <div id="slot-one_g"></div>
</section>
<section id="view-centrifuge" class="view">
  <h2>离心试验模块</h2>
  <div class="note" style="color:#a00"><b>身份：</b>N 倍重力相似律为<b>程序扩展</b>（横向引用岩土离心模型通用相似律），
    <b>专著无对应公式</b>。相似律只做物理量缩放，力学结果仍由 L1/L2 求解；锚点只核验不拟合。</div>
  <div class="row" style="max-width:420px">
    <div><label>离心加速度倍数 N</label><input id="cf_N" type="number" value="100" step="10"></div>
    <div><label>工况</label><select id="cf_mode"><option value="active">主动</option><option value="passive">被动</option></select></div>
  </div>
  <button type="button" onclick="runCentrifuge()">计算 N 倍重力相似比</button>
  <div id="cf-out" class="note" style="margin-top:10px"></div>
  <div id="slot-centrifuge"></div>
</section>
<section id="view-dem" class="view">
  <h2>离散元试验模块</h2>
  <div class="note">颗粒接触求解（dem2d.py，Cundall–Strack 线性接触 + Coulomb 摩擦），
    真·颗粒接触；<b>与颗粒流宏观速率层（L3）不是同一理论族</b>，不互相"验证"同一性。
    外部 Yade/PFC 通过独立进程协议接入，不链接、不分发。</div>
  <button type="button" onclick="runDEM()">DEM 二维颗粒流（当前参数）</button>
  <div id="dem-mirror"></div>
  <div id="slot-dem"></div>
</section>
<section id="view-flow" class="view">
  <h2>颗粒流试验模块</h2>
  <div class="note">Beverloo 出流 + μ(I) 速率过程 + 五阶段动力学时间线（l3_rate.py）。
    适用域 <b>h/D ≤ 1.4</b>；超出时标记 rate-degraded，退化为静力/极限解，不伪造饱和结论。</div>
  <div style="display:flex;gap:8px;flex-wrap:wrap">
    <button type="button" onclick="runL3()">L3 速率时间线</button>
    <button type="button" class="ghost" onclick="runCollapseAnim()">二维坍塌过程动画</button>
  </div>
  <div id="flow-mirror"></div>
  <div id="slot-flow"></div>
</section>
<section id="view-knowledge" class="view">
  <h2>基础知识</h2>
  <div class="note">本模块为静态内容卡片，离线可用、无需 API。只讲本程序用到的概念，不堆教材体。</div>
  <div class="subtabs">
    <button type="button" class="active" data-sub="k-math">数学</button>
    <button type="button" data-sub="k-phys">物理</button>
    <button type="button" data-sub="k-soil">土力学</button>
    <button type="button" data-sub="k-crit">强度准则</button>
    <button type="button" data-sub="k-sym">符号与单位</button>
  </div>
  <div id="k-math" class="subview on">
    <div class="card" style="margin-bottom:10px"><b>变分法与欧拉方程</b>
      <div class="note">统一变分理论把塌落形态 y=f(x) 视为泛函 J[y] 的驻值问题。
        一阶变分 δJ=0 导出欧拉方程与自然边界条件；路径 A 用塑性功率密度体积分，
        路径 B 用速度间断面面积分作对照。本程序 L1 闭式解是该理论在一定假设下的解析结果。</div></div>
    <div class="card" style="margin-bottom:10px"><b>最小二乘</b>
      <div class="note">参数拟合用最小二乘：最小化 Σ(观测−预测)²。直剪对数线性回归与荷载曲线反演
        都由此而来；R²、RMSE 用于报告拟合优度，但拟合值不是唯一真值。</div></div>
    <div class="card"><b>对数线性化</b>
      <div class="note">论文式 97–102 令 x=ln(σ+σ_tm)、y=lnτ，把幂型 Hoek–Brown 关系
        τ=A·σ_cm^(1−B)·(σ+σ_tm)^B 化为直线 y=a+B′x，从而可用线性回归求 A′、B′。</div></div>
  </div>
  <div id="k-phys" class="subview">
    <div class="card" style="margin-bottom:10px"><b>塑性功率与耗散</b>
      <div class="note">塑性功率密度是应力与塑性应变率的内积；速度间断面上的耗散用于极限分析上界。
        GTT 广义切线法用耗散夹逼给出上下界对照。</div></div>
    <div class="card" style="margin-bottom:10px"><b>剪胀与非关联流动</b>
      <div class="note">剪胀角 ψ 控制塑性势面斜率；非关联（ψ≠φ）时 upper bound 需 Davis 折减。
        程序里 ψ₀ 是由 Ω、A、B 按式(38)导出的量，不是自由输入。</div></div>
    <div class="card"><b>相似律</b>
      <div class="note">离心模型把加速度提高到 N 倍、几何缩至 1/N，使应力水平不变。
        长度∝1/N、时间∝1/√N、质量∝1/N³。详见「离心试验模块」，该部分为程序扩展、专著无对应公式。</div></div>
  </div>
  <div id="k-soil" class="subview">
    <div class="card" style="margin-bottom:10px"><b>压力拱与活门试验</b>
      <div class="note">活门（trapdoor）试验是压力拱效应最直接的物理模型：下移活门模拟洞口塌落，
        上抬模拟被动顶起。太沙基压力拱理论给出竖向应力折减的经典认识，是本程序理论链的起点。</div></div>
    <div class="card" style="margin-bottom:10px"><b>临界埋深 h_cr</b>
      <div class="note">当覆土 h ≤ h_cr 时滑面可贯通地表形成整体塌落；h &gt; h_cr 时不发生整体贯通塌落，
        此时只给静力/极限解。专著对局部坍塌无闭式表达，程序不虚构局部形态数据。</div></div>
    <div class="card" style="margin-bottom:10px"><b>三形态：漏斗 / 瓮形 / 井筒</b>
      <div class="note">funnel（漏斗）、urn（瓮形）、shaft（井筒）由 Ω–ψ₀ 分区判别。
        首页动画的形态切换只改变示意曲率，不是物理输入；真实形态由求解结果给出。</div></div>
    <div class="card"><b>主动塌落 / 被动顶起</b>
      <div class="note">主动支滑面内倾、活门下移，支护压力 q₁ 为输出；被动支滑面外倾、底板抬升，
        顶起荷载为输出。两者在 L1 中呈镜像对称，程序以镜像误差校核。</div></div>
  </div>
  <div id="k-crit" class="subview">
    <div class="card" style="margin-bottom:10px"><b>莫尔–库伦（MC）</b>
      <div class="note">τ = c′ + σ·tanφ′，线性包线。参数 c′、φ′ 由直剪或三轴试验确定。</div></div>
    <div class="card" style="margin-bottom:10px"><b>幂型 Hoek–Brown</b>
      <div class="note">τ = A·σ_cm^(1−B)·(σ+σ_tm)^B，专著采用的三参数幂型包线。
        B→1 精确退化为线性（MC），是准则互换的理论锚点。</div></div>
    <div class="card" style="margin-bottom:10px"><b>普通（广义）Hoek–Brown</b>
      <div class="note">σ₁ = σ₃ + σ_ci·(m_b·σ₃/σ_ci + s)^a，岩体常用形式。
        与幂型之间的互换不是论文原有换算，程序明确标为扩展/近似，并依赖拟合区间。</div></div>
    <div class="card"><b>互换边界</b>
      <div class="note">MC↔幂型（B=1）为论文精确退化；幂型→MC 一般为局部切线等效（依赖参考围压）；
        普通↔幂型全部标扩展。详见「材料参数 → 准则互换」，界面显示"精确/近似/扩展"标签。</div></div>
  </div>
  <div id="k-sym" class="subview">
    <div class="card">
      <div class="note">与《参数手册》同步。单位：应力 kPa，长度 m，重度 kN/m³，密度 kg/m³，时间 s。</div>
      <table><tr><th>符号</th><th>名称</th><th>单位</th></tr>
        <tr><td>σ_c</td><td>强度参考应力</td><td>kPa</td></tr>
        <tr><td>A, B</td><td>幂型强度系数 / 指数</td><td>—</td></tr>
        <tr><td>σ_t</td><td>抗拉强度（视拉伸截距）</td><td>kPa</td></tr>
        <tr><td>γ</td><td>土体重度</td><td>kN/m³</td></tr>
        <tr><td>q₂</td><td>地表超载</td><td>kPa</td></tr>
        <tr><td>q₁</td><td>支护 / 顶起荷载（输出）</td><td>kPa</td></tr>
        <tr><td>l / D</td><td>洞半宽 / 洞全宽 D=2l</td><td>m</td></tr>
        <tr><td>h</td><td>覆土厚度</td><td>m</td></tr>
        <tr><td>n</td><td>埋深比 n=h/(2l)=h/D</td><td>—</td></tr>
        <tr><td>Ω</td><td>脆性比 (σ_t+q₂)/σ_c</td><td>—</td></tr>
        <tr><td>ψ₀</td><td>地表剪胀角（导出量）</td><td>°</td></tr>
        <tr><td>h_cr</td><td>临界覆土厚度</td><td>m</td></tr>
        <tr><td>N</td><td>离心加速度倍数</td><td>—</td></tr>
      </table>
      <div class="note" style="margin-top:8px;color:#a00">注意：q₁a/q₁b 是输出，不是输入；ψ₀ 是导出量，不是第九自由参数。</div>
    </div>
  </div>
  <div id="slot-knowledge"></div>
</section>

<div class="wrap" id="workbench">
  <div class="card">
    <h2>工况与参数</h2>
    <label>预设土性</label>
    <select id="preset">
      <option value="">自定义 / 基准算例</option>
      <option>密实砂</option><option>松散砂</option><option>软黏土</option><option>结构性土</option>
    </select>
    <label>工况</label>
    <select id="mode"><option value="active">主动塌落 (u&gt;0)</option>
    <option value="passive">被动顶起 (u&lt;0)</option></select>
    <div class="row">
      <div><label>σ_c 强度 (kPa)</label><input id="sigma_c" type="number" step="any"></div>
      <div><label>A 系数</label><input id="A" type="number" step="any"></div>
      <div><label>B 指数</label><input id="B" type="number" step="any"></div>
      <div><label>σ_t 抗拉 (kPa)</label><input id="sigma_t" type="number" step="any"></div>
      <div><label>γ 重度 (kN/m³)</label><input id="gamma" type="number" step="any"></div>
      <div><label>q₂ 超载 (kPa)</label><input id="q2" type="number" step="any"></div>
      <div><label>l 洞半宽 (m)</label><input id="l" type="number" step="any"></div>
      <div><label>h 覆土 (m)</label><input id="h" type="number" step="any"></div>
    </div>
    <div id="err"></div>
    <button onclick="run()">开始计算</button>
    <button class="ghost" onclick="reset()">恢复基准算例</button>
    <button class="ghost" onclick="exportReport()">导出计算报告 (HTML)</button>
    <details><summary>试验对照（论文 Table 3 / 4）</summary><div id="tables" class="note"></div></details>
    <hr style="border:0;border-top:1px solid var(--line);margin:14px 0">
    <h2>L2 打靶—积分 / L3 速率链</h2>
    <button class="ghost" onclick="runL2()">L2 打靶求滑动面</button>
    <button class="ghost" onclick="runL3()">L3 速率时间线</button>
    <button class="ghost" onclick="runCollapseAnim()">二维坍塌过程动画</button>
    <button class="ghost" onclick="runFEM()">FEM 二维力学场（应力/塑性区）</button>
    <button class="ghost" onclick="runFEMAnim()">FEM 应力场动态云图</button>
    <button class="ghost" onclick="runFELA()">FELA 极限分析上下界夹逼</button>
    <button class="ghost" onclick="runDEM()">DEM 二维颗粒流（真接触求解）</button>
    <button class="ghost" onclick="runCone()">三维锥形极限平衡（三形态）</button>
    <button class="ghost" onclick="runCases()">工程案例模板（专著第19章五案例）</button>
    <div style="margin:6px 0 2px"><label>ψ 剪胀角 (°，仅 Davis 折减，≤φ₀；留空=不折减)</label>
      <input id="fela_psi" type="number" step="any" value="10" style="width:90px"></div>
    <button class="ghost" onclick="toggleRate()">显示/隐藏 L3 参数</button>
    <div id="rateparams" style="display:block;margin-top:8px">
      <label>B_c 烟囱宽度 (m)</label><input id="rate_Bc" type="number" step="any" value="1.0">
      <label>d 粒径 (m)</label><input id="rate_d" type="number" step="any" value="0.01">
      <label>ρ_b 堆密度 (kg/m³)</label><input id="rate_rho" type="number" step="any" value="1600">
      <label>C_b 出流系数</label><input id="rate_Cb" type="number" step="any" value="0.6">
      <label>φ_r 休止角 (°)</label><input id="rate_phir" type="number" step="any" value="35">
    </div>
    <hr style="border:0;border-top:1px solid var(--line);margin:14px 0">
    <h2>GTT 广义切线法</h2>
    <label>切点 σ₀ (kPa，留空则自动取滑面均值)</label><input id="gtt_sigma0" type="number" step="any" placeholder="自动">
    <button class="ghost" onclick="runGTT()">GTT 切点 / 表13.2 / 定理13.2</button>
    <button class="ghost" onclick="runSat()">文献锚点 h_sat / h_cr</button>
    <button class="ghost" onclick="runBench2()">二期文献基准集 (1g/离心机)</button>
    <button class="ghost" onclick="runMirror()">主动/被动镜像对照</button>
    <hr style="border:0;border-top:1px solid var(--line);margin:14px 0">
    <h2>参数扫描动态图件</h2>
    <label>扫描参数</label>
    <select id="scan_param">
      <option value="h">覆土 h (m)</option><option value="A">系数 A</option>
      <option value="B">指数 B</option><option value="sigma_t">抗拉 σ_t (kPa)</option>
    </select>
    <div class="row">
      <div><label>起点</label><input id="scan_min" type="number" step="any" value="1"></div>
      <div><label>终点</label><input id="scan_max" type="number" step="any" value="8"></div>
    </div>
    <label>帧数</label><input id="scan_steps" type="number" value="16" min="2" max="60">
    <button class="ghost" onclick="toggleScan()">播放 / 停止扫描</button>
    <div id="scaninfo" class="note" style="margin-top:6px"></div>
  </div>

  <div class="card">
    <h2>计算结果</h2>
    <div id="banner"></div>
    <div class="kv" id="kv"></div>
    <div class="grid" id="figs"></div>
    <div id="extra" class="note" style="margin-top:14px"></div>
    <div id="player" style="display:none;margin-top:12px;border:1px solid var(--line);border-radius:6px;padding:10px">
      <b>L3 时间线播放</b>
      <div style="display:grid;grid-template-columns:230px 1fr;gap:12px;align-items:center">
        <svg id="l3svg" viewBox="0 0 220 260" width="220" height="260"></svg>
        <div>
          <input id="l3slider" type="range" min="0" max="1000" value="0" oninput="drawL3Frame()" style="padding:0">
          <button class="ghost" onclick="togglePlay()">播放 / 暂停</button>
          <div id="l3frameinfo" class="note" style="margin-top:8px"></div>
        </div>
      </div>
    </div>
    <div id="animpane" style="display:none;margin-top:14px;border:1px solid var(--line);border-radius:6px;padding:12px">
      <b>二维坍塌过程动画（运动学演示）</b>
      <div class="note" style="margin:6px 0">土粒沿 L1/L2 滑面下落，前锋按 L3 速率推进，活门下移、地表漏斗成形。</div>
      <div style="display:grid;grid-template-columns:minmax(0,1fr) 220px;gap:12px;align-items:start">
        <svg id="animsVG" viewBox="0 0 620 430" width="100%" style="background:#fbfcfe;border:1px solid var(--line);border-radius:4px"></svg>
        <div>
          <input id="animSlider" type="range" min="0" max="1000" value="0" oninput="drawAnimFrame()" style="padding:0;width:100%">
          <button class="ghost" onclick="toggleAnim()">播放 / 暂停</button>
          <div id="animFrameInfo" class="note" style="margin-top:8px;line-height:1.7"></div>
          <div class="note" style="margin-top:8px;color:#a00">
            <b>边界：</b>这是运动学演示——粒子位移是满足滑面约束与体积守恒的构造模板，
            不是 DEM 颗粒接触求解，也不是有限元应力云图；不输出应力/塑性区数值。
          </div>
        </div>
      </div>
    </div>
    <div id="fempane" style="display:none;margin-top:14px;border:1px solid var(--line);border-radius:6px;padding:12px">
      <b>二维弹塑性 FEM 力学场（应力云图 + 塑性区 + 荷载—位移曲线）</b>
      <div class="note" style="margin:6px 0">平面应变 Q4 单元 + Drucker–Prager 径向返回 + 位移控制活门。数值解，非运动学演示。</div>
      <div id="feminfo" class="note" style="margin:6px 0"></div>
      <div id="femfig" style="margin-top:8px"></div>
      <div class="note" style="margin-top:8px;color:#a00">
        <b>边界：</b>有限元强度折减应力/塑性场，不是严格 FELA 上下界；DP 圆化准则与专著幂型 Hoek–Brown 不同族，
        小变形理想弹塑性、网格较粗，属定性—半定量扩展。L1/L2/L3 仍为专著理论主结果。
      </div>
    </div>
    <div id="femanimpane" style="display:none;margin-top:14px;border:1px solid var(--line);border-radius:6px;padding:12px">
      <b>FEM 应力场动态云图（逐位移步，方案 M5）</b>
      <div class="note" style="margin:6px 0">全场统一色标，可直接比较各步；左为偏应力 q<sub>dev</sub>，右为塑性区扩展。</div>
      <div id="femGif" style="margin:8px 0"></div>
      <input id="femAnimSlider" type="range" min="0" max="1000" value="0" oninput="drawFEMFrame()" style="padding:0;width:100%">
      <div id="femFrameImg" style="margin-top:8px"></div>
      <div id="femFrameInfo" class="note" style="margin-top:6px;line-height:1.7"></div>
      <div class="note" style="margin-top:8px;color:#a00">
        <b>边界：</b>这是 FEM 数值场（非运动学演示），但仍是定性—半定量扩展：DP 圆化 ≠ 幂型 Hoek–Brown，
        小变形理想弹塑性，非严格 FELA 上下界。GIF 为同一组帧的自动播放版本（方案 M6 演示视频最小实现）。
      </div>
    </div>
    <div id="felapane" style="display:none;margin-top:14px;border:1px solid var(--line);border-radius:6px;padding:12px">
      <b>FELA 极限分析上下界夹逼（方案 M7）</b>
      <div class="note" style="margin:6px 0">把上下限定理写成一对对偶线性规划：内接屈服多面体给静力下限抗力、外接给运动上限抗力；主动支护压力夹逼方向反转。</div>
      <div id="felainfo" class="note" style="margin:6px 0;line-height:1.7"></div>
      <div id="felafig" style="margin-top:8px"></div>
      <div class="note" style="margin-top:8px;color:#a00">
        <b>边界：</b>线性化屈服面的多面体极限分析，<b>不是 SOCP 圆锥规划</b>、不是幂型精确解；
        下限与 ψ 无关（专著 §7.7.1），上限 Davis 折减单独报告（§7.3）。
        N_sat=18.2212 仅为文献锚点，本模块不推导。深埋（h/D&gt;1.4）因幂型包线无临界状态封顶，
        显式标记非物理、不给夹逼结论。
      </div>
    </div>
    <div id="dempane" style="display:none;margin-top:14px;border:1px solid var(--line);border-radius:6px;padding:12px">
      <b>DEM 二维颗粒流（方案 M8）</b>
      <div class="note" style="margin:6px 0">Cundall–Strack 线性接触 + Coulomb 摩擦，逐颗粒积分牛顿方程：真·颗粒接触求解，非运动学模板。</div>
      <div class="row" style="margin:6px 0">
        <div><label>颗粒数</label><input id="dem_n" type="number" value="360" step="50"></div>
        <div><label>沉积步</label><input id="dem_settle" type="number" value="150" step="10"></div>
        <div><label>流动步</label><input id="dem_steps" type="number" value="500" step="50"></div>
        <div><label>摩擦 μ</label><input id="dem_mu" type="number" value="0.5" step="0.1"></div>
      </div>
      <div id="deminfo" class="note" style="margin:6px 0;line-height:1.7"></div>
      <div id="demfig" style="margin-top:8px"></div>
      <div class="note" style="margin-top:8px;color:#a00">
        <b>边界：</b>二维圆盘简化 DEM，无转动自由度；刚度/摩擦为数值参数，非由 μ(I) 反算；
        横向引用成熟离散元方法，非专著理论，结果定性—半定量。外部 Yade/PFC 通过独立进程协议接入，
        不链接、不分发（许可证隔离）。
      </div>
    </div>
    <div id="conepane" style="display:none;margin-top:14px;border:1px solid var(--line);border-radius:6px;padding:12px">
      <b>三维锥形极限平衡（方案 M8 配套）</b>
      <div class="note" style="margin:6px 0">轴对称滑体：漏斗 / 瓮形 / 井筒三形态，自重与侧摩阻积分求支护压力；与 L1 二维解只作量级对照。</div>
      <div class="row" style="margin:6px 0">
        <div><label>φ 内摩擦角 (°)</label><input id="cone_phi" type="number" value="25" step="1"></div>
        <div><label>c 黏聚力 (kPa)</label><input id="cone_c" type="number" value="10" step="1"></div>
        <div><label>漏斗角 θ (°)</label><input id="cone_theta" type="number" value="20" step="1"></div>
        <div><label>K 侧压系数</label><input id="cone_K" type="number" value="0.6" step="0.1"></div>
      </div>
      <div id="coneinfo" class="note" style="margin:6px 0;line-height:1.7"></div>
      <div id="conefig" style="margin-top:8px"></div>
      <div class="note" style="margin-top:8px;color:#a00">
        <b>边界：</b>简化三维轴对称刚体滑体极限平衡，非三维 FEM/FELA/SOCP；
        三形态命名对齐专著，但轴对称推广为本程序扩展、非专著原有公式；
        c/φ/K 与 L1 幂型参数不同族，不做同一性对照。
      </div>
    </div>
    <div id="casespane" style="display:none;margin-top:14px;border:1px solid var(--line);border-radius:6px;padding:12px">
      <b>工程案例模板（方案 M9，专著第19章五案例）</b>
      <div class="note" style="margin:6px 0">选择案例一键载入参数并复算 L_c / x₂ / h_cr（或顶起 q₁），与专著原书数值逐项核对。</div>
      <label>选择案例</label>
      <select id="caseSelect" onchange="showCaseInfo()" style="max-width:100%"><option value="">加载中…</option></select>
      <div id="caseInfo" class="note" style="margin:8px 0;line-height:1.7"></div>
      <button class="ghost" onclick="loadCaseParams()">载入该案例参数到上方输入框</button>
      <button class="ghost" onclick="recalcCase()">复算并对照原书</button>
      <div id="caseFig" style="margin-top:8px"></div>
      <div class="note" style="margin-top:8px;color:#a00">
        <b>边界：</b>五案例参数与数值来自专著第19章，均为<b>典型取值示例、非场地实测</b>；
        以实测 ψ 反定 S_ψ 的解为工程近似、非严格界值；实际工程须按场地试验测定后代入。
      </div>
    </div>
    <div class="note" style="margin-top:14px">
      注：埋深比 n = h/(2l) = h/D（洞全宽 D=2l）；q1a/q1b 为程序输出，非输入。
      B=1 自动切换线性极限分支（h_cr = l/A），不与闭式解比较。
      被动工况按专著不设 h_cr 门控。
      L2 为专著算法 17.1 的 RK4 + 二分实现；L3 为式(18.1)–(18.7) 闭式链，
      h/D&gt;1.4 自动标记为超界演示并提示退化到静力解。
      GTT 只给出切线参数、耗散积分夹逼与切点判定；专著未给出机构荷载 Q<sup>UB</sup>(σ₀)
      的表达式，本程序不虚构严格荷载上界，也不把夹逼冒充 FELA 上下界。
    </div>
  </div>
</div>
<script>
// ===== 全局状态与多视图导航（P1）=====
const STATE = {
  params: {}, psi0_display: null,
  mode: "active", morph: "urn", source: "示例", fitted: null
};
const VIEWS = ["home","params","active","passive","numeric","axisym","one_g",
               "centrifuge","dem","flow","knowledge"];
const WB_SLOTS = {params:"slot-params", active:"slot-active", passive:"slot-passive",
                  numeric:"slot-numeric", one_g:"slot-one_g",
                  centrifuge:"slot-centrifuge", dem:"slot-dem", flow:"slot-flow",
                  knowledge:"slot-knowledge"};
let HERO = {morph:"urn", playing:true, t:0, last:0, frame:0};

function showView(name){
  if(VIEWS.indexOf(name)<0) name="home";
  VIEWS.forEach(v=>{
    const el=document.getElementById("view-"+v);
    if(el) el.classList.toggle("on", v===name);
  });
  document.querySelectorAll("#topnav button").forEach(b=>
    b.classList.toggle("active", b.getAttribute("data-view")===name));
  if(name==="home") return;
  const slotId=WB_SLOTS[name], slot=slotId?document.getElementById(slotId):null;
  const wb=document.getElementById("workbench");
  if(slot && wb && wb.parentNode!==slot) slot.appendChild(wb);
  if(name==="active" || name==="passive"){
    STATE.mode=name==="active"?"active":"passive";
    const md=document.getElementById("mode"); if(md) md.value=STATE.mode;
    if(LAST) run();
  }
  window.scrollTo(0,0);
}

function setupViews(){
  document.querySelectorAll("#topnav button").forEach(b=>
    b.onclick=()=>showView(b.getAttribute("data-view")));
  document.querySelectorAll(".view .subtabs").forEach(tabs=>{
    tabs.querySelectorAll("button").forEach(b=>b.onclick=()=>{
      const sec=b.closest(".view");
      sec.querySelectorAll(".subtabs button").forEach(x=>x.classList.remove("active"));
      sec.querySelectorAll(".subview").forEach(x=>x.classList.remove("on"));
      b.classList.add("active");
      const sub=document.getElementById(b.getAttribute("data-sub"));
      if(sub) sub.classList.add("on");
    });
  });
  const wb=document.getElementById("workbench");
  const init=document.getElementById("slot-active");
  if(wb&&init) init.appendChild(wb);
  renderConvForm();
  startHero();
}

// ===== 主界面 SVG 往复示意动画（运动学演示，非求解）=====
function heroMorphPoints(morph, active){
  if(morph==="shaft") return [0.06,0.02,0.94,0.98];
  if(morph==="funnel") return active?[0.30,0.02,0.62,0.38]:[0.06,0.30,0.98,0.62];
  return active?[0.42,0.04,0.30,0.10]:[0.08,0.30,0.16,0.42];
}
function heroPhase(t){
  const T=(t%8000)/8000;
  if(T<0.375) return {act:1,pa:T/0.375};
  if(T<0.500) return {act:1,pa:1-(T-0.375)/0.125};
  if(T<0.875) return {act:0,pa:(T-0.500)/0.375};
  return {act:0,pa:1-(T-0.875)/0.125};
}
function heroSide(cx, dw, topY, botY, morph, active, p){
  const spread=(active?0.36:0.58)*dw + (morph==="shaft"?0.02*dw:0);
  const half=dw+spread;
  const sxL=cx-half, sxR=cx+half;
  const dxL=cx-dw, dxR=cx+dw;
  const dip=active?p*26:0, lift=active?0:p*22;
  const surfY=topY+(active?-dip:-lift);
  const ctx=heroMorphPoints(morph,active);
  const bend=(morph==="urn"?1:0);
  const c1L=cx-dw-(sxL-dxL)*ctx[0]-bend*dw*0.25*ctx[1];
  const c2L=dxL-(sxL-dxL)*ctx[1];
  const c1R=cx+dw+(sxR-dxR)*ctx[2]+bend*dw*0.25*ctx[3];
  const c2R=dxR+(sxR-dxR)*ctx[3];
  const col=active?"#185FA5":"#993C1D";
  let s='';
  s+='<path d="M20 '+topY+' H'+(cx-half-12)+' M'+(cx+half+12)+' '+topY+' H880" stroke="#5F5E5A" stroke-width="1" fill="none"/>';
  s+='<path d="M'+sxL+' '+surfY+' Q'+c1L+' '+((surfY+botY)/2)+' '+dxL+' '+botY+
     ' L'+dxR+' '+botY+' Q'+c1R+' '+((surfY+botY)/2)+' '+sxR+' '+surfY+' Z"'+
     ' fill="'+col+'" fill-opacity="0.08" stroke="'+col+'" stroke-width="1.4" fill-rule="evenodd"/>';
  s+='<path d="M'+sxL+' '+surfY+' Q'+c1L+' '+((surfY+botY)/2)+' '+dxL+' '+botY+'" fill="none" stroke="'+col+'" stroke-width="1.6"/>';
  s+='<path d="M'+sxR+' '+surfY+' Q'+c1R+' '+((surfY+botY)/2)+' '+dxR+' '+botY+'" fill="none" stroke="'+col+'" stroke-width="1.6"/>';
  s+='<rect x="'+dxL+'" y="'+botY+'" width="'+(2*dw)+'" height="34" fill="#fff" stroke="#5F5E5A" stroke-width="1"/>';
  const doorY=botY+(active?p*18:-p*16);
  s+='<rect x="'+(dxL+3)+'" y="'+doorY+'" width="'+(2*dw-6)+'" height="7" fill="'+col+'" fill-opacity="0.55"/>';
  for(let i=-2;i<=2;i++){
    const qx=cx+i*dw*0.34;
    s+='<path d="M'+qx+' '+(topY-26)+' v18" stroke="#5F5E5A" stroke-width="1" fill="none" marker-end="url(#heroArrow)"/>';
  }
  s+='<path d="M'+cx+' '+(botY+54)+' v-20" stroke="'+col+'" stroke-width="1.4" fill="none" marker-end="url(#heroArrow)"/>';
  s+='<text x="'+cx+'" y="'+(topY-32)+'" text-anchor="middle" font-size="11" fill="#2C2C2A">q2</text>';
  s+='<text x="'+cx+'" y="'+(botY+66)+'" text-anchor="middle" font-size="11" fill="'+col+'">q1</text>';
  s+='<text x="'+(cx-half-4)+'" y="'+(surfY-8)+'" text-anchor="middle" font-size="11" fill="#2C2C2A">x2</text>';
  s+='<text x="'+(dxR+6)+'" y="'+(botY+28)+'" font-size="11" fill="#2C2C2A">l</text>';
  s+='<text x="'+(cx+half+16)+'" y="'+((topY+botY)/2)+'" font-size="11" fill="#2C2C2A">h</text>';
  return s;
}
function drawHero(){
  const svg=document.getElementById("heroSvg"); if(!svg) return;
  const ph=heroPhase(HERO.t);
  const label=ph.act?"主动坍塌":"被动顶起";
  const prog=Math.round(ph.pa*100);
  let s='<defs><marker id="heroArrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">'+
        '<path d="M2 1L8 5L2 9" fill="none" stroke="context-stroke" stroke-width="1.5"/></marker></defs>';
  s+=heroSide(210,46,96,272,HERO.morph,true,ph.act?ph.pa:0);
  s+=heroSide(690,46,96,272,HERO.morph,false,ph.act?0:ph.pa);
  s+='<text x="210" y="404" text-anchor="middle" font-size="12" font-weight="500" fill="#0C447C">(a) 主动塌落 · 内倾 · 进度 '+prog+'%</text>';
  s+='<text x="690" y="404" text-anchor="middle" font-size="12" font-weight="500" fill="#712B13">(b) 被动顶起 · 外倾 · 进度 '+prog+'%</text>';
  svg.innerHTML=s;
  const st=document.getElementById("heroState");
  if(st) st.textContent="形态："+({funnel:"漏斗",urn:"瓮形",shaft:"井筒"}[HERO.morph])+
    " · "+(HERO.playing?"播放中":"暂停")+" · 当前："+label;
}
function startHero(){
  const step=ts=>{
    if(!HERO.last) HERO.last=ts;
    const dt=ts-HERO.last; HERO.last=ts;
    if(HERO.playing) HERO.t+=dt;
    drawHero();
    requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
function setHeroMorph(m){ HERO.morph=m; STATE.morph=m; drawHero(); }
function toggleHero(){ HERO.playing=!HERO.playing; drawHero(); }
function stepHero(){ HERO.t+=500; drawHero(); }

const KEYS = ["sigma_c","A","B","sigma_t","gamma","q2","l","h"];
const PRESETS = __PRESETS__;
const DEFAULT = __DEFAULT__;
let LAST = null, LAST_L3 = null, PLAY_TIMER = null;
let LAST_ANIM = null, ANIM_TIMER = null;
let LAST_FEM_ANIM = null;
let SKETCH = {active:null, passive:null, timer:null, mode:null};
let SCAN = {timer:null, i:0, busy:false};

function fill(p){ KEYS.forEach(k=>document.getElementById(k).value = p[k]); }
function read(){
  const p={}; for(const k of KEYS){ const v=parseFloat(document.getElementById(k).value);
    if(!isFinite(v)) throw new Error("参数 "+k+" 不是有效数字"); p[k]=v; }
  return p;
}
function reset(){ document.getElementById("preset").value=""; fill(DEFAULT);
  document.getElementById("err").textContent=""; }
window.onload=()=>{ fill(DEFAULT); setupViews(); run(); };

document.getElementById("preset").onchange=e=>{
  const v=e.target.value; if(v && PRESETS[v]) fill(PRESETS[v]); };

async function run(){
  document.getElementById("err").textContent=""; hidePlayer();
  let payload;
  try{ payload={params:read(), mode:document.getElementById("mode").value}; }
  catch(e){ document.getElementById("err").textContent=e.message; return; }
  const r = await fetch("/api/solve",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify(payload)});
  const data = await r.json();
  if(data.error){ document.getElementById("err").textContent=data.error; return; }
  LAST = data;
  const res = data.result;
  const warn = res.warnings.length>0;
  document.getElementById("banner").innerHTML =
    `<div class="banner ${res.is_global_collapse?'ok':'warn'}"><b>判定：</b>${res.judgement_text}</div>` +
    (warn?`<div class="banner warn"><b>提示：</b>${res.warnings.join(" ")}</div>`:"");
  const rows = [
    ["求解器类型", res.solution_type==="linear-limit"?"线性极限 (B=1)":"幂型闭式解"],
    ["组合强度 S", fmt(res.S)], ["出露参数 t", fmt(res.t)],
    ["脆性比 Ω", fmt(res.Omega)], ["覆强比 Λ", fmt(res.Lambda)],
    ["埋深比 n = h/(2l)", fmt(res.n)],
    ["地表剪胀角 ψ₀", fmt(res.psi0_deg,2)+"°"], ["底部剪胀角 ψ(h)", fmt(res.psi_h_deg,2)+"°"],
    ["临界覆土 h_cr", fmt(res.h_cr,3)+" m"],
    ["主动支护 q1a", fmt(res.q1a,3)+" kPa"], ["被动顶起 q1b", fmt(res.q1b,3)+" kPa"],
    ["上覆压力 q₂+γh", fmt(res.over,3)+" kPa"],
    ["镜面对称误差", res.mirror_error.toExponential(2)]
  ];
  document.getElementById("kv").innerHTML = rows.map(x=>`<span>${x[0]}</span><span>${x[1]}</span>`).join("");
  const names={fig1:"Fig.1 滑动面形态",fig2:"Fig.2 滑动面应力场",fig3:"Fig.3 剪胀角演化",
    fig4:"Fig.4 形态分区与工况落位",fig5:"Fig.5 侧压力系数 Ka(z)",fig6:"Fig.6 非关联修正"};
  const figsHtml = Object.keys(names).map(k=>
    `<figure><img src="data:image/png;base64,${data.figures[k]}" alt="${names[k]}">
     <figcaption>${names[k]}</figcaption></figure>`).join("");
  document.getElementById("figs").innerHTML = figsHtml;
  // P3：结果展示子标签镜像（与主计算台同源，避免重复计算）
  const cur = document.getElementById("mode").value;
  const tag = cur==="active" ? "a" : "v";
  const tgt=document.getElementById(tag+"-result-banner");
  if(tgt){ tgt.innerHTML=document.getElementById("banner").innerHTML; }
  const tk=document.getElementById(tag+"-result-kv");
  if(tk){ tk.innerHTML=document.getElementById("kv").innerHTML; }
  const tf=document.getElementById(tag+"-result-figs");
  if(tf){ tf.innerHTML=figsHtml; }
}
function fmt(v,d=4){ return v===null||v===undefined?"—":Number(v).toFixed(d); }

// ===== 材料参数：试验数据拟合与准则互换（P2）=====
let FIT_RESULT = null, FIT_KIND = null;
const PAPER_SHEAR = [[50,100.5],[100,138.1],[150,152.4],[200,153.6],
                     [250,203.8],[300,239.1],[350,250.4],[400,281.6]];
function loadPaperShear(){
  document.getElementById("fitShearText").value =
    PAPER_SHEAR.map(r=>r[0]+" "+r[1]).join("\n");
}
function parseNumberRows(text){
  const out=[];
  text.split(/\r?\n/).forEach((line,i)=>{
    const s=line.trim(); if(!s || s.startsWith("#")) return;
    const parts=s.split(/[\s,，;；]+/).filter(Boolean);
    if(parts.length<2){ return; }
    const a=parseFloat(parts[0]), b=parseFloat(parts[1]);
    if(isFinite(a)&&isFinite(b)) out.push([a,b]);
  });
  return out;
}
async function runFit(kind){
  const out=document.getElementById(kind==="direct_shear"?"fitShearOut":"fitCurveOut");
  out.innerHTML="拟合中…";
  const rows=parseNumberRows(document.getElementById(
    kind==="direct_shear"?"fitShearText":"fitCurveText").value);
  if(rows.length<3){ out.innerHTML="<b style='color:#b00020'>至少需 3 行有效数据（每行两列数字）。</b>"; return; }
  const payload = kind==="direct_shear"
    ? {kind:kind, pairs:rows.map(r=>({sigma:r[0],tau:r[1]}))}
    : {kind:kind, points:rows.map(r=>({h:r[0],q1:r[1]})),
       mode:document.getElementById("fitCurveMode").value};
  try{
    const r=await fetch("/api/fit",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify(payload)});
    const d=await r.json(); const z=d.result;
    if(!z.ok){ out.innerHTML="<b style='color:#b00020'>"+(z.error||"拟合失败")+"</b>"+
      (z.notes&&z.notes.length?"<br>"+z.notes.join("<br>"):""); return; }
    FIT_RESULT=z; FIT_KIND=kind;
    STATE.fitted=z;
    const kv = kind==="direct_shear"
      ? [["c′",fmt(z.c_kPa,2)+" kPa"],["φ′",fmt(z.phi_deg,2)+"°"],
         ["σ_cm",fmt(z.sigma_cm_kPa,2)+" kPa"],["σ_tm",fmt(z.sigma_tm_kPa,2)+" kPa"],
         ["A′",fmt(z.A,4)],["B′",fmt(z.B,4)],
         ["R²",fmt(z.r2,4)],["RMSE",fmt(z.rmse_kPa,2)+" kPa"]]
      : [["σ_c",fmt(z.params.sigma_c,2)+" kPa"],["A",fmt(z.params.A,4)],
         ["B",fmt(z.params.B,4)],["σ_t",fmt(z.params.sigma_t,2)+" kPa"],
         ["R²",fmt(z.r2,4)],["RMSE",fmt(z.rmse_kPa,2)+" kPa"]];
    let html="<div class='kv'>"+kv.map(x=>`<span>${x[0]}</span><span>${x[1]}</span>`).join("")+"</div>";
    html+="<div class='note'>有效 "+(z.n_valid||z.data.length)+" 点；"+z.method+"</div>";
    if(d.fig) html+="<figure><img src='data:image/png;base64,"+d.fig+
      "' alt='拟合曲线'><figcaption>拟合曲线：实测散点 vs 拟合包线</figcaption></figure>";
    html+="<div class='note' style='color:#b36b00'>"+z.boundary+"</div>";
    if(z.identifiability) html+="<div class='note'>"+z.identifiability+"</div>";
    if(kind==="direct_shear" && z.data && z.data.length){
      html+="<table><tr><th>σ</th><th>τ 实测</th><th>τ 拟合</th></tr>"+
        z.data.map(p=>`<tr><td>${fmt(p.sigma,2)}</td><td>${fmt(p.tau,2)}</td>`+
        `<td>${fmt(p.fitted,2)}</td></tr>`).join("")+"</table>";
    }
    out.innerHTML=html;
  }catch(e){ out.innerHTML="<b style='color:#b00020'>拟合请求失败："+e.message+"</b>"; }
}
function applyFitParams(){
  if(!FIT_RESULT || !FIT_RESULT.ok){ document.getElementById("err").textContent="请先完成一次拟合"; return; }
  let p;
  if(FIT_KIND==="direct_shear") p={sigma_c:FIT_RESULT.sigma_cm_kPa, sigma_t:FIT_RESULT.sigma_tm_kPa,
                                   A:FIT_RESULT.A, B:FIT_RESULT.B};
  else p=FIT_RESULT.params;
  KEYS.forEach(k=>{ if(p[k]!==undefined && p[k]!==null) document.getElementById(k).value=p[k]; });
  STATE.source = FIT_KIND==="direct_shear" ? "直剪拟合" : "荷载曲线反演";
  document.getElementById("err").textContent="";
  refreshPsi0();
}
const CONV_FIELDS={
  mc_to_power:[["c","黏聚力 c′ (kPa)",75.33],["phi_deg","内摩擦角 φ′ (°)","27"]],
  power_to_mc:[["A","系数 A","0.6338"],["B","指数 B","0.8066"],
               ["sigma_c","σ_c (kPa)","245.8"],["sigma_t","σ_t (kPa)","92.32"],
               ["sigma_ref","参考围压 σ_ref (kPa)","100"]],
  standard_to_power:[["sigma_ci","σ_ci (kPa)","500"],["mb","m_b","1"],
               ["s","s","0.1"],["a","a（指数）","0.5"],
               ["lo","σ 区间下限","10"],["hi","σ 区间上限","500"]],
  power_to_standard:[["A","系数 A","0.6"],["B","指数 B","0.5"],
               ["sigma_c","σ_c (kPa)","500"],["sigma_t","σ_t (kPa)","50"],
               ["lo","σ 区间下限","10"],["hi","σ 区间上限","500"]]
};
function renderConvForm(){
  const dir=document.getElementById("convDir").value;
  const fields=CONV_FIELDS[dir]||[];
  document.getElementById("convForm").innerHTML =
    "<div class='row'>"+fields.map(f=>
      `<div><label>${f[1]}</label><input id="cv_${f[0]}" type="number" step="any" value="${f[2]}"></div>`
    ).join("")+"</div>";
  document.getElementById("convOut").innerHTML="";
}
async function runConvert(){
  const dir=document.getElementById("convDir").value;
  const out=document.getElementById("convOut"); out.innerHTML="转换中…";
  const params={}; let sigma_ref=100, sigma_range=[10,500];
  (CONV_FIELDS[dir]||[]).forEach(f=>{
    const v=parseFloat(document.getElementById("cv_"+f[0]).value);
    if(f[0]==="sigma_ref") sigma_ref=v;
    else if(f[0]==="lo") sigma_range[0]=v;
    else if(f[0]==="hi") sigma_range[1]=v;
    else params[f[0]]=v;
  });
  try{
    const r=await fetch("/api/fit",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({kind:"convert",direction:dir,params:params,
        sigma_ref:sigma_ref,sigma_range:sigma_range})});
    const d=await r.json(); const z=d.result;
    if(!z.ok){ out.innerHTML="<b style='color:#b00020'>"+(z.error||"转换失败")+"</b>"; return; }
    let html="<div class='banner ok'><b>身份：</b>"+z.identity+"</div>";
    html+="<div class='kv'>"+Object.keys(z.result).map(k=>
      `<span>${k}</span><span>${fmt(z.result[k],5)}</span>`).join("")+"</div>";
    html+="<div class='note'>"+z.note+"</div>";
    html+="<div class='note' style='color:#b36b00'>"+z.boundary+"</div>";
    out.innerHTML=html;
  }catch(e){ out.innerHTML="<b style='color:#b00020'>转换请求失败："+e.message+"</b>"; }
}
async function refreshPsi0(){
  try{ read(); }catch(e){ return; }
  const el=document.getElementById("err");
  // ψ₀ 由当前参数经 L1 反算：复用一次 /api/solve，但不刷新整页图件
  const r=await fetch("/api/solve",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({params:read(),mode:document.getElementById("mode").value})});
  const d=await r.json();
  if(d.result){ STATE.psi0_display=d.result.psi0_deg; }
}

// 参数扫描动态图件：复用 /api/solve 与 run() 的渲染，逐帧改一个输入参数。
// 注意 L1 闭式解只有沿滑面的一维场，因此这里是"动态图件"而非二维应力云图；
// 二维云图需要 FELA 层，程序不虚构。
async function scanStep(){
  if(SCAN.busy) return;
  SCAN.busy=true;
  const key=document.getElementById("scan_param").value;
  const lo=parseFloat(document.getElementById("scan_min").value);
  const hi=parseFloat(document.getElementById("scan_max").value);
  const steps=Math.max(2,Math.min(60,parseInt(document.getElementById("scan_steps").value)||16));
  if(!isFinite(lo)||!isFinite(hi)||hi<=lo){
    document.getElementById("err").textContent="扫描起终点无效"; SCAN.busy=false; return; }
  if(key==="B" && hi>1){
    document.getElementById("err").textContent="B 只能在 (0,1] 内扫描，超过 1 无定义"; SCAN.busy=false; return; }
  const frac=SCAN.i/(steps-1);
  const val=lo+(hi-lo)*frac;
  document.getElementById(key).value=val.toFixed(6);
  try{
    await run();
    const res=LAST&&LAST.result;
    const judge=res?(res.is_global_collapse?"整体贯通塌落":"不整体贯通"):"—";
    document.getElementById("scaninfo").innerHTML=
      "第 "+(SCAN.i+1)+"/"+steps+" 帧　"+key+"="+fmt(val,4)+
      "<br>判定："+judge+"　h_cr="+fmt(res?res.h_cr:null,3)+" m";
  }catch(e){
    document.getElementById("err").textContent="扫描出错: "+e.message;
  }finally{
    SCAN.busy=false;
  }
  SCAN.i++;
  if(SCAN.i>=steps) SCAN.i=0;
}

function toggleScan(){
  if(SCAN.timer){
    clearInterval(SCAN.timer); SCAN.timer=null;
    document.getElementById("scaninfo").innerHTML+="<br>（已停止）";
    return;
  }
  SCAN.i=0;
  scanStep();
  SCAN.timer=setInterval(scanStep, 750);
}

async function loadTables(){ const r=await fetch("/api/tables"); const d=await r.json();
  const t3=d.table3, t4=d.table4;
  let s=`<b>Table 3 主动试验 (Chen 2019)</b><br>实测 ρa=${t3.meas_Ga}：关联 ${fmt(t3.assoc_Ga,3)} (${fmt(t3.assoc_dev_pct,1)}%)，非关联 ${fmt(t3.non_Ga,2)} (${fmt(t3.non_dev_pct,1)}%)。<br><br>`;
  s+=`<b>Table 4 被动试验 (Rui 2025b)</b><table><tr><th>n</th><th>φp</th><th>θ</th><th>实测</th><th>关联</th><th>非关联</th></tr>`;
  t4.rows.forEach(x=>{ s+=`<tr><td>${x.n}</td><td>${x.phi_peak_deg}</td><td>${x.theta_deg}</td><td>${x.meas}</td><td>${fmt(x.assoc,2)}</td><td>${fmt(x.non,2)}</td></tr>`; });
  s+=`</table><br>平均偏差：关联 ${fmt(t4.assoc_mean_dev_pct,1)}%，非关联 ${fmt(t4.non_mean_dev_pct,1)}%。`;
  document.getElementById("tables").innerHTML=s;
}
loadTables();
function toggleRate(){ const e=document.getElementById("rateparams");
  e.style.display=e.style.display==="none"?"block":"none"; }

async function runL2(){
  document.getElementById("err").textContent="";
  let payload; try{ payload={params:read(), mode:document.getElementById("mode").value}; }
  catch(e){ document.getElementById("err").textContent=e.message; return; }
  const r=await fetch("/api/l2",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
  const d=await r.json();
  if(d.error){ document.getElementById("err").textContent=d.error; return; }
  const s=d.result;
  document.getElementById("banner").innerHTML=`<div class="banner ${s.admissible?'ok':'warn'}"><b>L2 打靶：</b>${s.converged?'已收敛':'未收敛'}，迭代 ${s.iterations} 次，出露点 x₂=${fmt(s.x2,4)} m，水平内缩 L_c=${fmt(s.L_c,4)} m（闭式 ${fmt(s.closed_form_Lc,4)}，相对误差 ${s.lcf_error.toExponential(1)}）。三级筛选：方向 ${s.screening.direction?'✓':'✗'} / 耗散 ${s.screening.dissipation?'✓':'✗'} / 边界 ${s.screening.boundary?'✓':'✗'}，可容许=${s.admissible}</div>`;
  document.getElementById("kv").innerHTML=[["打靶残差",s.residual.toExponential(2)],["临界埋深 h_cr",fmt(s.h_cr_implied,3)+" m"],["Φ(s)",fmt(s.screening.phi,3)]].map(x=>`<span>${x[0]}</span><span>${x[1]}</span>`).join("");
  document.getElementById("figs").innerHTML=`<figure><img src="data:image/png;base64,${d.fig}" alt="L2"><figcaption>L2 打靶滑动面（红线为打靶解，蓝线为闭式解）</figcaption></figure>`;
  document.getElementById("extra").innerHTML="L2 按专著算法 17.1：欧拉方程通解 + RK4 积分 + x₂ 二分打靶；被动支为主动支纯镜像。";
}

async function runL3(){
  document.getElementById("err").textContent="";
  const params=read();
  const q=id=>parseFloat(document.getElementById(id).value);
  const rate={h:params.h, B_c:q("rate_Bc"), d:q("rate_d"), rho_b:q("rate_rho"),
              C_b:q("rate_Cb"), k_d:1.5, phi_r:q("rate_phir"), mu_d:0.70, I0:0.30,
              xi:1.0, tau0:0.0, g:9.81};
  if(Object.values(rate).some(v=>!isFinite(v))){ document.getElementById("err").textContent="L3 参数无效"; return; }
  const r=await fetch("/api/l3",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({params:rate, phi_deg:Math.degrees(Math.atan(params.A))})});
  const d=await r.json();
  if(d.error){ document.getElementById("err").textContent=d.error; return; }
  const s=d.result;
  const isDeg = s.solution_type.indexOf("degraded")>=0;
  document.getElementById("banner").innerHTML=`<div class="banner ${isDeg?'warn':'ok'}"><b>L3 速率链：</b>${s.domain}　h/D=${fmt(s.h_over_D,2)}　类型 ${s.solution_type}</div>`+(s.warnings.length?`<div class="banner warn">${s.warnings.join(" ")}</div>`:"");
  document.getElementById("kv").innerHTML=[["Beverloo Q",fmt(s.Q_vol,3)+" m³/s"],["推进速率 v",fmt(s.v,3)+" m/s"],["贯通时间 T",fmt(s.T,3)+" s"],["漏斗终径 R",fmt(s.R,3)+" m"],["惯性数 I",fmt(s.I,3)],["μ(I)",fmt(s.mu_chim,3)],["整柱自稳",s.self_stable?"是":"否"]].map(x=>`<span>${x[0]}</span><span>${x[1]}</span>`).join("");
  document.getElementById("figs").innerHTML=`<figure><img src="data:image/png;base64,${d.fig}" alt="L3"><figcaption>L3 塌落时间线（深度 z–时间 t）与五阶段</figcaption></figure>`;
  document.getElementById("extra").innerHTML="<b>五阶段：</b>"+s.stages.map(x=>`${x.stage}.${x.name}(t=${fmt(x.t,2)}s)`).join(" → ")+`<br>${s.stability_note}`;
  LAST_L3=s;
  document.getElementById("l3slider").value=0;
  document.getElementById("player").style.display="block";
  drawL3Frame();
  mirrorCommon("flow-mirror", "L3 颗粒流速率链结果");
}
// 把共享计算台的 banner/kv/figs/extra 镜像到指定视图
function mirrorCommon(dstId, title){
  const dst=document.getElementById(dstId); if(!dst) return;
  const g=id=>document.getElementById(id)?document.getElementById(id).innerHTML:"";
  dst.innerHTML="<h3>"+title+"</h3>"+g("banner")+"<div class='kv'>"+g("kv")+"</div>"+
    "<div class='grid'>"+g("figs")+"</div><div class='note'>"+g("extra")+"</div>";
}

function hidePlayer(){
  if(PLAY_TIMER){ clearInterval(PLAY_TIMER); PLAY_TIMER=null; }
  if(ANIM_TIMER){ clearInterval(ANIM_TIMER); ANIM_TIMER=null; }
  const e=document.getElementById("player"); if(e) e.style.display="none";
  const a=document.getElementById("animpane"); if(a) a.style.display="none";
  const fem=document.getElementById("fempane"); if(fem) fem.style.display="none";
  const fa=document.getElementById("femanimpane"); if(fa) fa.style.display="none";
  const fe=document.getElementById("felapane"); if(fe) fe.style.display="none";
  const dp=document.getElementById("dempane"); if(dp) dp.style.display="none";
  const cp=document.getElementById("conepane"); if(cp) cp.style.display="none";
  const cs=document.getElementById("casespane"); if(cs) cs.style.display="none";
}

function zAtTime(t){
  const tl=LAST_L3.timeline;
  if(!tl.length) return 0;
  if(t<=tl[0].t) return tl[0].z;
  for(let i=1;i<tl.length;i++){
    if(tl[i].t>=t){
      const a=tl[i-1], b=tl[i];
      const f=(t-a.t)/((b.t-a.t)||1);
      return a.z+f*(b.z-a.z);
    }
  }
  return tl[tl.length-1].z;
}

function stageAtTime(t){
  const st=LAST_L3.stages||[];
  let name="静力核查";
  for(const s of st){ if(t>=s.t) name=s.name; }
  return name;
}

function drawL3Frame(){
  if(!LAST_L3) return;
  const frac=parseFloat(document.getElementById("l3slider").value)/1000;
  const t=frac*LAST_L3.T, z=zAtTime(t);
  const H=LAST_L3.params.h||3;
  const top=20, bottom=235, full=bottom-top;
  const yf=top+(z/H)*full;
  const w=92, x0=64;
  const svg=document.getElementById("l3svg");
  svg.innerHTML=
    '<rect x="'+x0+'" y="'+top+'" width="'+w+'" height="'+full+'" fill="#f3f5f7" stroke="#888"/>'+
    '<rect x="'+x0+'" y="'+top+'" width="'+w+'" height="'+Math.max(0,yf-top)+'" fill="#d9e4f0"/>'+
    '<line x1="'+(x0-8)+'" y1="'+yf+'" x2="'+(x0+w+8)+'" y2="'+yf+'" stroke="#c00" stroke-width="2.5"/>'+
    '<text x="6" y="'+(top+full+14)+'" font-size="10">z=0</text>'+
    '<text x="6" y="'+(top+10)+'" font-size="10">z='+fmt(H,1)+' m</text>'+
    '<text x="'+(x0+w+14)+'" y="'+(yf+4)+'" font-size="11" fill="#c00">'+fmt(z,2)+' m</text>';
  document.getElementById("l3frameinfo").innerHTML=
    "t = "+fmt(t,2)+" s / "+fmt(LAST_L3.T,2)+" s<br>"+
    "前锋深度 z = "+fmt(z,3)+" m<br>"+
    "当前阶段："+stageAtTime(t)+"<br>"+
    "v = "+fmt(LAST_L3.v,3)+" m/s";
}

function togglePlay(){
  if(!LAST_L3) return;
  if(PLAY_TIMER){ clearInterval(PLAY_TIMER); PLAY_TIMER=null; return; }
  PLAY_TIMER=setInterval(()=>{
    const e=document.getElementById("l3slider");
    let v=parseFloat(e.value)+6;
    if(v>1000){ v=0; }
    e.value=v; drawL3Frame();
  },40);
}

// ===== 二维弹塑性 FEM 力学场（数值解）=====
async function runFEM(){
  document.getElementById("err").textContent=""; hidePlayer();
  let params; try{ params=read(); }
  catch(e){ document.getElementById("err").textContent=e.message; return; }
  const pane=document.getElementById("fempane");
  pane.style.display="block";
  document.getElementById("femfig").innerHTML='<div class="note">网格求解中，约需数秒…</div>';
  document.getElementById("feminfo").innerHTML="";
  try{
    const r=await fetch("/api/fem",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({params:params})});
    const d=await r.json();
    if(d.error){ document.getElementById("err").textContent=d.error; return; }
    const s=d.result, meta=s.meta, cv=s.curve;
    document.getElementById("feminfo").innerHTML=
      "网格 "+meta.grid[0]+"×"+meta.grid[1]+"（"+meta.n_elements+" 单元 / "+meta.n_nodes+" 节点）<br>"+
      "初始静止压力 "+fmt(cv[0].q_kPa,2)+" kPa → 末帧 "+fmt(cv[cv.length-1].q_kPa,2)+" kPa<br>"+
      "塑性区占比 "+fmt(100*s.field.plastic_frac,1)+"%　收敛："+(meta.converged?"是":"否")+"<br>"+
      "c'="+fmt(meta.c_eff,1)+" kPa，φ'="+fmt(meta.phi_eff_deg,1)+"°　本构自检："+(d.selfcheck.all_pass?"通过":"未通过");
    document.getElementById("femfig").innerHTML=
      '<figure><img src="data:image/png;base64,'+d.fig+'" alt="FEM" style="width:100%">'+
      '<figcaption>左：偏应力 q 云图；中：塑性区（红=屈服单元）；右：活门压力—位移曲线（虚线=初始静止压力）</figcaption></figure>';
  }catch(e){ document.getElementById("err").textContent="FEM 求解失败："+e.message; }
  mirrorPane("fem");
}

// P4：把计算台的结果面板镜像到数值视图对应子标签
function mirrorPane(kind){
  const map={fem:["feminfo","femfig","n-fem-mirror"],
             fela:["felainfo","felafig","n-fela-mirror"],
             cone:["coneinfo","conefig","n-cone-mirror"]};
  const m=map[kind]; if(!m) return;
  const info=document.getElementById(m[0]), fig=document.getElementById(m[1]);
  const dst=document.getElementById(m[2]); if(!info||!fig||!dst) return;
  dst.innerHTML='<div class="kv" style="display:block;line-height:1.8">'+info.innerHTML+'</div>'+fig.innerHTML;
}

// ===== FELA 极限分析上下界夹逼（方案 M7）=====
async function runFELA(){
  document.getElementById("err").textContent=""; hidePlayer();
  let params; try{ params=read(); }
  catch(e){ document.getElementById("err").textContent=e.message; return; }
  const pane=document.getElementById("felapane");
  pane.style.display="block";
  document.getElementById("felafig").innerHTML='<div class="note">LP 求解中…</div>';
  const psi=parseFloat(document.getElementById("fela_psi").value);
  const opts={K:12,n_points:41};
  if(isFinite(psi)) opts.psi_deg=psi;
  try{
    const r=await fetch("/api/fela",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({params:params,opts:opts})});
    const d=await r.json();
    if(d.error){ document.getElementById("err").textContent=d.error; return; }
    const s=d.result, rb=s.resistance, bk=s.bracket;
    const applicable=s.meta.applicable;
    const lines=[
      "线性化段数 K="+fmt(s.meta.K,0)+"，滑面离散点 "+fmt(s.meta.n_points,0),
      "适用域："+(applicable?"浅埋适用（h/D="+fmt(rb.h_over_D,2)+"）":"超界 "+fmt(rb.h_over_D,2)+"（非物理，不给夹逼）"),
      "抗力 Ra="+fmt(rb.Ra_LB,3)+" ≤ "+fmt(rb.Ra_exact,3)+" ≤ "+fmt(rb.Ra_UB,3)+" kPa·m（L1 精确解居中："+rb.Ra_interval_ok+"）",
      "主动支护压力夹逼 q∈["+fmt(bk.q_LB_kPa,4)+", "+fmt(bk.q_UB_kPa,4)+"] kPa；L1 闭式 "+fmt(d.band.q_l1_closed_form,4)+" kPa",
      "夹逼成立："+(bk.ok?"是":"否")+"（区间宽 "+fmt(rb.q_active_width,4)+" kPa）"
    ];
    if(rb.davis) lines.push("Davis 折减 ψ="+fmt(rb.davis.psi_deg,1)+"°：ratio="+fmt(rb.davis.ratio,4)+
      "，折减上限 q="+fmt(rb.davis.q_active_UB_reduced,3)+" kPa（独立工程口径）");
    document.getElementById("felainfo").innerHTML=lines.join("<br>");
    document.getElementById("felafig").innerHTML=
      '<figure><img src="data:image/png;base64,'+d.fig+'" alt="FELA bracket" style="width:100%">'+
      '<figcaption>左：上下界夹逼带随线性化段数 K 收窄（虚线=L1 闭式解）；右：区间宽度对数下降</figcaption></figure>';
  }catch(e){ document.getElementById("err").textContent="FELA 求解失败："+e.message; }
  mirrorPane("fela");
}

// ===== DEM 二维颗粒流（方案 M8，真接触求解）=====
async function runDEM(){
  document.getElementById("err").textContent=""; hidePlayer();
  let params; try{ params=read(); }
  catch(e){ document.getElementById("err").textContent=e.message; return; }
  const n=parseInt(document.getElementById("dem_n").value)||360;
  const settle=parseInt(document.getElementById("dem_settle").value)||150;
  const steps=parseInt(document.getElementById("dem_steps").value)||500;
  const mu=parseFloat(document.getElementById("dem_mu").value);
  const p=Object.assign({},params,{n_particles:n});
  if(isFinite(mu)) p.mu=mu;
  const o={settle_steps:settle,n_steps:steps,save_every:Math.max(1,Math.round(steps/25)),
           max_particles:1200};
  const pane=document.getElementById("dempane"); pane.style.display="block";
  document.getElementById("deminfo").innerHTML="DEM 接触求解中（"+n+" 颗粒 / "+(settle+steps)+" 步）…";
  document.getElementById("demfig").innerHTML="";
  try{
    const r=await fetch("/api/dem",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({params:p,opts:o})});
    const d=await r.json();
    if(d.error){ document.getElementById("err").textContent=d.error; return; }
    const s=d.result,m=s.meta,f0=s.frames[0],fl=s.frames[s.frames.length-1];
    const lines=[
      "颗粒 "+fmt(m.n_particles,0)+" 个；总时长 "+fmt(m.total_time,3)+" s（沉积 "+fmt(m.settle_steps,0)+" + 流动 "+fmt(m.n_steps,0)+" 步）",
      "稳定："+(m.stable?"是":"否")+"；峰值重叠 "+fmt(m.peak_overlap_ratio,3)+" R；帧数 "+fmt(m.n_frames,0),
      "活门关闭反力 "+fmt(f0.door_force_N,1)+" N → 开闸后 "+fmt(fl.door_force_N,1)+" N",
      "峰值动能 "+fmt(m.kinetic_peak_J,1)+" J；末帧接触数 "+fmt(m.final_n_contacts,0),
      "本构自检："+(d.selfcheck.all_pass?"全部通过":"有失败项")
    ];
    document.getElementById("deminfo").innerHTML=lines.join("<br>");
    document.getElementById("demfig").innerHTML=
      '<figure><img src="data:image/png;base64,'+d.fig+'" alt="DEM particle flow" style="width:100%">'+
      '<figcaption>四阶段颗粒流（按速度着色，红=快）：关闭→开闸→漏斗成形→流动；虚线=开启的活门</figcaption></figure>';
  }catch(e){ document.getElementById("err").textContent="DEM 求解失败："+e.message; }
  mirrorCommon("dem-mirror", "离散元颗粒接触求解结果");
}

// ===== 三维锥形极限平衡（方案 M8 配套）=====
async function runCone(){
  document.getElementById("err").textContent=""; hidePlayer();
  let params; try{ params=read(); }
  catch(e){ document.getElementById("err").textContent=e.message; return; }
  const phi=parseFloat(document.getElementById("cone_phi").value);
  const c=parseFloat(document.getElementById("cone_c").value);
  const th=parseFloat(document.getElementById("cone_theta").value);
  const K=parseFloat(document.getElementById("cone_K").value);
  const p=Object.assign({},params);
  if(isFinite(phi)) p.phi_deg=phi;
  if(isFinite(c)) p.c=c;
  if(isFinite(th)) p.theta_deg=th;
  if(isFinite(K)) p.K=K;
  const pane=document.getElementById("conepane"); pane.style.display="block";
  document.getElementById("coneinfo").innerHTML="三维轴对称极限平衡求解中…";
  try{
    const r=await fetch("/api/cone",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({params:p})});
    const d=await r.json();
    if(d.error){ document.getElementById("err").textContent=d.error; return; }
    const lines=d.results.map(x=>{
      const q=x.result;
      return x.meta.morph+"：W="+fmt(q.weight_kN,1)+" kN，S="+fmt(q.side_resistance_kN,1)+
        " kN，q="+fmt(q.support_pressure_kPa,3)+" kPa，动员 "+fmt(100*q.mobilized_fraction,1)+"%";
    });
    if(d.critical_depth) lines.push("临界埋深 h_cr："+(d.critical_depth.has_root?
      fmt(d.critical_depth.h_cr,3)+" m":"搜索区间内无自稳根"));
    lines.push("自检："+(d.selfcheck.all_pass?"全部通过":"有失败项"));
    document.getElementById("coneinfo").innerHTML=lines.join("<br>");
    document.getElementById("conefig").innerHTML=
      '<figure><img src="data:image/png;base64,'+d.fig+'" alt="3D cone" style="width:100%">'+
      '<figcaption>左：三形态轴对称滑面剖面；右：主动支护压力量级对照（维度不同，不与 L1 判同一性）</figcaption></figure>';
  }catch(e){ document.getElementById("err").textContent="三维锥形求解失败："+e.message; }
  mirrorPane("cone");
}

// ===== 工程案例模板（方案 M9，专著第19章五案例）=====
let CASES_INDEX = null;

async function runCases(){
  document.getElementById("err").textContent=""; hidePlayer();
  const pane=document.getElementById("casespane"); pane.style.display="block";
  const sel=document.getElementById("caseSelect");
  const info=document.getElementById("caseInfo");
  const fig=document.getElementById("caseFig");
  sel.innerHTML='<option value="">加载中…</option>';
  info.innerHTML="正在加载案例索引…"; fig.innerHTML="";
  try{
    const r=await fetch("/api/cases");
    const d=await r.json();
    if(d.error){ document.getElementById("err").textContent=d.error; return; }
    CASES_INDEX=d;
    sel.innerHTML=d.cases.map(c=>'<option value="'+c.id+'">'+c.name+'</option>').join("");
    showCaseInfo();
  }catch(e){ document.getElementById("err").textContent="案例加载失败："+e.message; }
}

function showCaseInfo(){
  if(!CASES_INDEX) return;
  const id=document.getElementById("caseSelect").value;
  const c=CASES_INDEX.cases.find(x=>x.id===id);
  if(!c) return;
  const s=CASES_INDEX.summary;
  const lines=[
    "<b>"+c.name+"</b>",
    "来源："+c.source,
    "工况："+c.mode+"；形态："+c.morphology,
    "情景："+c.scenario,
    "判读："+c.judgement,
    "警示："+c.caution,
    "——",
    "索引自检：案例 "+s.n_cases+" 个；复算全部吻合："+(s.all_comparison_ok?"是":"否")+
      "；反验通过："+(s.selfcheck_ok?"是":"否"),
    "主动瓮形地表宽/洞跨："+fmt(s.active_range[0],2)+"–"+fmt(s.active_range[1],2),
    "关键提示："+s.key_warning
  ];
  document.getElementById("caseInfo").innerHTML=lines.join("<br>");
}

async function loadCaseParams(){
  if(!CASES_INDEX){ document.getElementById("err").textContent="请先点击「工程案例模板」加载案例"; return; }
  const id=document.getElementById("caseSelect").value;
  if(!id){ document.getElementById("err").textContent="请先选择案例"; return; }
  document.getElementById("err").textContent="";
  try{
    const r=await fetch("/api/case",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({id:id})});
    const d=await r.json();
    if(d.error){ document.getElementById("err").textContent=d.error; return; }
    const z=d.result, p=z.params;
    KEYS.forEach(k=>{ if(p[k]!==undefined && p[k]!==null) document.getElementById(k).value=p[k]; });
    const md=document.getElementById("mode");
    if(Array.from(md.options).some(o=>o.value===z.case.mode)) md.value=z.case.mode;
    const extra=[];
    const psi=p.psi0_deg;
    extra.push("主案例 ψ₀："+(psi===null||psi===undefined?"关联流动（无 ψ₀）":
      fmt(psi,1)+"°（非关联，案例复算用；L1 主输入无此框）"));
    z.variants.forEach(v=>{
      const vp=v.params;
      extra.push("变体「"+v.label+"」ψ₀："+(vp.psi0_deg===null||vp.psi0_deg===undefined?
        "关联":fmt(vp.psi0_deg,1)+"°")+"；工况 "+v.mode);
    });
    document.getElementById("caseInfo").innerHTML+="<br><br><b>参数已载入上方输入框。</b><br>"+extra.join("<br>");
  }catch(e){ document.getElementById("err").textContent="载入案例参数失败："+e.message; }
}

async function recalcCase(){
  if(!CASES_INDEX){ document.getElementById("err").textContent="请先点击「工程案例模板」加载案例"; return; }
  const id=document.getElementById("caseSelect").value;
  if(!id){ document.getElementById("err").textContent="请先选择案例"; return; }
  document.getElementById("err").textContent="";
  const info=document.getElementById("caseInfo"), fig=document.getElementById("caseFig");
  info.innerHTML="复算中…"; fig.innerHTML="";
  try{
    const r=await fetch("/api/case",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({id:id})});
    const d=await r.json();
    if(d.error){ document.getElementById("err").textContent=d.error; return; }
    const z=d.result, res=z.result;
    const cmpRows=(title,comp)=>{
      const ks=Object.keys(comp);
      if(!ks.length) return [];
      return ["<b>"+title+"</b>"].concat(ks.map(k=>{
        const x=comp[k];
        return k+"：复算 "+fmt(x.computed,4)+" / 原书 "+fmt(x.book,4)+
          "；误差 "+fmt(x.abs_error,4)+"（"+(x.ok?"吻合":"偏差")+"）";
      }));
    };
    const lines=["<b>"+z.case.name+"</b>；工况 "+z.case.mode+
      "；复算与原书逐项对照："+(z.all_comparison_ok?"全部吻合":"存在偏差")];
    lines.push.apply(lines,cmpRows("主案例",z.comparison));
    z.variants.forEach(v=>lines.push.apply(lines,cmpRows("变体「"+v.label+"」",v.comparison)));
    if(res.selfcheck_error!==null && res.selfcheck_error!==undefined)
      lines.push("反验 L_c(h_cr)=l：误差 "+res.selfcheck_error.toExponential(2)+" m");
    if(res.closure_inadmissible)
      lines.push("闭合支判据：σ(x₂)="+fmt(res.closure_sigma_at_surface,3)+
        " kPa < −σ_t，越界 "+fmt(res.closure_exceed_kPa,3)+" kPa → 不可容许（近井筒渐进）");
    lines.push("边界："+z.boundary);
    info.innerHTML=lines.join("<br>");
    fig.innerHTML='<figure><img src="data:image/png;base64,'+d.fig+'" alt="case comparison" style="width:100%">'+
      '<figcaption>复算值（蓝）vs 专著第19章原书值（灰）；变体按其标签前缀标注</figcaption></figure>';
  }catch(e){ document.getElementById("err").textContent="案例复算失败："+e.message; }
}

// ===== FEM 应力场动态云图（方案 M5 / M6）=====
async function runFEMAnim(){
  document.getElementById("err").textContent=""; hidePlayer();
  let params; try{ params=read(); }
  catch(e){ document.getElementById("err").textContent=e.message; return; }
  const pane=document.getElementById("femanimpane");
  pane.style.display="block";
  document.getElementById("femGif").innerHTML="";
  document.getElementById("femFrameImg").innerHTML='<div class="note">正在逐帧求解应力场，约需十余秒…</div>';
  document.getElementById("femFrameInfo").innerHTML="";
  try{
    const r=await fetch("/api/fem_anim",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({params:params})});
    const d=await r.json();
    if(d.error){ document.getElementById("err").textContent=d.error; return; }
    LAST_FEM_ANIM=d;
    document.getElementById("femGif").innerHTML=
      '<img src="data:image/gif;base64,'+d.result.gif+'" alt="FEM 动态云图" style="width:100%;max-width:900px">';
    document.getElementById("femAnimSlider").value=0;
    drawFEMFrame();
  }catch(e){ document.getElementById("err").textContent="动态云图失败："+e.message; }
}

function drawFEMFrame(){
  if(!LAST_FEM_ANIM) return;
  const A=LAST_FEM_ANIM, fr=A.result.frames, cv=A.curve;
  const n=fr.length;
  const i=Math.max(0,Math.min(n-1,
    Math.round(parseFloat(document.getElementById("femAnimSlider").value)/1000*(n-1))));
  document.getElementById("femFrameImg").innerHTML=
    '<img src="data:image/png;base64,'+fr[i]+'" alt="frame '+i+'" style="width:100%;max-width:900px">';
  const c=cv[i];
  document.getElementById("femFrameInfo").innerHTML=
    "帧 "+i+" / "+(n-1)+"<br>活门下移 "+fmt(c.door_down,3)+" m<br>"+
    "活门压力 "+fmt(c.q_kPa,2)+" kPa<br>塑性区占比 "+fmt(100*c.plastic_frac,1)+"%<br>"+
    "本步迭代 "+c.iters+" 次，残差 "+c.residual.toExponential(2)+"<br>"+
    "峰值压力 "+fmt(A.peak_q_kPa,2)+" kPa，收敛："+(A.converged?"是":"否");
}

// ===== 二维坍塌过程动画（运动学演示）=====
async function runCollapseAnim(){
  document.getElementById("err").textContent=""; hidePlayer();
  let params; try{ params=read(); }
  catch(e){ document.getElementById("err").textContent=e.message; return; }
  if(ANIM_TIMER){ clearInterval(ANIM_TIMER); ANIM_TIMER=null; }
  document.getElementById("animSlider").value=0;
  const r=await fetch("/api/anim",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({params:params})});
  const d=await r.json();
  if(d.error){ document.getElementById("err").textContent=d.error; return; }
  LAST_ANIM=d.result;
  document.getElementById("animpane").style.display="block";
  drawAnimFrame();
}

function toggleAnim(){
  if(!LAST_ANIM) return;
  if(ANIM_TIMER){ clearInterval(ANIM_TIMER); ANIM_TIMER=null; return; }
  const n=LAST_ANIM.frames.length;
  ANIM_TIMER=setInterval(()=>{
    const e=document.getElementById("animSlider");
    let v=parseFloat(e.value)+1000/(n-1);
    if(v>1000){ v=0; }
    e.value=v; drawAnimFrame();
  },60);
}

function drawAnimFrame(){
  if(!LAST_ANIM) return;
  const A=LAST_ANIM, g=A.geometry;
  const n=A.frames.length;
  const idx=Math.max(0,Math.min(n-1,Math.round(parseFloat(document.getElementById("animSlider").value)/1000*(n-1))));
  const f=A.frames[idx];
  const l=g.l, h=g.h, D=g.D;
  const xmin=-0.3*D, xmax=1.3*D, zmin=-0.05*h, zmax=h+0.32*D;
  const X=x=>60+(x-xmin)/(xmax-xmin)*540;
  const Z=z=>40+(z-zmin)/(zmax-zmin)*350;
  let s='';
  // 地表线 + 漏斗凹陷
  s+='<polyline fill="none" stroke="#333" stroke-width="2" points="'+
     f.surface.map(p=>X(p[0]).toFixed(1)+','+Z(p[1]).toFixed(1)).join(' ')+'"/>';
  // 滑面（左右两支）
  s+='<polyline fill="none" stroke="#1f6fb5" stroke-width="2" stroke-dasharray="5 3" points="'+
     f.slip.map(p=>X(p[0]).toFixed(1)+','+Z(p[1]).toFixed(1)).join(' ')+'"/>';
  // 静态土层底色（滑体外）——用整块浅色，滑体内稍深
  // 活门：洞底 z=h，从 x=0 到 2l，下移 door_down
  const yd=Z(h+f.door_down);
  s+='<rect x="'+X(0).toFixed(1)+'" y="'+Z(h).toFixed(1)+'" width="'+(X(D)-X(0)).toFixed(1)+'" height="6" fill="#999"/>';
  s+='<line x1="'+X(0).toFixed(1)+'" y1="'+yd.toFixed(1)+'" x2="'+X(D).toFixed(1)+'" y2="'+yd.toFixed(1)+'" stroke="#d33" stroke-width="5"/>';
  // 前锋线（自洞底向上推进，当前高度 h - z_front）
  const yf=Z(h-f.z_front);
  s+='<line x1="'+X(0).toFixed(1)+'" y1="'+yf.toFixed(1)+'" x2="'+X(D).toFixed(1)+'" y2="'+yf.toFixed(1)+'" stroke="#e8a33d" stroke-width="2" stroke-dasharray="3 3"/>';
  // 粒子：静止灰、运动红；裁切到 zmax
  for(const p of f.particles){
    if(p[1]>zmax) continue;
    const px=X(p[0]), py=Z(p[1]);
    if(px<58||px>602||py<38||py>392) continue;
    s+='<circle cx="'+px.toFixed(1)+'" cy="'+py.toFixed(1)+'" r="2.1" fill="'+(p[2]?'#d94b3a':'#9fb0c0')+'" opacity="'+(p[2]?'0.95':'0.55')+'"/>';
  }
  // 标注
  s+='<text x="60" y="26" font-size="12" fill="#333">地表</text>';
  s+='<text x="60" y="'+(Z(h)+16).toFixed(1)+'" font-size="12" fill="#333">洞底 z=h</text>';
  s+='<text x="'+(X(D)+6).toFixed(1)+'" y="'+(yf+4).toFixed(1)+'" font-size="11" fill="#c80">前锋</text>';
  document.getElementById("animsVG").innerHTML=s;
  document.getElementById("animFrameInfo").innerHTML=
    "帧 "+f.i+" / "+(n-1)+"<br>t = "+fmt(f.t,3)+" s / "+fmt(A.meta.T,3)+" s<br>"+
    "前锋推进 = "+fmt(f.z_front,3)+" m<br>活门下移 = "+fmt(f.door_down,3)+" m<br>"+
    "地表漏斗半径 = "+fmt(f.crater_r,3)+" m<br>阶段："+f.stage;
}

// ===== P3：坍塌图示意（真实参数驱动的运动学几何）=====
async function runSketch(mode){
  document.getElementById("err").textContent="";
  let params; try{ params=read(); }
  catch(e){ document.getElementById("err").textContent=e.message; return; }
  const r=await fetch("/api/anim",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({params:params, passive:mode==="passive"})});
  const d=await r.json();
  if(d.error){ document.getElementById("err").textContent=d.error; return; }
  SKETCH[mode]=d.result;
  document.getElementById("sketch"+cap(mode)+"Slider").value=0;
  drawSketch(mode);
}
function cap(s){ return s.charAt(0).toUpperCase()+s.slice(1); }
function drawSketch(mode){
  const A=SKETCH[mode]; if(!A) return;
  const g=A.geometry, n=A.frames.length;
  const sl=document.getElementById("sketch"+cap(mode)+"Slider");
  const idx=Math.max(0,Math.min(n-1,Math.round(parseFloat(sl.value)/1000*(n-1))));
  const f=A.frames[idx];
  const l=g.l, h=g.h, D=g.D;
  const xmin=-0.3*D, xmax=1.3*D, zmin=-0.05*h, zmax=h+0.32*D;
  const X=x=>60+(x-xmin)/(xmax-xmin)*540;
  const Z=z=>40+(z-zmin)/(zmax-zmin)*350;
  const col=mode==="active"?"#185FA5":"#993C1D";
  let s='';
  // 地表、滑面、活门（Fig.1 图面语言）
  s+='<polyline fill="none" stroke="#333" stroke-width="2" points="'+
     f.surface.map(p=>X(p[0]).toFixed(1)+','+Z(p[1]).toFixed(1)).join(' ')+'"/>';
  s+='<polyline fill="none" stroke="'+col+'" stroke-width="2.4" stroke-dasharray="6 3" points="'+
     f.slip.map(p=>X(p[0]).toFixed(1)+','+Z(p[1]).toFixed(1)).join(' ')+'"/>';
  const doorY=Z(h+(mode==="active"?f.door_down:-f.door_down));
  s+='<line x1="'+X(0).toFixed(1)+'" y1="'+doorY.toFixed(1)+'" x2="'+X(D).toFixed(1)+
     '" y2="'+doorY.toFixed(1)+'" stroke="'+col+'" stroke-width="6"/>';
  for(const p of f.particles){
    if(p[1]>zmax) continue;
    const px=X(p[0]), py=Z(p[1]);
    if(px<58||px>602||py<38||py>392) continue;
    s+='<circle cx="'+px.toFixed(1)+'" cy="'+py.toFixed(1)+'" r="2.0" fill="'+
       (p[2]?col:'#aab6c2')+'" opacity="'+(p[2]?'0.9':'0.5')+'"/>';
  }
  // 标注：出露点 x₂、洞半宽 l、覆土 h、q₁/q₂
  s+='<text x="60" y="26" font-size="12" fill="#333">地表</text>';
  s+='<text x="'+(X(g.x_outcrop)+4).toFixed(1)+'" y="'+(Z(0)-6).toFixed(1)+
     '" font-size="11" fill="'+col+'">x₂</text>';
  s+='<text x="'+(X(D)+6).toFixed(1)+'" y="'+(Z(h)+4).toFixed(1)+
     '" font-size="11" fill="#333">2l</text>';
  s+='<text x="'+(X(1.18*D)).toFixed(1)+'" y="'+((Z(0)+Z(h))/2).toFixed(1)+
     '" font-size="11" fill="#333">h</text>';
  s+='<text x="'+(X(l)+6).toFixed(1)+'" y="'+(doorY+18).toFixed(1)+
     '" font-size="11" fill="'+col+'">q₁</text>';
  document.getElementById("sketch"+cap(mode)+"Svg").innerHTML=s;
  const morph=STATE.morph||"urn";
  document.getElementById("sketch"+cap(mode)+"Info").innerHTML=
    "工况："+(mode==="active"?"主动塌落":"被动顶起")+"<br>"+
    "示意形态："+({funnel:"漏斗",urn:"瓮形",shaft:"井筒"}[morph])+"（仅曲率选择）<br>"+
    "帧 "+f.i+" / "+(n-1)+"<br>t = "+fmt(f.t,3)+" s<br>"+
    "出露点 x₂ = "+fmt(g.x_outcrop,3)+" m<br>"+
    "洞宽 2l = "+fmt(D,3)+" m<br>"+
    "覆土 h = "+fmt(h,3)+" m<br>"+
    "阶段："+f.stage+"<br><br>"+
    "<span style='color:#a00'><b>边界：</b>"+A.meta.boundary_note+"</span>";
}
function toggleSketch(mode){
  if(SKETCH.timer){ clearInterval(SKETCH.timer); SKETCH.timer=null; return; }
  const n=SKETCH[mode]?SKETCH[mode].frames.length:0; if(!n) return;
  SKETCH.mode=mode;
  const sl=document.getElementById("sketch"+cap(mode)+"Slider");
  SKETCH.timer=setInterval(()=>{
    let v=parseFloat(sl.value)+1000/(n-1); if(v>1000) v=0;
    sl.value=v; drawSketch(mode);
  },60);
}
function mountCases(mode){
  const src=document.getElementById("casespane");
  const dst=document.getElementById(mode==="active"?"a-cases-mount":"v-cases-mount");
  if(!src||!dst) return;
  dst.appendChild(src); src.style.display="block";
  if(!CASES_INDEX) runCases();
}

async function runMirror(){
  document.getElementById("err").textContent=""; hidePlayer();
  let params; try{ params=read(); }
  catch(e){ document.getElementById("err").textContent=e.message; return; }
  const r=await fetch("/api/mirror",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({params:params})});
  const d=await r.json();
  if(d.error){ document.getElementById("err").textContent=d.error; return; }
  const s=d.result;
  document.getElementById("banner").innerHTML=
    `<div class="banner ${s.mirror_ok?'ok':'warn'}"><b>镜像对照：</b>主动出露 x₂=${fmt(s.x2_active,4)} m，被动出露 x₂=${fmt(s.x2_passive,4)} m，两者之和 ${fmt(s.x2_sum,4)} m（2l=${fmt(s.two_l,4)} m）；逐点最大误差 ${s.max_mirror_error_m.toExponential(2)} m</div>`;
  document.getElementById("kv").innerHTML=[["洞半宽 l",fmt(s.l,3)+" m"],["覆土 h",fmt(s.h,3)+" m"],["镜像逐点最大误差",s.max_mirror_error_m.toExponential(2)+" m"]].map(x=>`<span>${x[0]}</span><span>${x[1]}</span>`).join("");
  document.getElementById("figs").innerHTML=`<figure><img src="data:image/png;base64,${d.fig}" alt="mirror"><figcaption>主动塌落与被动顶起滑面镜像对照（虚线为主动支关于洞中线 x=l 的镜像）</figcaption></figure>`;
  document.getElementById("extra").innerHTML=s.note;
}

async function runGTT(){
  document.getElementById("err").textContent=""; hidePlayer();
  let params; try{ params=read(); }
  catch(e){ document.getElementById("err").textContent=e.message; return; }
  const s0raw=document.getElementById("gtt_sigma0").value.trim();
  const payload={params:params, mode:document.getElementById("mode").value,
                 sigma0:s0raw===""?null:parseFloat(s0raw)};
  if(payload.sigma0!==null && !isFinite(payload.sigma0)){
    document.getElementById("err").textContent="GTT 切点不是有效数字"; return; }
  const r=await fetch("/api/gtt",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify(payload)});
  const d=await r.json();
  if(d.error){ document.getElementById("err").textContent=d.error; return; }
  const s=d.result, t=s.tangent, m=s.mechanism, chk=s.table_check;
  const round=chk.rounding_rows.length?`（表 13.2 第 ${chk.rounding_rows.join(",")} kPa 行为原表印刷舍入差，已在结果中标出）`:"";
  document.getElementById("banner").innerHTML=
    `<div class="banner ${chk.all_pass?'ok':'warn'}"><b>GTT 切线：</b>tanδ=${fmt(t.tan_delta,4)}，δ=ψ=${fmt(t.delta_deg,2)}°，c_t=${fmt(t.c_t,3)} kPa；表 13.2 ${chk.all_pass?'逐项通过':'存在偏差'} ${round}</div>`+
    `<div class="banner ${m.refined&&m.theorem13_2_rel_err<1e-5?'ok':'warn'}"><b>定理 13.2：</b>耗散上界最小点 σ₀=${fmt(m.sigma0_opt,4)} kPa，滑面正应力加权均值 σ̄=${fmt(m.sigma_bar,4)} kPa，相对误差 ${m.theorem13_2_rel_err.toExponential(2)}</div>`;
  document.getElementById("kv").innerHTML=[
    ["切点 σ₀",fmt(t.sigma_0,3)+" kPa"],["滑面倾角 90°−ψ",fmt(90-t.delta_deg,2)+"°"],
    ["切点剪应力 τ",fmt(t.tau_at_point,3)+" kPa"],["切线构造残差",t.selfcheck_residual.toExponential(2)],
    ["D 真值",fmt(m.D_true,3)],["D 上界",fmt(m.D_upper,3)],["D 下界",fmt(m.D_lower,3)],
    ["上界余量",fmt(m.upper_residual,3)],["下界余量",fmt(m.lower_residual,4)]
  ].map(x=>`<span>${x[0]}</span><span>${x[1]}</span>`).join("");
  document.getElementById("figs").innerHTML=`<figure><img src="data:image/png;base64,${d.fig}" alt="GTT"><figcaption>GTT 幂型包线、切线上界、弦线下界与定理由线扫描</figcaption></figure>`;
  document.getElementById("extra").innerHTML=
    `<b>表 13.2 校核：</b>${chk.results.map(x=>`B=${x.B},σ₀=${x.sigma_0}:${x.strict_ok?'精确':'舍入'}✓`).join("　")}`+
    `<br><b>边界：</b>${m.boundary_note}。定理 13.1 切点倾角等于剪胀角；B=1 退化为 Mohr–Coulomb。`;
}

async function runSat(){
  document.getElementById("err").textContent=""; hidePlayer();
  let params; try{ params=read(); }
  catch(e){ document.getElementById("err").textContent=e.message; return; }
  const r=await fetch("/api/sat",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({params:params})});
  const d=await r.json();
  if(d.error){ document.getElementById("err").textContent=d.error; return; }
  const s=d.result;
  document.getElementById("banner").innerHTML=
    `<div class="banner ${s.consistency_ok?'ok':'warn'}"><b>文献锚点：</b>N_sat=${fmt(s.N_sat,4)}，h_sat/D=${fmt(s.h_sat_over_D_printed,3)}（=${fmt(s.h_sat_over_D_exact,4)}，相对差 ${s.consistency_rel_err.toExponential(2)}）</div>`+
    `<div class="banner warn"><b>门槛区分：</b>h_cr/D=${fmt(s.h_cr_over_D,3)}（几何贯通）≠ h_sat/D=${fmt(s.h_sat_over_D_exact,3)}（力学饱和）；${s.threshold_note}</div>`;
  document.getElementById("kv").innerHTML=[
    ["h_cr (m)",fmt(s.h_cr_m,3)],["h_cr/D",fmt(s.h_cr_over_D,3)],
    ["h_sat/D (文献)",fmt(s.h_sat_over_D_exact,4)],["常数自洽",s.consistency_ok?"是":"否"]
  ].map(x=>`<span>${x[0]}</span><span>${x[1]}</span>`).join("");
  document.getElementById("figs").innerHTML="";
  document.getElementById("extra").innerHTML=
    `<table><tr><th>h/D</th><th>h (m)</th><th>L1 q1a (kPa)</th><th>整体贯通</th><th>L3 适用</th><th>说明</th></tr>`+
    s.rows.map(x=>`<tr><td>${fmt(x.h_over_D,3)}</td><td>${fmt(x.h_m,3)}</td><td>${fmt(x.q1a_kPa,2)}</td><td>${x.globally_through?'是':'否'}</td><td>${x.l3_applicable?'是':'否'}</td><td>${x.note}</td></tr>`).join("")+
    `</table><br><b>边界：</b>${s.boundary_note}。${s.source}`;
}

async function runBench2(){
  document.getElementById("err").textContent=""; hidePlayer();
  const r=await fetch("/api/bench2");
  const d=await r.json();
  if(d.error){ document.getElementById("err").textContent=d.error; return; }
  const c=d.check, a=d.anchors;
  document.getElementById("banner").innerHTML=
    `<div class="banner ${c.all_pass?'ok':'warn'}"><b>二期文献基准集：</b>自洽核验 ${c.all_pass?'通过':'未过'}；`+
    `1g ${c.counts.one_g} 项 / 离心机 ${c.counts.centrifuge} 项 / 速率适用域 ${c.counts.rate_applicability} 项</div>`+
    `<div class="banner warn"><b>定位：</b>${c.note}。全部数值逐条摘自专著，不做拟合、不推导。</div>`;
  document.getElementById("kv").innerHTML=Object.keys(c.checks)
    .map(k=>`<span>${k}</span><span>${c.checks[k]?'✓':'✗'}</span>`).join("");
  document.getElementById("figs").innerHTML="";
  const grp=(title,rows)=>`<h3>${title}</h3><table><tr><th>锚点</th><th>数值</th><th>单位</th><th>含义 / 效应</th><th>来源</th><th>专著</th></tr>`+
    rows.map(x=>{ const v=(x.value_min!==undefined)?`${x.value_min}–${x.value_max}`:x.value;
      return `<tr><td>${x.label}</td><td>${v}</td><td>${x.unit}</td><td>${x.effect}</td><td>${x.source}</td><td>${x.ref}</td></tr>`;}).join("")+`</table>`;
  document.getElementById("extra").innerHTML=
    grp("1g 活门试验",a.one_g)+"<br>"+grp("离心机试验",a.centrifuge)+"<br>"+grp("速率层适用域 / 极限分析常数",a.rate_applicability);
  mirrorCommon("one_g-mirror", "文献锚点核验结果");
}

async function exportReport(){
  if(!LAST){ return; }
  let tdata=null;
  try{ const rr=await fetch("/api/tables"); tdata=await rr.json(); }catch(e){}
  const w=window.open("","_blank");
  const res=LAST.result;
  const prov=LAST.provenance?"<h2>可复现性元数据</h2><pre>"+JSON.stringify(LAST.provenance,null,2)+"</pre>":"";
  let tbl="";
  if(tdata && tdata.table3 && tdata.table4){
    const t3=tdata.table3, t4=tdata.table4;
    tbl="<h2>试验对照（论文 Table 3 / Table 4）</h2>"+
      "<p>Table 3 主动：实测 ρa="+t3.meas_Ga+"；关联 "+fmt(t3.assoc_Ga,3)+" ("+fmt(t3.assoc_dev_pct,1)+"%)，非关联 "+fmt(t3.non_Ga,2)+" ("+fmt(t3.non_dev_pct,1)+"%)</p>"+
      "<table><tr><th>n</th><th>φp</th><th>θ</th><th>实测</th><th>关联</th><th>非关联</th></tr>"+
      t4.rows.map(x=>"<tr><td>"+x.n+"</td><td>"+x.phi_peak_deg+"</td><td>"+x.theta_deg+"</td><td>"+x.meas+"</td><td>"+fmt(x.assoc,2)+"</td><td>"+fmt(x.non,2)+"</td></tr>").join("")+
      "</table><p>Table 4 平均偏差：关联 "+fmt(t4.assoc_mean_dev_pct,1)+"%，非关联 "+fmt(t4.non_mean_dev_pct,1)+"%。</p>";
  }
  w.document.write("<meta charset=\"utf-8\"><h1>活门试验数值模拟计算报告</h1>"+
    "<p>生成时间："+new Date().toLocaleString()+"</p>"+
    "<p>工况："+(res.mode==="active"?"主动塌落":"被动顶起")+"　求解器："+res.solution_type+"</p>"+
    "<h2>输入参数</h2><pre>"+JSON.stringify(res.params,null,2)+"</pre>"+
    "<h2>结果</h2><pre>"+JSON.stringify(res,null,2)+"</pre>"+prov+tbl+
    "<h2>图件</h2>"+Object.keys(LAST.figures).map(k=>"<p><img width=\"640\" src=\"data:image/png;base64,"+LAST.figures[k]+"\"></p>").join(""));
  w.document.close();
}

// ===== P5：离心相似律（程序扩展）=====
async function runCentrifuge(){
  const out=document.getElementById("cf-out"); out.innerHTML="计算中…";
  let params; try{ params=read(); }
  catch(e){ out.innerHTML="<b style='color:#b00020'>"+e.message+"</b>"; return; }
  const N=parseFloat(document.getElementById("cf_N").value);
  const mode=document.getElementById("cf_mode").value;
  try{
    const r=await fetch("/api/centrifuge",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({params:params,N:N,mode:mode})});
    const d=await r.json(); const z=d.result;
    if(!z.ok){ out.innerHTML="<b style='color:#b00020'>"+(z.error||"计算失败")+"</b>"; return; }
    let html="<div class='banner warn'><b>身份：</b>"+z.identity+"；"+z.boundary+"</div>";
    html+="<b>原型 → 模型（N="+fmt(z.N,0)+"）</b><div class='kv'>"+
      "<span>洞半宽 l</span><span>"+fmt(z.prototype.l,3)+" → "+fmt(z.model.l,4)+" m</span>"+
      "<span>覆土 h</span><span>"+fmt(z.prototype.h,3)+" → "+fmt(z.model.h,4)+" m</span>"+
      "<span>应力 σ_c</span><span>"+fmt(z.prototype.sigma_c,2)+" → "+fmt(z.model.sigma_c,2)+" kPa（不变）</span>"+
      "<span>h/D 不变性</span><span>"+fmt(z.invariant.h_over_D_prototype,4)+" → "+
        fmt(z.invariant.h_over_D_model,4)+"（差 "+z.invariant.max_abs_diff.toExponential(1)+"）</span></div>";
    html+="<table><tr><th>物理量</th><th>模型 → 原型</th><th>说明</th></tr>"+
      z.similitude.map(s=>"<tr><td style='text-align:left'>"+s.quantity+
        "</td><td style='text-align:left'>"+s.model_to_prototype+
        "</td><td style='text-align:left'>"+s.note+"</td></tr>").join("")+"</table>";
    html+="<div style='margin-top:8px'><b>离心机文献锚点（只核验、不拟合）</b><table><tr><th>锚点</th><th>值</th><th>来源</th></tr>"+
      z.anchors.map(a=>"<tr><td style='text-align:left'>"+a.label+"</td><td>"+
        fmt(a.value,2)+" "+a.unit+"</td><td style='text-align:left'>"+a.source+"</td></tr>").join("")+"</table></div>";
    html+="<div class='note'>内核自检："+(d.selfcheck.all_pass?"全部通过":"有失败项")+"</div>";
    out.innerHTML=html;
  }catch(e){ out.innerHTML="<b style='color:#b00020'>相似律计算失败："+e.message+"</b>"; }
}
// ===== 三维圆形土洞轴对称分析（T7）=====
function axNum(id){ const v=parseFloat(document.getElementById(id).value); return isFinite(v)?v:0; }
function readAxisym(){
  return {a:axNum("ax_a"), h:axNum("ax_h"), gamma:axNum("ax_gamma"), q2:axNum("ax_q2"),
          sigma_c:axNum("ax_sigma_c"), sigma_t:axNum("ax_sigma_t"), A:axNum("ax_A"),
          B:axNum("ax_B"), Ktheta:axNum("ax_Ktheta"), xi:axNum("ax_xi"),
          mode:document.getElementById("ax_mode").value};
}
function axFmt(v){
  if(v===null||v===undefined) return "—";
  if(typeof v==="number") return (Math.abs(v)>=1000||Math.abs(v)<0.001)?v.toExponential(3):v.toFixed(4);
  if(Array.isArray(v)) return "数组("+v.length+")";
  if(typeof v==="object") return JSON.stringify(v);
  return String(v);
}
function axRows(obj, keys){
  return "<div class='kv'>"+keys.filter(k=>k in obj).map(k=>
    "<span>"+k+"</span><span>"+axFmt(obj[k])+"</span>").join("")+"</div>";
}
function drawAxisym(z){
  const svg=document.getElementById("axSvg");
  if(!svg || !z || !z.r || !z.f) return;
  const r=z.r, f=z.f; if(!r.length) return;
  const fmax=Math.max.apply(null,f)||1;
  const x0=70,x1=450,y0=260,y1=35;
  const pts=r.map((rv,i)=>{
    const x=x0+(rv-r[0])/(r[r.length-1]-r[0]||1)*(x1-x0);
    const y=y0-(f[i]/fmax)*(y0-y1);
    return x.toFixed(1)+","+y.toFixed(1);
  }).join(" ");
  svg.innerHTML="<polyline points='"+pts+"' fill='none' stroke='#2f6fb0' stroke-width='2'/>"+
    "<line x1='"+x0+"' y1='"+y0+"' x2='"+x1+"' y2='"+y0+"' stroke='#999'/>"+
    "<line x1='"+x0+"' y1='"+y0+"' x2='"+x0+"' y2='"+y1+"' stroke='#999'/>"+
    "<text x='"+(x0+4)+"' y='"+(y1+12)+"' font-size='11'>地表 f(r₂)=h</text>"+
    "<text x='"+(x1-70)+"' y='"+(y0-8)+"' font-size='11'>洞缘 f(a)=0</text>";
}
function axRender(kind,d){
  const out=document.getElementById("ax-out");
  const payload=(d.result && d.result.meta && d.result.result)?d.result:d;
  const z=payload.result||{}, b=payload.boundary||{};
  let html="<div class='banner "+(b.rigor&&b.rigor.indexOf("候选")>=0?"warn":"ok")+"'>"+
    "<b>严格性：</b>"+axFmt(b.rigor)+"　<b>来源：</b>"+axFmt(b.source)+"</div>";
  html+="<div class='note'>"+axFmt(b.applicability)+"<br>"+axFmt(b.note)+"</div>";
  if(kind==="profile") html+=axRows(z,["m","xi","xi_used","lambda_norm","h_cr_axis","eta","r2","modular_ratio"]);
  if(kind==="fields") html+=axRows(z,["C1","decoupling_lost"])+"<div class='note'>τ/ψ/σn 数组长度："+
    (z.tau_kPa||[]).length+"</div>";
  if(kind==="calibrate") html+=axRows(z,["eta_requested","eta_used","xi","Ktheta","m","lambda_at_calibration","xi_lower_bound"]);
  if(kind==="paths"){
    html+="<table><tr><th>路径</th><th>操作</th><th>λ 序列</th><th>极限</th></tr>";
    ["A","B","C"].forEach(k=>{const p=z[k]||{}; html+="<tr><td>"+k+"</td><td>"+p.operation+
      "</td><td>"+axFmt(p.lambdas)+"</td><td>"+p.limit+"</td></tr>";});
    html+="</table>";
  }
  if(kind==="thresholds") html+=axRows(z,["lambda_cr","h_cr_axis","h_cr_plane_l1","eta_lambda",
    "eta_vs_l1","h_sat","h_sat_over_D","saturation_ratio","saturation_ratio_derived"]);
  if(kind==="loads") html+=axRows(z,["m","u","v","u_minus_v","mirror_threshold","mirror_holds","q1_kPa","r2"]);
  if(kind==="general-b") html+=axRows(z,["r2","xi","C1","quasi_plane_coefficient","tail_residual","h_cr_candidate"]);
  if(kind==="map") html+=axRows(z,["exported","note"])+"<div class='note'>网格："+axFmt(z.grid)+"</div>";
  if(kind==="fem") html+=axRows(z,["q1_final_kPa","plastic_fraction"])+"<div class='note'>压力—位移步数："+
    (z.curve||[]).length+"</div>";
  if(kind==="fela") html+=axRows(z,["q1_lower_kPa","q1_upper_kPa","bracket_width_kPa",
    "weight_kN","anchor_Fc_ratio","socp_implemented"]);
  if(kind==="report") html+=axRows(z.profile||{},["lambda_norm","h_cr_axis","eta","r2"])+
    axRows(z.thresholds||{},["h_sat","h_sat_over_D","eta_lambda"])+
    axRows(z.loads||{},["u","v","q1_kPa"]);
  if(d.selfcheck) html+="<div class='note'>专项自检："+(d.selfcheck.all_pass?"全部通过":"有失败项")+"</div>";
  out.innerHTML=html;
  if(kind==="profile"||kind==="general-b"||kind==="loads") drawAxisym(z);
}
async function runAxisym(kind){
  const out=document.getElementById("ax-out"); out.innerHTML="计算中…";
  try{
    const r=await fetch("/api/axisym/"+kind,{method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({params:readAxisym()})});
    const d=await r.json();
    if(d.error){ out.innerHTML="<b style='color:#b00020'>"+d.error+"</b>"; return; }
    axRender(kind,d);
  }catch(e){ out.innerHTML="<b style='color:#b00020'>轴对称计算失败："+e.message+"</b>"; }
}
</script>
</body></html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt_, *args):
        sys.stderr.write("[web] " + (fmt_ % args) + "\n")

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            html = HTML.replace("__PRESETS__", json.dumps(PRESETS, ensure_ascii=False)) \
                       .replace("__DEFAULT__", json.dumps(DEFAULT_PARAMS, ensure_ascii=False))
            self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
        elif path == "/api/tables":
            self._send(200, json.dumps(reproduce_tables(), ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")
        elif path == "/api/health":
            self._send(200, b'{"ok":true}', "application/json")
        elif path == "/api/axisym":
            self._json(dict(
                modules=["profile", "fields", "calibrate", "paths", "thresholds",
                         "loads", "general-b", "map", "fem", "fela", "report"],
                selfcheck=dict(
                    core=selfcheck_axisym_core(), fields=selfcheck_axisym_fields(),
                    calib=selfcheck_axisym_calib(),
                    thresholds=selfcheck_axisym_thresholds(),
                    loads=selfcheck_axisym_loads(),
                    general_b=selfcheck_axisym_general_b(),
                    map=selfcheck_axisym_map(), fem=selfcheck_axisym_fem(),
                    fela=selfcheck_axisym_fela())))
        elif path == "/api/cases":
            # 案例索引只读，前端下拉用 GET 拉取（复算仍走 POST /api/case）
            self._json(dict(
                cases=[{k: c[k] for k in ("id", "name", "source", "scenario",
                                         "mode", "morphology", "judgement",
                                         "caution")}
                       for c in ENGINEERING_CASES],
                summary=case_summary(),
                selfcheck=selfcheck_cases()))
        elif path == "/api/bench2":
            self._json({"anchors": LITERATURE_ANCHORS,
                        "check": check_literature_anchors()})
        else:
            self._send(404, b"not found", "text/plain")

    def _json(self, obj):
        self._send(200, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ("/api/solve", "/api/l2", "/api/l3", "/api/gtt",
                        "/api/sat", "/api/mirror", "/api/anim", "/api/fem",
                        "/api/fem_anim", "/api/fela",
                        "/api/dem", "/api/dem_backend", "/api/cone",
                        "/api/cases", "/api/case", "/api/fit", "/api/centrifuge",
                        "/api/axisym/profile", "/api/axisym/fields",
                        "/api/axisym/calibrate", "/api/axisym/paths",
                        "/api/axisym/thresholds", "/api/axisym/loads",
                        "/api/axisym/general-b", "/api/axisym/map",
                        "/api/axisym/fem", "/api/axisym/fela",
                        "/api/axisym/report"):
            self._send(404, b"not found", "text/plain")
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(n).decode("utf-8"))
            if path == "/api/mirror":
                fdata = figure_data(payload["params"], "active")
                s = fdata["fig1_slip_surface"]
                res = self._mirror_check(s)
                fig = self._plot_mirror(s, payload["params"])
                self._json({"result": res, "fig": fig})
            elif path == "/api/sat":
                self._json({"result": saturation_anchor(payload["params"])})
            elif path == "/api/anim":
                params = payload["params"]
                passive = bool(payload.get("passive", False))
                rate = solve_rate(params, payload.get("phi_deg"))
                anim = build_animation(params, rate=rate,
                                       opts={"passive": passive,
                                             "n_frames": int(payload.get("n_frames", 48))})
                self._json({"result": anim})
            elif path == "/api/fela":
                p = dict(DEFAULT_PARAMS)
                p.update({k: float(v) for k, v in
                          payload.get("params", {}).items() if k in p})
                opts = dict(payload.get("opts", {}))
                r = solve_fela(p, opts)
                band = fela_figure_data(p, opts)
                self._json({"result": r, "band": band,
                            "fig": self._plot_fela(band, r)})
            elif path == "/api/dem":
                p = dict(DEFAULT_DEM_PARAMS)
                p.update({k: v for k, v in
                          payload.get("params", {}).items() if k in p})
                o = dict(payload.get("opts", {}))
                r = solve_dem(p, o)
                self._json({"result": r, "selfcheck": selfcheck_dem(),
                            "fig": self._plot_dem(r)})
            elif path == "/api/dem_backend":
                req = make_request(payload.get("params", {}),
                                   payload.get("opts", {}),
                                   backend=payload.get("backend", "local"))
                if payload.get("command"):
                    req["command"] = payload["command"]
                resp = run_backend(req)
                self._json({"response": resp, "selfcheck": selfcheck_backend()})
            elif path == "/api/cone":
                p = dict(DEFAULT_CONE_PARAMS)
                p.update({k: v for k, v in
                          payload.get("params", {}).items() if k in p})
                morphs = payload.get("morphs", ["funnel", "urn", "shaft"])
                results = [solve_cone(p, m) for m in morphs]
                cr = critical_depth(p, morphs[0]) if morphs else None
                self._json({"results": results, "critical_depth": cr,
                            "selfcheck": selfcheck_cone(),
                            "fig": self._plot_cone(results)})
            elif path == "/api/cases":
                # 案例索引（模板元信息 + 横向汇总），前端下拉用
                self._json(dict(
                    cases=[{k: c[k] for k in ("id", "name", "source", "scenario",
                                             "mode", "morphology", "judgement",
                                             "caution")}
                           for c in ENGINEERING_CASES],
                    summary=case_summary(),
                    selfcheck=selfcheck_cases()))
            elif path == "/api/case":
                cid = payload.get("id")
                if cid not in CASE_TEMPLATES:
                    self._json({"error": "未知案例 id：%r" % cid})
                    return
                r = evaluate_case(CASE_TEMPLATES[cid])
                self._json({"result": r, "fig": self._plot_case(r)})
            elif path == "/api/fit":
                # 材料参数拟合与准则互换（P2）：三通道
                kind = payload.get("kind", "direct_shear")
                if kind == "direct_shear":
                    sig, tau = payload.get("sigma"), payload.get("tau")
                    pairs = payload.get("pairs")
                    if sig is not None and tau is not None:
                        res = fit_direct_shear(sig, tau)
                    elif pairs:
                        res = fit_direct_shear(pairs)
                    else:
                        res = dict(ok=False, error="需要 sigma/tau 两列，或 pairs 数组")
                elif kind == "load_curve":
                    res = fit_load_curve(
                        payload.get("points", []),
                        mode=payload.get("mode", "active"),
                        params0=payload.get("params0"),
                        bounds=payload.get("bounds"))
                elif kind == "convert":
                    rng = payload.get("sigma_range", [10.0, 500.0])
                    res = convert_criterion(
                        payload.get("direction", ""),
                        payload.get("params", {}),
                        sigma_ref=float(payload.get("sigma_ref", 100.0)),
                        sigma_range=(float(rng[0]), float(rng[1])),
                        npts=int(payload.get("npts", 80)))
                else:
                    res = dict(ok=False, error="未知拟合类型：%r" % kind)
                self._json({"result": res,
                            "selfcheck": selfcheck_params_fit(),
                            "paper": PAPER_PUBLISHED,
                            "paper_data": PAPER_SHEAR_DATA,
                            "fig": self._plot_fit(res, kind)})
            elif path == "/api/centrifuge":
                r = centrifuge_case(payload.get("params", {}),
                                    float(payload.get("N", 100.0)),
                                    payload.get("mode", "active"))
                self._json({"result": r, "selfcheck": selfcheck_centrifuge()})
            elif path.startswith("/api/axisym/"):
                kind = path.rsplit("/", 1)[-1]
                pp = AxisymInput.from_dict(payload.get("params", {}))
                p = pp.as_dict()
                opts = dict(payload.get("opts", {}))
                sc = dict(core=selfcheck_axisym_core(),
                          fields=selfcheck_axisym_fields(),
                          calib=selfcheck_axisym_calib(),
                          thresholds=selfcheck_axisym_thresholds(),
                          loads=selfcheck_axisym_loads(),
                          general_b=selfcheck_axisym_general_b(),
                          map=selfcheck_axisym_map(),
                          fem=selfcheck_axisym_fem(),
                          fela=selfcheck_axisym_fela())
                if kind == "profile":
                    r = solve_axisym_b1(p, opts)
                elif kind == "fields":
                    r = solve_axisym_fields(p, opts)
                elif kind == "calibrate":
                    r = solve_calibration(p, opts)
                elif kind == "paths":
                    from axisym_calib import path_table
                    r = dict(meta=dict(solver="axisym_paths"),
                             result=path_table(m=1.0 - pp.Ktheta,
                                               xi_fixed=float(pp.xi)),
                             boundary=dict(rigor="条件严格",
                                           source="论文表 3",
                                           applicability="三条路径不可交换"),
                             provenance=ax_provenance(p))
                elif kind == "thresholds":
                    r = solve_thresholds(p, opts)
                elif kind == "loads":
                    r = solve_axisym_loads(p, opts)
                elif kind == "general-b":
                    r = solve_general_b(p, opts)
                elif kind == "map":
                    r = solve_axisym_map(p, opts)
                elif kind == "fem":
                    r = solve_axisym_fem(p, opts)
                elif kind == "fela":
                    r = solve_axisym_fela(p, opts)
                elif kind == "report":
                    parts = dict(profile=solve_axisym_b1(p, opts),
                                 thresholds=solve_thresholds(p, opts),
                                 loads=solve_axisym_loads(p, opts),
                                 calibration=solve_calibration(p, opts))
                    r = dict(meta=dict(solver="axisym_report",
                                       mode=pp.mode.value),
                             result={k: v["result"] for k, v in parts.items()},
                             boundary=dict(rigor="汇总：各分模块按自身标签",
                                           source="论文轴对称变分框架",
                                           note="候选/工程近似不得混用"),
                             provenance=parts["profile"]["provenance"])
                else:
                    raise ValueError("未知轴对称分析类型：%r" % kind)
                self._json({"result": r, "selfcheck": sc})
            elif path == "/api/fem_anim":
                p = payload["params"]
                fem_p = dict(DEFAULT_FEM_PARAMS)
                fem_p.update({k: v for k, v in
                              payload.get("fem_params", {}).items() if k in fem_p})
                fem_p["gamma"] = float(p.get("gamma", fem_p["gamma"]))
                fem_p["sigma_v0"] = float(p.get("q2", fem_p["sigma_v0"]))
                fem_p["l"] = float(p["l"])
                fem_p["h"] = float(p["h"])
                opts = dict(payload.get("opts", {}))
                opts.setdefault("nx", 8)
                opts.setdefault("ny", 6)
                opts.setdefault("n_steps", 8)
                r = solve_fem(fem_p, opts=opts)
                anim = build_fem_animation(r, payload.get("anim_opts"))
                self._json({"result": anim,
                            "curve": r["curve"],
                            "peak_q_kPa": r["peak_q_kPa"],
                            "converged": r["meta"]["converged"]})
            elif path == "/api/fem":
                p = payload["params"]
                fem_p = dict(DEFAULT_FEM_PARAMS)
                fem_p.update({k: v for k, v in
                              payload.get("fem_params", {}).items() if k in fem_p})
                fem_p["gamma"] = float(p.get("gamma", fem_p["gamma"]))
                fem_p["sigma_v0"] = float(p.get("q2", fem_p["sigma_v0"]))
                fem_p["l"] = float(p["l"])
                fem_p["h"] = float(p["h"])
                opts = dict(payload.get("opts", {}))
                opts.setdefault("nx", 12)
                opts.setdefault("ny", 9)
                opts.setdefault("n_steps", 12)
                r = solve_fem(fem_p, opts=opts)
                self._json({"result": r, "fig": self._plot_fem(r),
                            "selfcheck": selfcheck_dp()})
            elif path == "/api/solve":
                params, mode = payload["params"], payload.get("mode", "active")
                res = solve(params, mode)
                fdata = figure_data(params, mode)
                figures = render_all(fdata, res.Omega, res.psi0_deg)
                self._json({"result": res.to_dict(), "figures": figures,
                            "provenance": provenance(params, mode)})
            elif path == "/api/l2":
                params, mode = payload["params"], payload.get("mode", "active")
                r = solve_shooting(params, mode)
                fig = self._plot_l2(params, mode, r)
                self._json({"result": r, "fig": fig})
            elif path == "/api/l3":
                rate = solve_rate(payload["params"], payload.get("phi_deg"))
                fig = self._plot_l3(rate)
                self._json({"result": rate, "fig": fig})
            else:
                params = payload["params"]
                mode = payload.get("mode", "active")
                s0 = payload.get("sigma0")
                mech = mechanism_scan(params, mode)
                if s0 is None:
                    s0 = mech["sigma_bar"]
                s0 = float(s0)
                tan = tangent_params(s0, params["sigma_c"], params["A"],
                                     params["sigma_t"], params["B"])
                nodes = np.linspace(mech["sigma_min"], mech["sigma_max"], 65)
                br = dissipation_bracket(
                    np.linspace(mech["sigma_min"], mech["sigma_max"], 160),
                    params["sigma_c"], params["A"], params["sigma_t"], params["B"],
                    s0, nodes)
                res = dict(tangent=tan, table=table_13_2(),
                           table_check=check_table_13_2(),
                           bracket=dict(upper_residual=br["upper_residual"],
                                        lower_residual=br["lower_residual"],
                                        max_gap=br["max_gap"]),
                           mechanism=mech)
                fig = self._plot_gtt(params, s0, br, mech)
                self._json({"result": res, "fig": fig})
        except (ParamsError, KeyError, ValueError) as e:
            self._json({"error": str(e)})
        except Exception as e:  # noqa
            self._json({"error": "内部错误: %s" % e})

    @staticmethod
    def _plot_l2(params, mode, r):
        from collapse_kernel import slip_profile
        fig, ax = plt.subplots(figsize=(6.2, 4.5))
        ax.plot(r["x"], r["F"], "r-", lw=2.2, label="L2 shooting (RK4+bisection)")
        xc, Fc = slip_profile(params, mode)
        ax.plot(xc, Fc, "b--", lw=1.6, label="L1 closed form")
        ax.axhline(params["h"], color="k", lw=1); ax.axhline(0, color="k", lw=1)
        ax.plot([-params["l"], params["l"]], [0, 0], "r-", lw=3, alpha=0.5)
        ax.set_xlabel("x (m)"); ax.set_ylabel("z (m)")
        ax.set_title("L2 slip surface vs L1 closed form")
        ax.legend(fontsize=8); ax.grid(alpha=0.3)
        fig.tight_layout()
        return _fig_b64(fig)

    @staticmethod
    def _mirror_check(s):
        """主动滑面关于洞中线 x=l 镜像后，与被动滑面逐点比对。"""
        xa = np.asarray(s["active_x"], dtype=float)
        Fa = np.asarray(s["active_F"], dtype=float)
        xp = np.asarray(s["passive_x"], dtype=float)
        Fp = np.asarray(s["passive_F"], dtype=float)
        xm = 2.0 * s["l"] - xa[::-1]
        Fm = Fa[::-1]
        # 被动支 x 从 x2 递减到 l；np.interp 要求横坐标升序，必须先排序
        order = np.argsort(xp)
        xp_sorted, Fp_sorted = xp[order], Fp[order]
        common_lo = max(xm.min(), xp_sorted.min())
        common_hi = min(xm.max(), xp_sorted.max())
        xs = np.linspace(common_lo, common_hi, 200)
        Fm_i = np.interp(xs, xm, Fm)
        Fp_i = np.interp(xs, xp_sorted, Fp_sorted)
        maxerr = float(np.max(np.abs(Fm_i - Fp_i)))
        clipped = bool(xa.min() <= 1e-12)
        note = ("主动滑面关于 x=l 镜像后与被动滑面重合；"
                "残差来自 400 点网格线性插值，非求解分歧")
        if clipped:
            note += ("；注意：主动出露被裁剪到 x=0（几何边界，dx>l），"
                     "此时与被动支不严格镜像，属内核几何约定")
        return dict(l=s["l"], h=s["h"], clipped=clipped,
                    x2_active=float(xa.min()), x2_passive=float(xp.max()),
                    x2_sum=float(xa.min() + xp.max()), two_l=2.0 * s["l"],
                    max_mirror_error_m=maxerr,
                    # 闭式图仅 400 点网格，线性插值带来 O(dx^2) 误差（约 1e-5 m），
                    # 与 L2 曲线交叉校验同源，不是求解分歧。
                    mirror_ok=(maxerr < 1e-5 and not clipped),
                    note=note)

    @staticmethod
    def _plot_mirror(s, params):
        xa = np.asarray(s["active_x"], dtype=float)
        Fa = np.asarray(s["active_F"], dtype=float)
        xp = np.asarray(s["passive_x"], dtype=float)
        Fp = np.asarray(s["passive_F"], dtype=float)
        fig, ax = plt.subplots(figsize=(6.2, 4.6))
        ax.plot(xa, Fa, "b-", lw=2.0, label="active (collapse)")
        ax.plot(xp, Fp, "r-", lw=2.0, label="passive (uplift)")
        ax.plot(2.0 * s["l"] - xa[::-1], Fa[::-1], "k--", lw=1.3,
                label="active mirrored about x=l")
        ax.axvline(s["l"], color="k", ls=":", lw=1.2, label="cavity centre x=l")
        ax.axhline(s["h"], color="k", lw=1)
        ax.axhline(0, color="k", lw=1)
        ax.set_xlabel("x (m)"); ax.set_ylabel("z (m)")
        ax.set_title("Active / passive mirror check")
        ax.legend(fontsize=7); ax.grid(alpha=0.3)
        fig.tight_layout()
        return _fig_b64(fig)

    @staticmethod
    def _plot_gtt(params, s0, br, mech):
        sc, A, st, B = params["sigma_c"], params["A"], params["sigma_t"], params["B"]
        sg = np.asarray(br["sigma"], dtype=float)
        true = np.asarray(tau_envelope(sg, sc, A, st, B))
        up = np.asarray(br["tau_upper"])
        low = np.asarray(br["tau_lower"])
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4))
        ax1.plot(sg, true, "k-", lw=2.2, label="power envelope (13.9)")
        ax1.plot(sg, up, "r--", lw=1.6, label="GTT tangent (upper)")
        ax1.plot(sg, low, "b-.", lw=1.6, label="chord (lower)")
        ax1.plot(s0, float(tau_envelope(s0, sc, A, st, B)), "ro", ms=5)
        ax1.set_xlabel("sigma (kPa)"); ax1.set_ylabel("tau (kPa)")
        ax1.set_title("Strength envelope bracket"); ax1.legend(fontsize=7); ax1.grid(alpha=0.3)
        ax2.plot(mech["scan_sigma"], mech["scan_D_upper"], "b-", lw=1.8,
                 label="D_UB(sigma_0)")
        ax2.axvline(mech["sigma_bar"], color="k", ls=":", lw=1.4, label="sigma_bar")
        ax2.plot([mech["sigma0_opt"]], [mech["D_upper"]], "ro", ms=5,
                 label="optimum")
        ax2.axhline(mech["D_true"], color="g", ls="--", lw=1.4, label="D_true")
        ax2.set_xlabel("sigma_0 (kPa)"); ax2.set_ylabel("D (force/length)")
        ax2.set_title("Theorem 13.2: dissipation scan"); ax2.legend(fontsize=7)
        ax2.grid(alpha=0.3)
        fig.tight_layout()
        return _fig_b64(fig)

    @staticmethod
    def _plot_l3(rate):
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9, 4))
        ts = [x["t"] for x in rate["timeline"]]
        zs = [x["z"] for x in rate["timeline"]]
        ax1.plot(ts, zs, "b-", lw=2)
        ax1.set_xlabel("t (s)"); ax1.set_ylabel("chimney depth z (m)")
        ax1.set_title("Collapse timeline"); ax1.grid(alpha=0.3)
        labels = ["static", "takeover", "advance", "through", "funnel"]
        tt = [0, 0, rate["T"] * 0.5, rate["T"], rate["T"]]
        vv = [0, 0, rate["v"], rate["v"], 0]
        ax2.plot(tt, vv, "o-", lw=2)
        ax2.set_xticks(range(5)); ax2.set_xticklabels(labels, rotation=30, ha="right", fontsize=8)
        ax2.set_ylabel("v (m/s)"); ax2.set_title("Five stages"); ax2.grid(alpha=0.3)
        fig.tight_layout()
        return _fig_b64(fig)

    @staticmethod
    def _plot_fem(r):
        """二维 FEM 结果：偏应力 q 云图 + 塑性区 + 荷载—位移曲线。"""
        f = r["field"]
        x = np.asarray([c[0] for c in f["centers"]])
        y = np.asarray([c[1] for c in f["centers"]])
        q = np.asarray(f["q"], dtype=float)
        ep = np.asarray(f["epsp"], dtype=float)
        yld = np.asarray(f["yielded"], dtype=bool)
        fig, axes = plt.subplots(1, 3, figsize=(15, 4.2))
        try:
            cn = axes[0].tricontourf(x, y, q, levels=14, cmap="viridis")
            fig.colorbar(cn, ax=axes[0], label="q (kPa)")
        except Exception:
            sc = axes[0].scatter(x, y, c=q, cmap="viridis", s=24)
            fig.colorbar(sc, ax=axes[0], label="q (kPa)")
        axes[0].set_title("Deviatoric stress q")
        axes[0].set_xlabel("x (m)"); axes[0].set_ylabel("y (m)")
        # 塑性区：屈服单元红点，未屈服灰点
        axes[1].scatter(x[~yld], y[~yld], c="#9fb0c0", s=14, label="elastic")
        axes[1].scatter(x[yld], y[yld], c="#d94b3a", s=18, label="yielded")
        axes[1].set_title("Plastic zone (%.0f%%)" % (100 * f["plastic_frac"]))
        axes[1].set_xlabel("x (m)"); axes[1].set_ylabel("y (m)")
        axes[1].legend(fontsize=8, loc="upper right")
        dd = [c["door_down"] for c in r["curve"]]
        qq = [c["q_kPa"] for c in r["curve"]]
        axes[2].plot(dd, qq, "o-", color="#1f6fb5", lw=2, ms=4)
        axes[2].axhline(qq[0], color="#aaa", ls="--", lw=1)
        axes[2].set_title("Trapdoor pressure–displacement")
        axes[2].set_xlabel("door down (m)"); axes[2].set_ylabel("q (kPa)")
        axes[2].grid(alpha=0.3)
        fig.tight_layout()
        return _fig_b64(fig)

    @staticmethod
    def _plot_fela(band, result):
        """FELA 夹逼带：q 上下界随线性化段数 K 收窄，L1 闭式解作参考线。"""
        K = band["K"]
        lb, ub = band["q_LB"], band["q_UB"]
        exact = band["q_l1_closed_form"]
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))
        valid = [i for i, v in enumerate(lb) if v is not None and ub[i] is not None]
        kk = [K[i] for i in valid]
        lo = [lb[i] for i in valid]
        hi = [ub[i] for i in valid]
        ax1.fill_between(kk, lo, hi, color="#b9d6f2", alpha=0.7,
                         label="FELA bracket")
        ax1.plot(kk, lo, "o-", color="#1f6fb5", lw=1.6, ms=4, label="q_LB")
        ax1.plot(kk, hi, "s-", color="#d94b3a", lw=1.6, ms=4, label="q_UB")
        ax1.axhline(exact, color="#333", ls="--", lw=1.4,
                    label="L1 closed form = %.4f" % exact)
        ax1.set_xlabel("linearization segments K")
        ax1.set_ylabel("active support pressure q (kPa)")
        ax1.set_title("Upper / lower bound bracket")
        ax1.legend(fontsize=8, loc="upper right")
        ax1.grid(alpha=0.3)
        w = [band["width"][i] for i in valid]
        ax2.semilogy(kk, w, "o-", color="#7a4fb5", lw=1.8, ms=5)
        ax2.set_xlabel("linearization segments K")
        ax2.set_ylabel("bracket width (kPa)")
        ax2.set_title("Bracket narrows monotonically")
        ax2.grid(alpha=0.3, which="both")
        fig.tight_layout()
        return _fig_b64(fig)

    @staticmethod
    def _plot_dem(r):
        """DEM 颗粒流四阶段：初态/开闸/漏斗成形/末态，按速度着色。"""
        frames = r["frames"]
        picks = [0, len(frames) // 3, 2 * len(frames) // 3, len(frames) - 1]
        fig, axes = plt.subplots(1, 4, figsize=(15, 3.6))
        for ax, idx in zip(axes, picks):
            f = frames[idx]
            pts = np.asarray(f["particles"])
            spd = np.sqrt(pts[:, 2] ** 2 + pts[:, 3] ** 2)
            sc = ax.scatter(pts[:, 0], pts[:, 1], c=spd, cmap="YlOrRd",
                            s=12, vmin=0.0, vmax=4.0)
            dw = r["meta"]["door_w"]
            x0, x1 = 0.5 * (r["meta"]["domain_w"] - dw), 0.5 * (r["meta"]["domain_w"] + dw)
            ax.plot([x0, x1], [0, 0], color="black", lw=1.5,
                    ls="--" if f["door_open"] else "-")
            ax.set_xlim(0.0, r["meta"]["domain_w"])
            ax.set_ylim(-0.04, r["meta"]["domain_h"] + 0.02)
            ax.set_aspect("equal")
            ax.set_title("t=%.2fs %s\nKE=%.0f J" %
                         (f["t"], "OPEN" if f["door_open"] else "CLOSED", f["kinetic_J"]),
                         fontsize=8)
            ax.set_xlabel("x (m)", fontsize=8)
            ax.set_ylabel("y (m)", fontsize=8)
            ax.tick_params(labelsize=7)
        fig.colorbar(sc, ax=axes.tolist(), label="speed (m/s)", shrink=0.6)
        fig.suptitle("2D DEM particle flow (Cundall-Strack contacts)", fontsize=10)
        fig.subplots_adjust(left=0.04, right=0.90, top=0.84, bottom=0.14, wspace=0.22)
        return _fig_b64(fig)

    @staticmethod
    def _plot_cone(results):
        """三维三形态剖面对照 + 支护压力柱状图。"""
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))
        colors = {"funnel": "#1f6fb5", "urn": "#7a4fb5", "shaft": "#2e8b57"}
        for res in results:
            m = res["meta"]["morph"]
            prof = res["profile"]
            ax1.plot(prof["r"], prof["z"], color=colors.get(m, "#333"), lw=2, label=m)
        ax1.set_xlabel("cavity radius r (m)")
        ax1.set_ylabel("height z (m)")
        ax1.set_title("Axisymmetric slip surfaces")
        ax1.legend(fontsize=8)
        ax1.grid(alpha=0.3)
        names = [res["meta"]["morph"] for res in results]
        vals = [res["result"]["support_pressure_kPa"] for res in results]
        bars = ax2.bar(names, vals, color=[colors.get(n, "#999") for n in names])
        for b, v in zip(bars, vals):
            ax2.text(b.get_x() + b.get_width() / 2, v, "%.2f" % v,
                     ha="center", va="bottom", fontsize=8)
        ax2.set_ylabel("support pressure q (kPa)")
        ax2.set_title("3D limit equilibrium (order-of-magnitude)")
        ax2.grid(alpha=0.3, axis="y")
        fig.tight_layout()
        return _fig_b64(fig)

    @staticmethod
    def _plot_case(r):
        """工程案例：复算值 vs 专著原书值 对照条形图。"""
        comp = dict(r["comparison"])
        for v in r.get("variants", []):
            for k, c in v["comparison"].items():
                comp[v["label"] + "/" + k] = c
        if not comp:
            fig, ax = plt.subplots(figsize=(7, 3))
            ax.text(0.5, 0.5, "no numeric comparison", ha="center")
            return _fig_b64(fig)
        keys = list(comp.keys())
        book = [comp[k]["book"] for k in keys]
        calc = [comp[k]["computed"] for k in keys]
        x = np.arange(len(keys))
        fig, ax = plt.subplots(figsize=(max(9, len(keys) * 1.1), 4))
        ax.bar(x - 0.19, book, 0.38, label="book (monograph ch.19)", color="#9fb6cd")
        ax.bar(x + 0.19, calc, 0.38, label="recomputed", color="#1f6fb5")
        ax.set_xticks(x)
        ax.set_xticklabels(keys, rotation=35, ha="right", fontsize=8)
        ax.set_ylabel("value")
        ax.set_title("Engineering case: recomputed vs monograph values")
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3, axis="y")
        fig.tight_layout()
        return _fig_b64(fig)

    @staticmethod
    def _plot_fit(res, kind):
        """材料参数拟合图：直剪包线散点+拟合，或荷载曲线观测+反演。"""
        if not res.get("ok") or not res.get("data"):
            return None
        data = res["data"]
        fig, ax = plt.subplots(figsize=(6.4, 4.2))
        if kind == "direct_shear":
            xs = [d["sigma"] for d in data]
            ys = [d["tau"] for d in data]
            pf = [d["fitted"] for d in data]
            ax.scatter(xs, ys, color="#1f6fb5", s=34, zorder=3, label="measured τ")
            order = np.argsort(xs)
            ax.plot(np.asarray(xs)[order], np.asarray(pf)[order],
                    color="#b36b00", lw=1.8, label="power-HB fitted")
            ax.set_xlabel("σ (kPa)")
            ax.set_ylabel("τ (kPa)")
            ax.set_title("Direct shear: power-HB fit (paper §5)")
        elif kind == "load_curve":
            xs = [d["h"] for d in data]
            ys = [d["observed"] for d in data]
            pf = [d["fitted"] for d in data]
            ax.scatter(xs, ys, color="#1f6fb5", s=34, zorder=3, label="observed q1")
            order = np.argsort(xs)
            ax.plot(np.asarray(xs)[order], np.asarray(pf)[order],
                    color="#b36b00", lw=1.8, label="inverted fit")
            ax.set_xlabel("h (m)")
            ax.set_ylabel("q1 (kPa)")
            ax.set_title("Load curve inversion (extension)")
        else:
            plt.close(fig)
            return None
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3)
        fig.tight_layout()
        return _fig_b64(fig)


def _bind_server():
    """端口被上次残留的实例占用时，自动顺延到下一个可用端口。

    以前直接绑定固定 8765，一旦上次窗口没关干净就抛
    OSError: [Errno 98] Address already in use，脚本窗口一闪而过，
    用户看到的就是「启动不了」。现在最多顺延 20 个端口，并在控制台
    明确打印实际地址，浏览器也打开实际地址。
    """
    last_error = None
    for port in range(PORT, PORT + 20):
        try:
            return ThreadingHTTPServer(("127.0.0.1", port), Handler), port
        except OSError as e:
            last_error = e
            print("端口 %d 已被占用，尝试 %d ..." % (port, port + 1), flush=True)
    raise RuntimeError(
        "端口 %d–%d 全部不可用，请关闭已打开的程序窗口后重试。\n原始错误: %s"
        % (PORT, PORT + 19, last_error)
    )


def main():
    try:
        srv, actual_port = _bind_server()
    except RuntimeError as e:
        print("=" * 60, flush=True)
        print("启动失败：%s" % e, flush=True)
        print("=" * 60, flush=True)
        raise
    url = "http://127.0.0.1:%d" % actual_port
    # flush=True 必要：PyInstaller 冻结程序里 stdout 为块缓冲，
    # 不强制刷新时用户在终端看不到实际端口（端口顺延时尤其致命）。
    print("=" * 60, flush=True)
    print(" 浅埋土洞活门试验数值模拟程序 已启动", flush=True)
    print(" 浏览器地址: " + url, flush=True)
    if actual_port != PORT:
        print(" 注意：默认端口 %d 被占用，已自动改用 %d" % (PORT, actual_port), flush=True)
    print(" 关闭程序: 在本窗口按 Ctrl+C", flush=True)
    print("=" * 60, flush=True)
    if os.environ.get("TRAPDOOR_NO_BROWSER") != "1":
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已关闭。")
        srv.shutdown()


if __name__ == "__main__":
    main()
