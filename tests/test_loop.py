import sqlite3
import unittest
from unittest.mock import patch

from investment_chamber.workflows import reflection as r


class Tests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        r.init(self.db)
        self.addCleanup(self.db.close)

    def test_no_future(self):
        with patch.object(r, "source", wraps=r.source) as read:
            r.lock(self.db)
            read.assert_called_once_with("Q2")

    def test_sequence(self):
        for f in [r.compare, r.reflect, r.plan]:
            with self.assertRaises(ValueError):
                f(self.db)

    def test_lock(self):
        r.lock(self.db)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE forecasts SET confidence=1")
        with self.assertRaises(sqlite3.IntegrityError):
            r.lock(self.db)

    def test_thresholds(self):
        self.assertEqual(r.evaluate("gt", [72], 72)[0], "miss")
        self.assertEqual(r.evaluate("interval", [1, 2], 2)[0], "hit")
        self.assertEqual(r.evaluate("eq", "insignificant", None)[0], "pending")

    def test_missing(self):
        r.lock(self.db)
        d = r.source("Q3")
        del d["facts"]["gross_margin_non_gaap_pct"]
        with patch.object(r, "source", return_value=d), self.assertRaises(ValueError):
            r.compare(self.db)

    def test_pairing(self):
        r.lock(self.db)
        r.compare(self.db)
        r.reflect(self.db)
        r.plan(self.db)
        rows = r.report(self.db)
        self.assertEqual(
            [x["gap"] for x in rows["evaluations"] if x["metric"] == "revenue"], [1926, 2006]
        )
        self.assertEqual({x["period"] for x in rows["actuals"]}, {"Q3"})
        self.assertEqual({x["scenario"] for x in rows["lesson_usage"]}, {"Bear", "Base", "Bull"})
