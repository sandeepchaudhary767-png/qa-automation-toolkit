import unittest

import pandas as pd

from qatoolkit.cleaner import clean_report
from qatoolkit.sample_data import make_delivery, make_messy_report
from qatoolkit.signoff import validate_signoff


class SignoffTests(unittest.TestCase):
    def setUp(self):
        self.clean = clean_report(make_messy_report()).clean

    def test_perfect_delivery_passes(self):
        delivery = self.clean[["task_id", "volume", "delivered_date"]].copy()
        delivery["status"] = "completed"
        report = validate_signoff(self.clean, delivery)
        self.assertTrue(report.passed)
        self.assertEqual(report.critical_count, 0)

    def test_broken_delivery_is_blocked_with_each_issue_type(self):
        report = validate_signoff(self.clean, make_delivery(self.clean))
        self.assertFalse(report.passed)
        found = set(report.issues["issue"])
        self.assertTrue({"missing_in_delivery", "unexpected_in_delivery",
                         "volume_mismatch", "not_completed"}.issubset(found))

    def test_late_delivery_is_warning_only(self):
        res = pd.DataFrame({"task_id": ["T-1"], "volume": [100], "due_date": [pd.Timestamp("2026-11-01")]})
        dlv = pd.DataFrame({"task_id": ["T-1"], "volume": [100], "status": ["completed"],
                            "delivered_date": [pd.Timestamp("2026-11-03")]})
        report = validate_signoff(res, dlv)
        self.assertTrue(report.passed)
        self.assertEqual(report.warning_count, 1)

    def test_tolerance_allows_small_difference(self):
        res = pd.DataFrame({"task_id": ["T-1"], "volume": [100], "due_date": [pd.NaT]})
        dlv = pd.DataFrame({"task_id": ["T-1"], "volume": [103], "status": ["completed"],
                            "delivered_date": [pd.NaT]})
        self.assertFalse(validate_signoff(res, dlv).passed)
        self.assertTrue(validate_signoff(res, dlv, volume_tolerance=5).passed)


if __name__ == "__main__":
    unittest.main()
