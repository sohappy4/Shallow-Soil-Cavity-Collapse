# -*- coding: utf-8 -*-
"""方案 P2：材料参数拟合与准则互换回归测试。

覆盖：论文表 1 复算（c′/φ′/A′/B′）、对数域校验闸、四方向准则互换的
精确退化/扩展标注、荷载曲线反演可运行性，以及 /api/fit 端到端返回结构。
"""
import json
import math
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from app import Handler
from params_fit import (fit_direct_shear, fit_load_curve, convert_criterion,
                        selfcheck_params_fit, PAPER_SHEAR_DATA, PAPER_PUBLISHED)


class TestQuietHandler(Handler):
    def log_message(self, fmt_, *args):
        pass


class TestDirectShearFit(unittest.TestCase):
    def test_paper_recomputation(self):
        r = fit_direct_shear(PAPER_SHEAR_DATA)
        self.assertTrue(r["ok"])
        self.assertAlmostEqual(r["c_kPa"], 75.32, delta=0.05)
        self.assertAlmostEqual(r["phi_deg"], 26.99, delta=0.05)
        self.assertAlmostEqual(r["A"], 0.6338, delta=0.01)
        self.assertAlmostEqual(r["B"], 0.8066, delta=0.01)
        self.assertEqual(r["n_valid"], 8)
        self.assertGreater(r["r2"], 0.9)

    def test_published_values_within_2pct(self):
        r = fit_direct_shear(PAPER_SHEAR_DATA)
        self.assertLess(abs(r["A"] - PAPER_PUBLISHED["A"]) / PAPER_PUBLISHED["A"], 0.02)
        self.assertLess(abs(r["B"] - PAPER_PUBLISHED["B"]) / PAPER_PUBLISHED["B"], 0.02)
        # 正文 σ_tm/σ_cm 与复算有约 1.6% 差，程序同时给出，不静默改写
        self.assertAlmostEqual(r["sigma_tm_kPa"], 92.32, delta=0.5)
        self.assertAlmostEqual(r["sigma_cm_kPa"], 245.80, delta=0.5)

    def test_log_guard_drops_nonpositive_tau(self):
        r = fit_direct_shear([(50.0, 0.0), (100.0, -3.0), (150.0, 152.4),
                              (200.0, 153.6), (250.0, 203.8)])
        self.assertEqual(r["n_valid"], 3)
        self.assertEqual(r["n_total"], 5)
        self.assertGreaterEqual(len(r["notes"]), 2)

    def test_too_few_points_rejected(self):
        r = fit_direct_shear([(50.0, 100.0), (100.0, 138.0)])
        self.assertFalse(r["ok"])
        self.assertIn("有效数据点不足", r["error"])

    def test_two_array_call(self):
        sig = [p[0] for p in PAPER_SHEAR_DATA]
        tau = [p[1] for p in PAPER_SHEAR_DATA]
        r = fit_direct_shear(sig, tau)
        self.assertTrue(r["ok"])
        self.assertAlmostEqual(r["A"], 0.6338, delta=0.01)


class TestCriterionConversion(unittest.TestCase):
    def test_mc_to_power_is_exact_b1(self):
        r = convert_criterion("mc_to_power", dict(c=75.33, phi_deg=27.0))
        self.assertTrue(r["ok"])
        self.assertAlmostEqual(r["result"]["B"], 1.0)
        self.assertIn("论文", r["identity"])
        self.assertAlmostEqual(r["result"]["A"], math.tan(math.radians(27.0)), delta=1e-12)

    def test_power_to_mc_b1_recovers_phi(self):
        A = math.tan(math.radians(27.0))
        r = convert_criterion("power_to_mc", dict(A=A, B=1.0,
                                                  sigma_c=241.94, sigma_t=75.33 / A))
        self.assertTrue(r["ok"])
        self.assertAlmostEqual(r["result"]["phi_deg"], 27.0, delta=0.01)
        self.assertIn("论文", r["identity"])

    def test_power_to_mc_general_is_approx(self):
        r = convert_criterion("power_to_mc", dict(A=0.63, B=0.81,
                                                  sigma_c=245.8, sigma_t=92.3))
        self.assertTrue(r["ok"])
        self.assertIn("近似", r["identity"])
        self.assertIn("参考围压", r["boundary"])

    def test_standard_to_power_is_extension(self):
        r = convert_criterion("standard_to_power", dict(sigma_ci=500.0, mb=1.0, s=0.1, a=0.5))
        self.assertTrue(r["ok"])
        self.assertIn("扩展", r["identity"])
        self.assertGreater(r["result"]["B"], 0.0)
        self.assertLessEqual(r["result"]["B"], 1.2)

    def test_power_to_standard_is_underdetermined(self):
        r = convert_criterion("power_to_standard", dict(A=0.6, B=0.5,
                                                        sigma_c=500.0, sigma_t=50.0))
        self.assertTrue(r["ok"])
        self.assertIn("扩展", r["identity"])
        self.assertGreater(r["result"]["sigma_ci"], 0.0)

    def test_unknown_direction(self):
        r = convert_criterion("bogus", {})
        self.assertFalse(r["ok"])
        self.assertIn("未知转换方向", r["error"])


class TestLoadCurveFit(unittest.TestCase):
    def test_selfconsistency_from_model(self):
        # 由模型正演 5 点，再反演，应回到接近原参数（检验优化链路可运行）
        from collapse_kernel import solve, DEFAULT_PARAMS
        p = dict(DEFAULT_PARAMS)
        pts = []
        for h in (1.0, 2.0, 3.0, 4.0, 5.0):
            q = float(solve(dict(p, h=h), "active").q1a)
            pts.append(dict(h=h, q1=q))
        r = fit_load_curve(pts, mode="active", params0=dict(sigma_c=p["sigma_c"],
                           A=p["A"], B=p["B"], sigma_t=p["sigma_t"]))
        self.assertTrue(r["ok"])
        self.assertGreater(r["r2"], 0.8)
        self.assertIn("identifiability", r)

    def test_empty_rejected(self):
        self.assertFalse(fit_load_curve([])["ok"])


class TestSelfCheck(unittest.TestCase):
    def test_all_pass(self):
        r = selfcheck_params_fit()
        self.assertTrue(r["all_pass"], str(r))


class TestFitAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), TestQuietHandler)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.thread.join(timeout=3)

    def _post(self, obj):
        req = urllib.request.Request(
            "http://127.0.0.1:%d/api/fit" % self.port,
            data=json.dumps(obj).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def test_direct_shear_endpoint(self):
        d = self._post({"kind": "direct_shear", "pairs": [
            {"sigma": x, "tau": y} for x, y in PAPER_SHEAR_DATA]})
        self.assertTrue(d["result"]["ok"])
        self.assertAlmostEqual(d["result"]["A"], 0.6338, delta=0.01)
        self.assertTrue(d["selfcheck"]["all_pass"])
        self.assertIsInstance(d["fig"], str)
        self.assertIn("paper", d)

    def test_convert_endpoint(self):
        d = self._post({"kind": "convert", "direction": "mc_to_power",
                        "params": {"c": 75.33, "phi_deg": 27.0}})
        self.assertTrue(d["result"]["ok"])
        self.assertAlmostEqual(d["result"]["result"]["B"], 1.0)

    def test_unknown_kind_returns_error(self):
        d = self._post({"kind": "bogus"})
        self.assertFalse(d["result"]["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
