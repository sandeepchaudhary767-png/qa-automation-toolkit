import unittest

import pandas as pd

from qatoolkit.cleaner import clean_report, normalize_columns
from qatoolkit.sample_data import make_messy_report


class CleanerTests(unittest.TestCase):
    def test_normalize_columns(self):
        df = pd.DataFrame(columns=[" Task ID ", "QA Score", "Due Date"])
        self.assertEqual(list(normalize_columns(df).columns), ["task_id", "qa_score", "due_date"])

    def test_statuses_are_standardised(self):
        result = clean_report(make_messy_report())
        allowed = {"completed", "in_progress", "pending", "on_hold", "cancelled"}
        self.assertTrue(set(result.clean["status"]).issubset(allowed))

    def test_rejects_have_reasons(self):
        result = clean_report(make_messy_report())
        reasons = set(result.rejected["reject_reason"])
        self.assertIn("exact_duplicate_row", reasons)
        self.assertIn("missing_owner", reasons)
        self.assertIn("unrecognised_status", reasons)
        self.assertIn("qa_score_out_of_range", reasons)
        self.assertIn("superseded_by_later_row", reasons)

    def test_no_row_is_lost(self):
        raw = make_messy_report()
        result = clean_report(raw)
        self.assertEqual(len(result.clean) + len(result.rejected), len(raw))

    def test_task_ids_unique_after_cleaning(self):
        result = clean_report(make_messy_report())
        self.assertTrue(result.clean["task_id"].is_unique)

    def test_mixed_date_formats_parse(self):
        result = clean_report(make_messy_report())
        self.assertTrue(result.clean["due_date"].notna().all())

    def test_iso_dates_are_not_day_month_swapped(self):
        df = pd.DataFrame({"Task ID": ["a"], "Project": ["P"], "Owner": ["O"], "Status": ["done"],
                           "Due Date": ["2026-11-03"], "Delivered Date": ["03/11/2026"]})
        clean = clean_report(df).clean.iloc[0]
        self.assertEqual(clean["due_date"], pd.Timestamp("2026-11-03"))
        self.assertEqual(clean["delivered_date"], pd.Timestamp("2026-11-03"))

    def test_dates_are_consistent_across_formats(self):
        clean = clean_report(make_messy_report()).clean
        gap = (clean["delivered_date"] - clean["due_date"]).dt.days
        self.assertTrue(gap.between(-1, 2).all(), gap.describe())

    def test_missing_required_column_raises(self):
        with self.assertRaises(ValueError):
            clean_report(pd.DataFrame({"foo": [1]}))


if __name__ == "__main__":
    unittest.main()
