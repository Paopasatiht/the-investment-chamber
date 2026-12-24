import json
import unittest

from investment_chamber.schemas.contracts import DecisionIn, RiskOut
from investment_chamber.workflows.debate import run, validate


class Tests(unittest.TestCase):
    def setUp(self):
        self.log = run("Q2", True)

    def test_check(self):
        self.assertEqual(len(self.log), 10)
        self.assertEqual(self.log[7]["output"]["ex_h20_vs_estimate_pct"], 2.97)
        self.assertNotIn("eps_non_gaap_ex_H20_after_tax", self.log[3]["input"]["facts"])

    def test_agree(self):
        self.assertEqual(len(run("Q2", False)), 8)

    def test_no_future(self):
        self.assertNotIn("Q3", json.dumps(self.log))
        with self.assertRaises(ValueError):
            run("Q2", True, "future")

    def test_bad_ref(self):
        with self.assertRaises(ValueError):
            validate(json.dumps(self.log[6]["output"]), RiskOut, ["revenue"])

    def test_no_reply(self):
        with self.assertRaises(ValueError):
            DecisionIn.model_validate(dict(self.log[-1]["input"], reply=None))

    def test_no_question(self):
        with self.assertRaises(ValueError):
            RiskOut.model_validate(dict(self.log[6]["output"], question=None))

    def test_next(self):
        out = run("Q3", False, "ตรวจรายการพิเศษ")
        self.assertIn("H20_net_effect_disclosure", out[-1]["output"]["evidence"])
        self.assertIsNone(out[-1]["input"]["quant"]["ex_h20_vs_estimate_pct"])
