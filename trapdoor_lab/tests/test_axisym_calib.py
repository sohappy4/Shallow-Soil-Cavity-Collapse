# -*- coding: utf-8 -*-
"""联合标定与门槛模块测试。"""
import unittest

from axisym_calib import (calibrate_from_published, path_table,
                          selfcheck_axisym_calib, solve_calibration)
from axisym_thresholds import solve_thresholds, selfcheck_axisym_thresholds
from axisym_types import AxisymInput


class TestAxisymCalib(unittest.TestCase):
    def test_published_band(self):
        for xi, k in ((0.6, 0.672), (0.7, 0.782), (0.8, 0.860)):
            self.assertAlmostEqual(calibrate_from_published(1.652, xi)["Ktheta"],
                                   k, places=9)

    def test_path_order(self):
        t = path_table()
        self.assertGreater(t["A"]["lambdas"][-1], t["B"]["lambdas"][-1])
        self.assertLess(abs(t["C"]["lambdas"][-1] - 1.4142), 0.03)

    def test_calibration_payload(self):
        p = AxisymInput.from_dict(dict(xi=0.7))
        r = solve_calibration(p.as_dict())
        self.assertAlmostEqual(r["result"]["Ktheta"], 0.782, places=9)
        self.assertEqual(r["boundary"]["rigor"], "条件严格")

    def test_selfchecks(self):
        self.assertTrue(selfcheck_axisym_calib()["all_pass"])
        self.assertTrue(selfcheck_axisym_thresholds()["all_pass"])


class TestAxisymThresholds(unittest.TestCase):
    def test_hsat_and_eta(self):
        p = AxisymInput.from_dict(dict(B=1.0, Ktheta=0.8, xi=0.7))
        r = solve_thresholds(p.as_dict())["result"]
        self.assertAlmostEqual(r["h_sat_over_D"], 5.0, places=8)
        self.assertGreater(r["h_cr_axis"], 0)
        self.assertIn("不是本模块的 h_cr 修正系数", r["note_eta_1652"])


if __name__ == "__main__":
    unittest.main()
