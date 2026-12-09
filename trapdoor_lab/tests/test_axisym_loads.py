# -*- coding: utf-8 -*-
"""非镜像荷载模块测试。"""
import unittest

import numpy as np

from axisym_core import lambda_axis
from axisym_loads import (mirror_threshold, pressure_ratios,
                          selfcheck_axisym_loads, solve_axisym_loads,
                          solve_u, solve_v)
from axisym_types import AxisymInput


class TestAxisymLoads(unittest.TestCase):
    def test_u_v_equations(self):
        m, lam = 0.3, lambda_axis(0.7, 0.3)
        u, v = solve_u(lam, m), solve_v(lam, m)
        lhs_u = u * (2.0 - u) / (1.0 - u) ** (2.0 * m)
        lhs_v = v * (2.0 + v) / (1.0 + v) ** (2.0 * m)
        self.assertAlmostEqual(lhs_u, lhs_v, places=8)
        self.assertNotAlmostEqual(u, v, places=3)

    def test_pressure_ratio_identity(self):
        pr = pressure_ratios(AxisymInput.from_dict(dict(xi=0.7, q2=0.0)))
        self.assertAlmostEqual(pr["rho_diff"], 1.0, places=9)

    def test_active_load_payload(self):
        p = AxisymInput.from_dict(dict(B=1.0, Ktheta=0.7, xi=0.7))
        r = solve_axisym_loads(p.as_dict(), dict(npts=80))
        self.assertTrue(np.isfinite(r["result"]["q1_kPa"]))
        self.assertEqual(r["boundary"]["rigor"], "条件严格")

    def test_mirror_threshold(self):
        self.assertTrue(0.0 < mirror_threshold(0.3) < 1.0)

    def test_selfcheck(self):
        self.assertTrue(selfcheck_axisym_loads()["all_pass"])


if __name__ == "__main__":
    unittest.main()
