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


class PublicWorkbenchCopyTests(unittest.TestCase):
    def test_workbench_shell_and_assets(self):
        html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        for text in ["履约排查台", "待查队列", "人工容量", "导出队列 CSV", "卖家档案", "复盘", "方法与数据"]:
            self.assertIn(text, html)
        self.assertIn("assets/ops.css", html)
        self.assertIn("assets/ops.js", html)
        self.assertNotIn("有限人工，应该先查哪些履约订单？", html)
        self.assertNotIn("Ctrl K", html)
        self.assertNotIn("DECISION_BRIEF.md", html)
        self.assertNotIn("portfolio.github.io", html)
        self.assertNotIn("workbench.js", html)
        self.assertNotIn("app.js", html)

    def test_workbench_js_triage_and_day_shards(self):
        js = (ROOT / "docs" / "assets" / "ops.js").read_text(encoding="utf-8")
        self.assertIn("shopops.triage.v1", js)
        self.assertIn("data/workbench/details/${dayKey}.json", js)
        self.assertIn("不写回 Olist", js)
        self.assertIn("exportTriageJson", js)
        self.assertIn("importTriageJson", js)
        self.assertIn("exportReviewSnapshot", js)
        self.assertIn("renderDiagnosticsBlocks", js)
        self.assertNotIn("search-index.json", js)

    def test_workbench_build_keeps_committed_data_when_sources_missing(self):
        import tempfile
        from unittest.mock import patch

        from shopops import workbench

        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(workbench, "PROCESSED", Path(tmp)):
                meta = workbench.build_workbench_data()
        self.assertEqual(meta["window"]["orders"], 32150)
        self.assertEqual(meta["dataQuality"]["detailFiles"], 151)

    def test_model_limitations_and_control_wording(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for text in ["0.06248", "0.24259", "0.05813", "0.23435", "是否同州", "不是校准个体概率"]:
            self.assertIn(text, readme)
        self.assertIn("2018-08", readme)
        self.assertIn("0.500", readme)


class WorkbenchDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = json.loads((DOCS / "workbench-meta.json").read_text(encoding="utf-8"))
        cls.index = json.loads((DOCS / "workbench-index.json").read_text(encoding="utf-8"))
        cls.sellers = json.loads((DOCS / "workbench-sellers.json").read_text(encoding="utf-8"))["sellers"]
        cls.schema = cls.index["schema"]
        cls.rows = [dict(zip(cls.schema, row)) for row in cls.index["rows"]]
        cls.detail_dir = DOCS / "workbench" / "details"

    def test_queue_contract_and_capacity(self):
        self.assertEqual(self.meta["window"]["orders"], 32150)
        self.assertEqual(
            self.meta["window"]["months"],
            ["2018-04", "2018-05", "2018-06", "2018-07", "2018-08"],
        )
        self.assertEqual(len(self.rows), 32150)
        self.assertEqual(len({row["id"] for row in self.rows}), 32150)
        self.assertEqual(self.meta["dataQuality"]["queueLate"], 1936)
        self.assertAlmostEqual(self.meta["overall"]["auc"], 0.6431, places=3)
        self.assertAlmostEqual(self.meta["overall"]["top20Capture"], 0.3445, places=4)
        ordered = sorted(self.rows, key=lambda row: row["risk"], reverse=True)
        top20 = ordered[: round(len(ordered) * 0.20)]
        captured = sum(int(row["late"]) for row in top20)
        self.assertEqual(captured, 667)
        self.assertAlmostEqual(captured / len(top20), 0.1037, places=3)

    def test_monthly_model_health_exposes_august_degradation(self):
        by_month = {row["month"]: row for row in self.meta["health"]["monthly"]}
        aug = by_month["2018-08"]
        self.assertAlmostEqual(aug["auc"], 0.5001, places=3)
        self.assertLess(aug["auc"], aug["baselineAuc"])
        self.assertLess(aug["top20Lift"], 1.0)
        self.assertAlmostEqual(aug["top20Capture"], 0.1379, places=4)
        self.assertEqual(self.meta["dataQuality"]["lateMatchesOrders"], True)

    def test_seller_scope_and_order_pairs(self):
        self.assertEqual(len(self.sellers), 2075)
        self.assertEqual(len({seller["sellerId"] for seller in self.sellers}), 2075)
        self.assertEqual(sum(seller["testOrders"] for seller in self.sellers), 32731)
        self.assertEqual(self.meta["dataQuality"]["sellerOrderPairs"], 32731)
        self.assertEqual(self.meta["dataQuality"]["multiSellerOrderPairs"], 581)
        self.assertEqual(self.meta["sellerThresholds"]["activeSellers"], 804)
        self.assertEqual(self.meta["sellerQuadrants"]["重点治理（规模大·迟到高）"], 48)
        self.assertAlmostEqual(
            self.meta["sellerQuadrantGmvShare"]["重点治理（规模大·迟到高）"],
            0.1504,
            places=4,
        )
        self.assertTrue(all(seller["orderIds"] for seller in self.sellers))

    def test_details_are_day_sharded_and_complete(self):
        files = sorted(self.detail_dir.glob("*.json"))
        self.assertEqual(len(files), self.meta["dataQuality"]["detailFiles"])
        self.assertEqual(len(files), 151)
        self.assertTrue(all(len(path.stem) == 10 for path in files))
        total = 0
        for path in files:
            total += len(json.loads(path.read_text(encoding="utf-8")))
        self.assertEqual(total, 32150)
        top = max(self.rows, key=lambda row: row["risk"])
        detail_path = self.detail_dir / f"{top['purchaseDate'][:10]}.json"
        detail = json.loads(detail_path.read_text(encoding="utf-8"))[top["id"]]
        self.assertEqual(detail["actualLate"], top["late"])
        self.assertGreater(len(detail["items"]), 0)
        self.assertIn("sellerHistLateRate", detail)
        self.assertIn("estimated", detail)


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
        diag = json.loads((DOCS / "risk_diagnostics.json").read_text(encoding="utf-8"))
        self.assertFalse(diag["switch_recommended"])
        self.assertEqual(len(diag["comparison"]), 8)
        self.assertEqual(len(diag["monthly_drift"]), 5)
        self.assertGreater(abs(diag["feature_drift_aug_vs_train"][0]["smd_aug_vs_train"]), 1.0)


if __name__ == "__main__":
    unittest.main()

