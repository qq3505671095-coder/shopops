import json
import math
import unittest
from pathlib import Path

import pandas as pd

from shopops.analyze import _month_diff, _month_index

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
DOCS = ROOT / "docs" / "data"


class MonthHelperTests(unittest.TestCase):
    def test_month_boundary(self):
        self.assertEqual(_month_diff("2018-01", "2017-12"), 1)
        self.assertEqual(_month_diff("2018-01", "2018-01"), 0)
        self.assertEqual(_month_index("2017-12") + 1, _month_index("2018-01"))


class PublicDecisionCopyTests(unittest.TestCase):
    def test_landing_question_and_sample_scope(self):
        html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn("有限人工，应该先查哪些履约订单？", html)
        self.assertIn("查看容量与误差", html)
        self.assertIn("7,826 / 96,470", html)
        self.assertIn("7,661", html)
        self.assertIn("95,824", html)
        search = json.loads((ROOT / "docs" / "data" / "search-index.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(search["total"], 800)
        self.assertIn("shopops:topic:high-late-sellers", {row["id"] for row in search["records"]})
        from shopops.search_index import build_records
        self.assertEqual(len(build_records(ROOT / "docs" / "data")), search["total"])
        self.assertNotIn("DECISION_BRIEF.md", html)
        self.assertNotIn("portfolio.github.io", html)

    def test_model_limitations_and_control_wording(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        brief = (ROOT / "DECISION_BRIEF.md").read_text(encoding="utf-8")
        for text in [readme, brief]:
            self.assertIn("0.06248", text)
            self.assertIn("0.24259", text)
            self.assertIn("0.05813", text)
            self.assertIn("0.23435", text)
            self.assertIn("是否同州", text)
        self.assertIn("不是校准个体概率", readme)
        self.assertIn("不能解释为个体迟到概率", brief)


@unittest.skipUnless((PROCESSED / "orders_master.parquet").exists(), "processed data not built")
class ShopOpsDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.orders = pd.read_parquet(PROCESSED / "orders_master.parquet")
        cls.items = pd.read_parquet(PROCESSED / "order_items_enriched.parquet")
        cls.summary = json.loads((PROCESSED / "analysis_summary.json").read_text(encoding="utf-8"))
        cls.delivery = json.loads((PROCESSED / "delivery_effect.json").read_text(encoding="utf-8"))
        cls.risk = json.loads((PROCESSED / "risk_model.json").read_text(encoding="utf-8"))
        cls.monthly = pd.read_csv(PROCESSED / "monthly_kpis.csv")

    def test_order_and_item_counts(self):
        self.assertEqual(len(self.orders), 99441)
        self.assertEqual(len(self.items), 112650)
        self.assertFalse(self.orders["order_id"].duplicated().any())
        self.assertEqual(int(self.orders["is_delivered"].sum()), 96470)
        self.assertEqual(int(self.orders["is_canceled"].sum()), 625)
        self.assertEqual(self.orders["customer_unique_id"].nunique(), 96096)

    def test_gmv_reconciles(self):
        self.assertAlmostEqual(float(self.orders["gmv"].fillna(0).sum()), float(self.items["line_total"].sum()), places=2)
        self.assertAlmostEqual(float(self.orders["gmv"].fillna(0).sum()), 15843553.24, places=2)
        self.assertTrue(self.summary["data_quality"]["gmv_reconciles_items"])

    def test_late_rate(self):
        d = self.orders[self.orders["is_delivered"].eq(1)]
        self.assertEqual(int(d["is_late"].sum()), 7826)
        self.assertAlmostEqual(float(d["is_late"].mean()), 0.08112, places=5)
        self.assertTrue(self.summary["data_quality"]["late_rate_recomputed"])
        self.assertEqual(int(self.monthly["orders"].sum()), 99441)
        complete = self.monthly[self.monthly["is_complete"].eq(1)]
        self.assertEqual(len(complete), 20)
        self.assertEqual((complete["month"].min(), complete["month"].max()), ("2017-01", "2018-08"))

    def test_delivery_effect(self):
        reg = self.delivery["regression"]
        self.assertLess(reg["review_score"]["coef"], -1.5)
        self.assertLess(reg["review_score"]["ci_high"], -1.5)
        self.assertGreater(reg["low_review"]["coef"], 0.4)
        self.assertEqual(reg["review_score"]["n"], 95824)
        self.assertTrue(self.delivery["note"])
        self.assertEqual(self.delivery["descriptive"]["late_n"], 7661)
        self.assertGreater(self.delivery["descriptive"]["late"]["avg_delivery_days"], 30)

    def test_risk_model_beats_baseline(self):
        self.assertGreater(self.risk["model"]["auc"], self.risk["baseline_seller_history"]["auc"] + 0.05)
        self.assertGreater(self.risk["model"]["pr_auc"], self.risk["baseline_seller_history"]["pr_auc"])
        ks = [t["k"] for t in self.risk["topk"]]
        self.assertEqual(ks, [0.01, 0.05, 0.10, 0.20])
        captures = [t["capture_rate"] for t in self.risk["topk"]]
        self.assertEqual(captures, sorted(captures))
        self.assertGreater(captures[-1], 0.3)
        self.assertEqual(self.risk["split"]["train_rows"] + self.risk["split"]["test_rows"], 96470)
        self.assertEqual(len(self.risk["watchlist"]), 100)
        self.assertTrue(self.risk["features"]["note"])

    def test_customer_outputs(self):
        cohort = pd.read_csv(PROCESSED / "cohort_retention.csv")
        self.assertGreater(len(cohort), 100)
        self.assertTrue(cohort["retention"].between(0, 1).all())
        rfm = pd.read_csv(PROCESSED / "rfm_segments.csv")
        self.assertEqual(int(rfm["customers"].sum()), 94990)
        self.assertAlmostEqual(float(rfm["gmv_share"].sum()), 1.0, places=3)

    def test_site_json_and_sql(self):
        for name in ["meta", "monthly", "structure", "sellers", "users", "delivery", "risk"]:
            with open(DOCS / f"{name}.json", "r", encoding="utf-8") as fh:
                json.load(fh)
        meta = json.loads((DOCS / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(len(meta["highlights"]), 4)
        self.assertEqual(meta["kpi"]["orders"], 99441)
        checks = json.loads((ROOT / "reports" / "sql_checks.json").read_text(encoding="utf-8"))
        self.assertEqual(len(checks), 15)
        for name, c in checks.items():
            self.assertGreater(c["rows"], 0, name)


if __name__ == "__main__":
    unittest.main()

