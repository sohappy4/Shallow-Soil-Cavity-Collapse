# -*- coding: utf-8 -*-
"""B=1 轴对称变分内核测试。"""
import unittest

import numpy as np

from axisym_core import (lambda_axis, solve_xi_from_lambda,
                         solve_axisym_b1, selfcheck_axisym_core)
from axisym_types import AxisymInput


class TestAxisymCore(unittest.TestCase):
    def test_lambda_path_limits(self):
        self.assertGreater(lambda_axis(0.8, 0.003), lambda_axis(0.8, 0.01))
        self.assertLess(lambda_axis(0.999, 0.3), lambda_axis(0.9, 0.3))
        joint = lambda_axis(1.0 - 0.01, 0.01)
        self.assertAlmostEqual(joint, np.sqrt(2.0), delta=0.06)

    def test_xi_roundtrip(self):
        m = 0.3
        for xi in (0.6, 0.7, 0.8):
            lam = lambda_axis(xi, m)
            self.assertAlmostEqual(solve_xi_from_lambda(lam, m), xi, places=8)

    def test_profile_boundaries(self):
        m = 0.3
        xi = 0.7
        a = 2.5
        h = a * lambda_axis(xi, m)
        p = AxisymInput.from_dict(dict(a=a, h=h, xi=xi, Ktheta=1.0 - m, B=1.0))
        r = solve_axisym_b1(p.as_dict(), dict(npts=80))
        f = np.asarray(r["result"]["f"])
        rr = np.asarray(r["result"]["r"])
        self.assertAlmostEqual(float(f[0]), h, places=6)
        self.assertAlmostEqual(float(f[-1]), 0.0, places=9)
        self.assertTrue(np.all(np.asarray(r["result"]["df"]) < 0))

    def test_selfcheck(self):
        s = selfcheck_axisym_core()
        self.assertTrue(s["all_pass"], s)


if __name__ == "__main__":
    unittest.main()
