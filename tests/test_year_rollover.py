"""Offline publication regression checks. Run with PYTHONPATH=src python -m unittest discover -s tests."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import metrics
import render


def rows(year, total, papers, prior_total, prior_papers):
    sr, sp = papers / total, prior_papers / prior_total
    return [
        {"dimension_type": "field_total", "count_recent": total},
        {"dimension_type": "construct", "dimension_id": "t", "dimension_label": "Test topic",
         "count_recent": papers, "share_recent": sr, "share_prior": sp,
         "yoy_share_change": sr - sp, "rank_recent": 1},
    ]


class RolloverTest(unittest.TestCase):
    def test_january_keeps_2025_for_comparisons_and_both_later_years_provisional(self):
        s = {"2024-12-31": rows(2024, 1000, 50, 1000, 40),
             "2025-12-31": rows(2025, 1000, 100, 1000, 50),
             "2026-12-31": rows(2026, 1000, 250, 1000, 100),
             "2027-01-04": rows(2027, 100, 35, 1000, 250)}
        scope = metrics.load_scope()
        scope["trends"]["comparison_through_year"] = 2025
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            with (patch.object(render, "OUT_DIR", dest),
                  patch.object(render, "_write_sitemap"),
                  patch.object(render.snapshots, "read_all", return_value=s),
                  patch.object(render.papers, "load_feed", return_value={})):
                render.build_all(scope, "2027-01-04")
            read = lambda name: json.loads((dest / (name + ".json")).read_text())
            latest, traces, meta, constructs = map(read, ("latest", "trends", "meta", "constructs"))
            for output in (latest, meta, constructs):
                self.assertEqual(output["reference_year"], "2025")
                self.assertEqual(output["provisional_years"], ["2026", "2027"])
            self.assertEqual(latest["as_of"], "2025-12-31")
            self.assertEqual(latest["totals"]["count_recent"], 1000)
            self.assertEqual(latest["rising"][0]["growth"], 1.0)
            self.assertEqual(latest["current_year"]["year"], "2026")
            self.assertNotIn("ratio", latest["current_year"]["leaders"][0])
            self.assertEqual(constructs["constructs"][0]["latest_papers"], 100)
            self.assertEqual(constructs["complete_years"], [2024, 2025])
            self.assertEqual(traces["snapshots"], ["2024-12-31", "2025-12-31"])
            self.assertEqual([p["date"] for p in traces["topics"]["t"]["points"]], traces["snapshots"])
            self.assertEqual([p["date"] for p in traces["field_total_series"]], traces["snapshots"])
            with (dest / "constructs.csv").open() as f:
                self.assertEqual([r["year"] for r in csv.DictReader(f)], ["2024", "2025", "2026", "2027"])

    def test_cutoff_can_be_advanced_explicitly_but_not_before_calendar_closes(self):
        scope = metrics.load_scope()
        scope["trends"]["comparison_through_year"] = 2026
        dates = ["2025-12-31", "2026-12-31", "2027-01-04"]
        self.assertEqual(metrics.comparison_dates(dates, scope, "2026-12-31"), dates[:1])
        self.assertEqual(metrics.comparison_dates(dates, scope, "2027-01-04"), dates[:2])

    def test_december_31_snapshot_does_not_advance_reference(self):
        scope = metrics.load_scope()
        scope["trends"]["comparison_through_year"] = 2025
        dates = ["2025-12-31", "2026-12-31"]
        self.assertEqual(metrics.comparison_dates(dates, scope, "2026-12-31"), dates[:1])


if __name__ == "__main__":
    unittest.main()
