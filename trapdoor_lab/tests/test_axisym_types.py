# -*- coding: utf-8 -*-
"""轴对称数据契约测试。"""
import unittest

from axisym_types import (AxisymInput, DomainError, Mode, Rigor,
                          check_axisym_params, make_result, provenance)


class TestAxisymTypes(unittest.TestCase):
    def test_defaults_valid(self):
        p = AxisymInput.from_dict(None)
        self.assertEqual(check_axisym_params(p), [])
        self.assertEqual(p.mode, Mode.ACTIVE)

    def test_ktheta_one_rejected(self):
        p = AxisymInput.from_dict({"Ktheta": 1.0})
        with self.assertRaises(DomainError):
            check_axisym_params(p)

    def test_passive_xi_domain(self):
        p = AxisymInput.from_dict({"xi": 0.7, "mode": "passive"})
        with self.assertRaises(DomainError):
            check_axisym_params(p)
        p = AxisymInput.from_dict({"xi": 1.2, "mode": "passive"})
        self.assertEqual(check_axisym_params(p), [])

    def test_result_shape(self):
        r = make_result({"case": "t"}, {"value": 1.0},
                        {"rigor": Rigor.CONDITIONAL.value})
        self.assertEqual(set(r.keys()), {"meta", "result", "boundary", "provenance"})
        self.assertIn("git_commit", r["provenance"])

    def test_provenance_redacts_nothing_but_has_hash(self):
        p = provenance({"a": 2.5})
        self.assertEqual(p["params_snapshot"]["a"], 2.5)
        self.assertEqual(len(p["files"][0]["sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
