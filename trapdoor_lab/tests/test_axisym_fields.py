# -*- coding: utf-8 -*-
"""轴对称场函数测试。"""
import unittest

import numpy as np

from axisym_fields import (dilatancy_angle, memory_C1, normal_stress,
                           selfcheck_axisym_fields, shear_stress,
                           solve_axisym_fields)
from axisym_types import AxisymInput


class TestAxisymFields(unittest.TestCase):
    def test_shear_and_dilatancy(self):
        p = AxisymInput.from_dict(dict(B=1.0, Ktheta=0.7, xi=0.7))
        fp = -np.array([0.5, 1.0, 2.0])
        tau = shear_stress(p, fp)
        psi = dilatancy_angle(p, fp, degrees=True)
        self.assertTrue(np.all(tau > 0))
        self.assertTrue(np.all((psi > 0) & (psi < 90)))
        self.assertAlmostEqual(float(psi[1]), 45.0, places=6)

    def test_memory_and_decoupling(self):
        p = AxisymInput.from_dict(dict(B=0.5, Ktheta=0.7, xi=0.7))
        C1 = memory_C1(p)
        self.assertTrue(np.isfinite(C1))
        sig = normal_stress(p, np.array([2.0, 3.0]), C1)
        self.assertTrue(np.all(np.isfinite(sig)))

    def test_field_payload(self):
        p = AxisymInput.from_dict(dict(B=1.0, Ktheta=0.7, xi=0.7))
        r = solve_axisym_fields(p.as_dict(), dict(npts=60))
        self.assertEqual(set(r.keys()), {"meta", "result", "boundary", "provenance"})
        self.assertEqual(len(r["result"]["tau_kPa"]), 60)
        self.assertTrue(r["result"]["decoupling_lost"])

    def test_selfcheck(self):
        s = selfcheck_axisym_fields()
        self.assertTrue(s["all_pass"], s)


if __name__ == "__main__":
    unittest.main()
