# -*- coding: utf-8 -*-
"""一般 B 数值场与骨架图版测试。"""
import unittest

import numpy as np

from axisym_general_b import (selfcheck_axisym_general_b,
                              solve_general_b, quasi_plane_coefficient)
from axisym_map import selfcheck_axisym_map, solve_axisym_map
from axisym_types import AxisymInput


class TestAxisymGeneralB(unittest.TestCase):
    def test_general_b_solution(self):
        p = AxisymInput.from_dict(dict(B=0.5, Ktheta=0.7, xi=0.7, h=3.6))
        r = solve_general_b(p.as_dict(), dict(npts=100))
        z = r["result"]
        self.assertTrue(0.0 < z["r2"] < p.a)
        self.assertLess(abs(z["tail_residual"]), 1e-5)
        self.assertTrue(np.all(np.asarray(z["df"]) < 0))

    def test_quasi_plane_coefficient(self):
        p = AxisymInput.from_dict(dict(B=0.5, Ktheta=0.7, xi=0.7))
        c = quasi_plane_coefficient(p, 1000.0, 1.0)
        self.assertGreater(c, 0.8)
        self.assertLess(c, 1.2)

    def test_map_mask(self):
        r1 = solve_axisym_map(dict(B=1.0), dict(omega=[1.0], ktheta=[0.7], xi=0.7))
        r2 = solve_axisym_map(dict(B=0.5), dict(omega=[1.0], ktheta=[0.7], xi=0.7))
        self.assertTrue(r1["result"]["exported"])
        self.assertFalse(r2["result"]["exported"])

    def test_selfchecks(self):
        self.assertTrue(selfcheck_axisym_general_b()["all_pass"])
        self.assertTrue(selfcheck_axisym_map()["all_pass"])


if __name__ == "__main__":
    unittest.main()
