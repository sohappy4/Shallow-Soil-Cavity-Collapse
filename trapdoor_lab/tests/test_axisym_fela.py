# -*- coding: utf-8 -*-
"""轴对称 FELA 原型测试。"""
import unittest

from axisym_fela import selfcheck_axisym_fela, solve_axisym_fela
from axisym_types import AxisymInput


class TestAxisymFela(unittest.TestCase):
    def test_bracket(self):
        p = AxisymInput.from_dict(dict(B=1.0, Ktheta=0.7, xi=0.7))
        r = solve_axisym_fela(p.as_dict(), dict(n=20))
        z = r["result"]
        self.assertLessEqual(z["q1_lower_kPa"], z["q1_upper_kPa"])
        self.assertGreater(z["bracket_width_kPa"], 0.0)
        self.assertFalse(z["socp_implemented"])

    def test_passive_rejected(self):
        p = AxisymInput.from_dict(dict(xi=1.2, mode="passive"))
        with self.assertRaises(Exception):
            solve_axisym_fela(p.as_dict())

    def test_selfcheck(self):
        self.assertTrue(selfcheck_axisym_fela()["all_pass"])


if __name__ == "__main__":
    unittest.main()
