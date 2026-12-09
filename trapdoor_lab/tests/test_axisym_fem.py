# -*- coding: utf-8 -*-
"""轴对称 FEM 原型测试。"""
import unittest

import numpy as np

from axisym_fem import selfcheck_axisym_fem, solve_axisym_fem
from axisym_types import AxisymInput


class TestAxisymFem(unittest.TestCase):
    def test_payload(self):
        p = AxisymInput.from_dict(dict(B=1.0, Ktheta=0.7, xi=0.7))
        r = solve_axisym_fem(p.as_dict(), dict(nr=10, nz=12, n_steps=8))
        z = r["result"]
        self.assertEqual(set(r.keys()), {"meta", "result", "boundary", "provenance"})
        self.assertEqual(len(z["curve"]), 9)
        self.assertTrue(np.isfinite(z["q1_final_kPa"]))

    def test_monotonic(self):
        p = AxisymInput.from_dict(dict(B=1.0, Ktheta=0.7, xi=0.7))
        z = solve_axisym_fem(p.as_dict(), dict(nr=8, nz=10, n_steps=6))["result"]
        qs = [c["q1_kPa"] for c in z["curve"]]
        self.assertLess(qs[-1], qs[0])

    def test_selfcheck(self):
        self.assertTrue(selfcheck_axisym_fem()["all_pass"])


if __name__ == "__main__":
    unittest.main()
