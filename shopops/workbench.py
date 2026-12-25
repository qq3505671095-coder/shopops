"""Build the order-first operations workbench data."""

from __future__ import annotations

import json
import math
import time

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from .config import DOCS, PROCESSED, load_config


def _round(value, digits=4):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if pd.isna(value):
        return None
    return round(float(value), digits)


def _int(value, default=0):
    if value is None or pd.isna(value):
        return default
    return int(round(float(value)))


def _iso(value):
    if value is None or pd.isna(value):
        return None
    return pd.Timestamp(value).strftime("%Y-%m-%d %H:%M")


def _metric_block(frame: pd.DataFrame) -> dict:
    y = frame["is_late_int"].to_numpy()
    p = frame["pred_late_prob"].to_numpy()
    baseline = frame["seller_hist_late_rate"].to_numpy()
    order = np.argsort(-p)
    top_n = max(1, int(round(len(frame) * 0.20)))
    chosen = order[:top_n]
    captured = int(y[chosen].sum())
    total_late = int(y.sum())
    precision = captured / top_n if top_n else 0.0
    late_rate = float(y.mean()) if len(y) else 0.0
    return {
        "orders": int(len(frame)),
        "lateOrders": total_late,
        "lateRate": round(late_rate, 4),
        "auc": round(float(roc_auc_score(y, p)), 4) if len(np.unique(y)) > 1 else None,
        "prAuc": round(float(average_precision_score(y, p)), 4) if len(np.unique(y)) > 1 else None,
        "baselineAuc": round(float(roc_auc_score(y, baseline)), 4) if len(np.unique(y)) > 1 else None,
        "baselinePrAuc": round(float(average_precision_score(y, baseline)), 4) if len(np.unique(y)) > 1 else None,
        "top20Selected": int(top_n),
        "top20LateCaptured": captured,
        "top20Capture": round(captured / total_late, 4) if total_late else None,
        "top20Precision": round(precision, 4),
        "top20Lift": round(precision / late_rate, 2) if late_rate else None,
    }


def build_workbench_data():
    cfg = load_config()
    source_tables = [
        PROCESSED / "risk_test_predictions.csv",
        PROCESSED / "orders_master.parquet",
        PROCESSED / "order_items_enriched.parquet",
    ]
    missing = [path.name for path in source_tables if not path.exists()]
    existing_meta = DOCS / "data" / "workbench-meta.json"
    if missing:
        if existing_meta.exists():
            print(
                "workbench inputs missing ("
                + ", ".join(missing)
                + "); keeping committed workbench data"
            )
            return json.loads(existing_meta.read_text(encoding="utf-8"))
        raise FileNotFoundError("workbench source tables missing: " + ", ".join(missing))

    pred = pd.read_csv(PROCESSED / "risk_test_predictions.csv")
    pred = pred.rename(columns={"is_late": "pred_is_late"})
    orders = pd.read_parquet(PROCESSED / "orders_master.parquet")
    items = pd.read_parquet(PROCESSED / "order_items_enriched.parquet")

    work = pred.merge(orders.drop(columns=["purchase_ts"], errors="ignore"), on="order_id", how="left")
    work["purchase_ts"] = pd.to_datetime(work["purchase_ts"])
    work["month"] = work["purchase_ts"].dt.strftime("%Y-%m")
    late_matches_orders = bool((work["pred_is_late"].astype(int) == work["is_late"].astype(int)).all())
    work["is_late_int"] = work["is_late"].fillna(work["pred_is_late"]).astype(int)
    work["main_category"] = work["main_category"].fillna("unknown").astype(str)
    work["customer_state"] = work["customer_state"].fillna("unknown").astype(str)
    work["main_seller_state"] = work["main_seller_state"].fillna("unknown").astype(str)

    test_ids = set(work["order_id"].tolist())
    test_items = items[items["order_id"].isin(test_ids)].copy()
    test_items["category_en"] = test_items["category_en"].fillna("unknown").astype(str)

    seller_ids = sorted(
        set(work["main_seller_id"].dropna().astype(str))
        | set(test_items["seller_id"].dropna().astype(str))
    )
    seller_index = {sid: idx for idx, sid in enumerate(seller_ids)}
    categories = sorted(set(work["main_category"].tolist()) | set(test_items["category_en"].tolist()))
    category_index = {name: idx for idx, name in enumerate(categories)}
    states = sorted(
        set(work["customer_state"].tolist())
        | set(work["main_seller_state"].tolist())
        | set(test_items["seller_state"].dropna().astype(str).tolist())
    )
    state_index = {name: idx for idx, name in enumerate(states)}

    # Seller-level facts use one row per seller-order pair so multi-item orders are not double-counted.
    item_orders = items[
        ["order_id", "seller_id", "seller_state", "category_en", "line_total", "price", "freight_value", "product_id"]
    ].merge(
        orders[["order_id", "purchase_ts", "is_delivered", "is_late", "review_score", "delivery_days"]],
        on="order_id",
        how="left",
    )
    item_orders["category_en"] = item_orders["category_en"].fillna("unknown").astype(str)
    item_orders["purchase_ts"] = pd.to_datetime(item_orders["purchase_ts"])
    item_orders["month"] = item_orders["purchase_ts"].dt.strftime("%Y-%m")
    delivered_items = item_orders[item_orders["is_delivered"].eq(1)].copy()
    seller_orders_all = (
        delivered_items.groupby(["seller_id", "order_id"], as_index=False)
        .agg(
            seller_state=("seller_state", "first"),
            gmv=("line_total", "sum"),
            is_late=("is_late", "first"),
            review_score=("review_score", "first"),
            delivery_days=("delivery_days", "first"),
            month=("month", "first"),
        )
    )
    seller_orders_all["seller_id"] = seller_orders_all["seller_id"].astype(str)
    seller_orders_all["is_late_int"] = seller_orders_all["is_late"].fillna(0).astype(int)
    seller_orders = seller_orders_all[seller_orders_all["seller_id"].isin(seller_index)]
    seller_orders["is_late_int"] = seller_orders["is_late"].fillna(0).astype(int)
    test_seller_orders = seller_orders[seller_orders["order_id"].isin(test_ids)].copy()
    test_seller_orders = test_seller_orders.merge(
        work[["order_id", "pred_late_prob"]], on="order_id", how="left"
    )

    seller_category = (
        delivered_items[delivered_items["seller_id"].astype(str).isin(seller_index)]
        .assign(seller_id=lambda d: d["seller_id"].astype(str))
        .groupby(["seller_id", "category_en"], as_index=False)
        .agg(gmv=("line_total", "sum"), orders=("order_id", "nunique"))
        .sort_values(["seller_id", "gmv"], ascending=[True, False])
    )
    seller_category = seller_category.groupby("seller_id").head(5)
    category_lookup = {
        sid: [[r.category_en, _round(r.gmv, 2), int(r.orders)] for r in group.itertuples()]
        for sid, group in seller_category.groupby("seller_id")
    }

    monthly_lookup = {}
    for sid, group in test_seller_orders.groupby("seller_id"):
        rows = []
        for month, month_group in group.groupby("month"):
            rows.append(
                [
                    month,
                    int(len(month_group)),
                    _round(month_group["is_late_int"].mean(), 4),
                    _round(month_group["pred_late_prob"].mean(), 4),
                ]
            )
        monthly_lookup[sid] = rows

    order_lookup = {
        sid: sorted(group["order_id"].astype(str).tolist())
        for sid, group in test_seller_orders.groupby("seller_id")
    }

    overall_seller_all = seller_orders_all.groupby("seller_id").agg(
        seller_state=("seller_state", "first"),
        orders=("order_id", "nunique"),
        gmv=("gmv", "sum"),
        late_rate=("is_late_int", "mean"),
        avg_review=("review_score", "mean"),
        avg_delivery_days=("delivery_days", "mean"),
    )
    overall_seller = overall_seller_all.loc[
        overall_seller_all.index.intersection(seller_index.keys())
    ]
    test_seller = test_seller_orders.groupby("seller_id").agg(
        test_orders=("order_id", "nunique"),
        test_gmv=("gmv", "sum"),
        test_late_rate=("is_late_int", "mean"),
        test_avg_risk=("pred_late_prob", "mean"),
    )
    active_seller = overall_seller_all[
        overall_seller_all["orders"] >= cfg["analysis"]["min_seller_orders"]
    ].copy()
    seller_gmv_q75 = float(active_seller["gmv"].quantile(0.75)) if len(active_seller) else 0.0
    seller_late_q75 = float(active_seller["late_rate"].quantile(0.75)) if len(active_seller) else 0.0
    active_seller["high_scale"] = active_seller["gmv"] >= seller_gmv_q75
    active_seller["high_late"] = active_seller["late_rate"] >= seller_late_q75
    active_seller["quadrant"] = np.select(
        [
            active_seller["high_scale"] & active_seller["high_late"],
            active_seller["high_scale"] & ~active_seller["high_late"],
            ~active_seller["high_scale"] & active_seller["high_late"],
        ],
        ["重点治理（规模大·迟到高）", "标杆（规模大·迟到低）", "观察（规模小·迟到高）"],
        default="其他（规模小·迟到低）",
    )
    quadrant_lookup = active_seller["quadrant"].to_dict()
    seller_quadrant_names = [
        "重点治理（规模大·迟到高）",
        "标杆（规模大·迟到低）",
        "观察（规模小·迟到高）",
        "其他（规模小·迟到低）",
    ]
    active_total_gmv = float(active_seller["gmv"].sum()) if len(active_seller) else 0.0
    seller_quadrants = {
        name: int((active_seller["quadrant"] == name).sum()) for name in seller_quadrant_names
    }
    seller_quadrant_gmv_share = {
        name: _round(
            active_seller.loc[active_seller["quadrant"] == name, "gmv"].sum()
            / active_total_gmv
            if active_total_gmv
            else 0.0,
            4,
        )
        for name in seller_quadrant_names
    }

    sellers = []
    for sid in seller_ids:
        overall = overall_seller.loc[sid] if sid in overall_seller.index else None
        test = test_seller.loc[sid] if sid in test_seller.index else None
        sellers.append(
            {
                "sellerId": sid,
                "sellerState": str(overall["seller_state"]) if overall is not None else None,
                "orders": _int(overall["orders"]) if overall is not None else 0,
                "gmv": _round(overall["gmv"], 2) if overall is not None else 0.0,
                "lateRate": _round(overall["late_rate"], 4) if overall is not None else None,
                "avgReview": _round(overall["avg_review"], 3) if overall is not None else None,
                "avgDeliveryDays": _round(overall["avg_delivery_days"], 2) if overall is not None else None,
                "quadrant": quadrant_lookup.get(sid, "未分层"),
                "testOrders": _int(test["test_orders"]) if test is not None else 0,
                "testGmv": _round(test["test_gmv"], 2) if test is not None else 0.0,
                "testLateRate": _round(test["test_late_rate"], 4) if test is not None else None,
                "testAvgRisk": _round(test["test_avg_risk"], 4) if test is not None else None,
                "categories": category_lookup.get(sid, []),
                "monthly": monthly_lookup.get(sid, []),
                "orderIds": order_lookup.get(sid, []),
            }
        )
    sellers.sort(key=lambda row: (-row["testOrders"], row["sellerId"]))
    seller_lookup = {row["sellerId"]: row for row in sellers}

    # Main order index used by the queue.
    schema = [
        "id",
        "month",
        "purchaseDate",
        "customerState",
        "sellerState",
        "sellerIndex",
        "categoryIndex",
        "gmv",
        "estimatedDays",
        "late",
        "reviewScore",
        "risk",
        "itemCount",
        "sellerCount",
    ]
    rows = []
    for row in work.itertuples():
        seller_id = str(row.main_seller_id)
        rows.append(
            [
                row.order_id,
                row.month,
                row.purchase_ts.strftime("%Y-%m-%d %H:%M"),
                state_index.get(str(row.customer_state), 0),
                state_index.get(str(row.main_seller_state), 0),
                seller_index.get(seller_id, -1),
                category_index.get(str(row.main_category), 0),
                _round(row.gmv, 2),
                _round(row.estimated_days, 1),
                int(row.is_late_int),
                _round(row.review_score, 1),
                _round(row.pred_late_prob, 4),
                _int(row.item_count),
                _int(row.seller_count),
            ]
        )

    # Full order details are split by purchase date so opening one order only fetches its day.
    detail_dir = DOCS / "data" / "workbench" / "details"
    detail_dir.mkdir(parents=True, exist_ok=True)
    for old in detail_dir.glob("*.json"):
        old.unlink()
    items_by_order = {oid: group for oid, group in test_items.groupby("order_id")}
    for date_key, day_group in work.groupby(work["purchase_ts"].dt.strftime("%Y-%m-%d")):
        details = {}
        for row in day_group.itertuples():
            oid = row.order_id
            item_rows = []
            group = items_by_order.get(oid)
            if group is not None:
                for item in group.sort_values("order_item_id").itertuples():
                    item_rows.append(
                        [
                            str(item.product_id),
                            str(item.seller_id),
                            str(item.category_en),
                            _round(item.price, 2),
                            _round(item.freight_value, 2),
                            _round(item.line_total, 2),
                        ]
                    )
            sid = str(row.main_seller_id)
            seller = seller_lookup.get(sid)
            details[oid] = {
                "purchase": _iso(row.purchase_ts),
                "approved": _iso(row.approved_ts),
                "carrier": _iso(row.carrier_ts),
                "delivered": _iso(row.delivered_ts),
                "estimated": _iso(row.estimated_ts),
                "reviewScore": _round(row.review_score, 1),
                "gmv": _round(row.gmv, 2),
                "freight": _round(row.total_freight, 2),
                "payment": _round(row.payment_total, 2),
                "installments": _int(row.max_installments, 1),
                "paymentType": str(row.primary_payment_type) if not pd.isna(row.primary_payment_type) else None,
                "customerCity": str(row.customer_city) if not pd.isna(row.customer_city) else None,
                "customerState": str(row.customer_state),
                "sellerId": sid,
                "sellerState": str(row.main_seller_state),
                "category": str(row.main_category),
                "estimatedDays": _round(row.estimated_days, 1),
                "deliveryDays": _round(row.delivery_days, 1),
                "lateDays": _round(row.late_days, 1),
                "actualLate": int(row.is_late_int),
                "sellerHistLateRate": _round(row.seller_hist_late_rate, 4),
                "freightShare": _round(
                    float(row.total_freight) / float(row.gmv) if row.gmv and float(row.gmv) > 0 else None,
                    4,
                ),
                "seller": {
                    "orders": seller["orders"] if seller else None,
                    "gmv": seller["gmv"] if seller else None,
                    "lateRate": seller["lateRate"] if seller else None,
                    "avgReview": seller["avgReview"] if seller else None,
                    "avgDeliveryDays": seller["avgDeliveryDays"] if seller else None,
                    "quadrant": seller["quadrant"] if seller else "未分层",
                },
                "items": item_rows,
            }
        (detail_dir / f"{date_key}.json").write_text(
            json.dumps(details, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )

    overall = _metric_block(work)
    monthly = []
    for month, group in work.groupby("month"):
        block = _metric_block(group)
        block["month"] = month
        monthly.append(block)

    train_end = pd.Timestamp(cfg["analysis"]["train_end"])
    train_delivered = orders[
        orders["is_delivered"].eq(1) & (pd.to_datetime(orders["purchase_ts"]) < train_end)
    ].copy()
    state_late = {
        state: _round(group["is_late"].mean(), 4)
        for state, group in train_delivered.groupby("customer_state")
        if len(group) >= 30
    }
    category_late = {
        category: _round(group["is_late"].mean(), 4)
        for category, group in train_delivered.groupby("main_category")
        if len(group) >= 30
    }
    detail_files = sorted(detail_dir.glob("*.json"))
    detail_max_kb = round(max((p.stat().st_size for p in detail_files), default=0) / 1024, 1)

    meta = {
        "generatedAt": time.strftime("%Y-%m-%d", time.localtime()),
        "purpose": "在有限人工容量下，按迟到风险排序安排订单核查；排序分只用于先后顺序，不解释为个体迟到概率。",
        "window": {
            "start": work["purchase_ts"].min().strftime("%Y-%m-%d"),
            "end": work["purchase_ts"].max().strftime("%Y-%m-%d"),
            "months": sorted(work["month"].unique().tolist()),
            "orders": int(len(work)),
        },
        "schema": schema,
        "states": states,
        "categories": categories,
        "sellerIds": seller_ids,
        "sellerThresholds": {
            "minOrders": int(cfg["analysis"]["min_seller_orders"]),
            "gmvQ75": _round(seller_gmv_q75, 2),
            "lateQ75": _round(seller_late_q75, 4),
            "activeSellers": int(len(active_seller)),
            "scope": "全部卖家；按已签收订单明细归属统计",
        },
        "sellerQuadrants": seller_quadrants,
        "sellerQuadrantGmvShare": seller_quadrant_gmv_share,
        "overall": overall,
        "health": {"overall": overall, "monthly": monthly},
        "driverStats": {
            "basis": "训练期（2018-04-01 之前）已签收订单",
            "stateLateRate": state_late,
            "categoryLateRate": category_late,
        },
        "capacity": [
            {
                "pct": pct,
                "selected": int(round(len(work) * pct / 100)),
                "capture": _round(
                    work.sort_values("pred_late_prob", ascending=False)
                    .head(max(1, int(round(len(work) * pct / 100))))["is_late_int"]
                    .sum()
                    / max(int(work["is_late_int"].sum()), 1),
                    4,
                ),
            }
            for pct in [1, 5, 10, 20]
        ],
        "dataQuality": {
            "queueRows": int(len(work)),
            "queueLate": int(work["is_late_int"].sum()),
            "queueLateRate": _round(work["is_late_int"].mean(), 4),
            "lateMatchesOrders": late_matches_orders,
            "sellerCount": len(seller_ids),
            "sellerOrderPairs": int(len(test_seller_orders)),
            "multiSellerOrderPairs": int(len(test_seller_orders) - len(work)),
            "categoryCount": len(categories),
            "stateCount": len(states),
            "detailFiles": len(detail_files),
            "detailMaxKb": detail_max_kb,
        },
        "source": {
            "dataset": cfg["source"]["dataset"],
            "upstream": cfg["source"]["upstream"],
            "revision": cfg["source"]["revision"],
            "license": cfg["source"]["license"],
        },
    }

    data_dir = DOCS / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "workbench-meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    (data_dir / "workbench-index.json").write_text(
        json.dumps({"schema": schema, "rows": rows}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    (data_dir / "workbench-sellers.json").write_text(
        json.dumps({"sellers": sellers}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(
        "workbench:",
        json.dumps(
            {
                "orders": len(rows),
                "sellers": len(sellers),
                "months": meta["window"]["months"],
                "index_kb": round((data_dir / "workbench-index.json").stat().st_size / 1024, 1),
                "detail_files": len(detail_files),
                "detail_max_kb": detail_max_kb,
            },
            ensure_ascii=False,
        ),
    )
    return meta


if __name__ == "__main__":
    build_workbench_data()
