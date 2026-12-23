"""Prepare Olist raw CSVs into one order-level master table and enriched items."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .config import PROCESSED, RAW, load_config

ORDER_DATE_COLS = [
    "order_purchase_timestamp",
    "order_approved_at",
    "order_delivered_carrier_date",
    "order_delivered_customer_date",
    "order_estimated_delivery_date",
]


def _latest_review(reviews: pd.DataFrame) -> pd.DataFrame:
    reviews = reviews.copy()
    reviews["review_creation_date"] = pd.to_datetime(reviews["review_creation_date"])
    reviews["review_answer_timestamp"] = pd.to_datetime(reviews["review_answer_timestamp"])
    reviews = reviews.sort_values(["order_id", "review_creation_date", "review_answer_timestamp", "review_id"])
    return reviews.drop_duplicates("order_id", keep="last")[
        ["order_id", "review_score", "review_comment_message", "review_creation_date"]
    ]


def build_datasets():
    cfg = load_config()
    files = {name: pd.read_csv(RAW / name) for name in cfg["source"]["files"]}

    orders = files["orders.csv"].copy()
    for col in ORDER_DATE_COLS:
        orders[col] = pd.to_datetime(orders[col], errors="coerce")
    orders = orders.rename(
        columns={
            "order_purchase_timestamp": "purchase_ts",
            "order_approved_at": "approved_ts",
            "order_delivered_carrier_date": "carrier_ts",
            "order_delivered_customer_date": "delivered_ts",
            "order_estimated_delivery_date": "estimated_ts",
        }
    )

    customers = files["Customer.csv"].rename(
        columns={"customer_zip_code_prefix": "customer_zip", "customer_city": "customer_city", "customer_state": "customer_state"}
    )
    orders = orders.merge(
        customers[["customer_id", "customer_unique_id", "customer_zip", "customer_city", "customer_state"]],
        on="customer_id",
        how="left",
    )

    sellers = files["sellers.csv"].rename(
        columns={"seller_zip_code_prefix": "seller_zip", "seller_city": "seller_city", "seller_state": "seller_state"}
    )
    products = files["products.csv"].rename(
        columns={
            "product_name_lenght": "product_name_length",
            "product_description_lenght": "product_description_length",
        }
    )
    translation = files["product_category_name_translation.csv"]
    products = products.merge(translation, on="product_category_name", how="left")
    products["category_en"] = products["product_category_name_english"].fillna(products["product_category_name"]).fillna("unknown")

    items = files["order_items.csv"].copy()
    items = items.merge(
        products[["product_id", "category_en", "product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm", "product_photos_qty"]],
        on="product_id",
        how="left",
    )
    items = items.merge(sellers[["seller_id", "seller_state", "seller_city"]], on="seller_id", how="left")
    items["line_total"] = items["price"] + items["freight_value"]
    items["volume_cm3"] = items["product_length_cm"] * items["product_height_cm"] * items["product_width_cm"]

    # order-level item aggregates
    items_sorted = items.sort_values(["order_id", "order_item_id"])
    order_items = items_sorted.groupby("order_id").agg(
        item_count=("order_item_id", "count"),
        seller_count=("seller_id", "nunique"),
        product_count=("product_id", "nunique"),
        total_price=("price", "sum"),
        total_freight=("freight_value", "sum"),
        gmv=("line_total", "sum"),
        max_weight_g=("product_weight_g", "max"),
        max_volume_cm3=("volume_cm3", "max"),
        photos_qty=("product_photos_qty", "max"),
    )
    main_line = items_sorted.sort_values(["order_id", "price", "order_item_id"], ascending=[True, False, True]).drop_duplicates("order_id")
    main_line = main_line.set_index("order_id")[["product_id", "seller_id", "seller_state", "category_en"]].rename(
        columns={"product_id": "main_product_id", "seller_id": "main_seller_id", "seller_state": "main_seller_state", "category_en": "main_category"}
    )
    orders = orders.merge(order_items, on="order_id", how="left").merge(main_line, on="order_id", how="left")

    payments = files["order_payments.csv"].copy()
    pay_agg = payments.groupby("order_id").agg(
        payment_total=("payment_value", "sum"),
        max_installments=("payment_installments", "max"),
        payment_rows=("payment_sequential", "count"),
    )
    pay_type = payments.groupby(["order_id", "payment_type"], as_index=False)["payment_value"].sum()
    pay_primary = pay_type.sort_values(["order_id", "payment_value"], ascending=[True, False]).drop_duplicates("order_id")
    pay_primary = pay_primary.set_index("order_id")["payment_type"].rename("primary_payment_type")
    orders = orders.merge(pay_agg, on="order_id", how="left").merge(pay_primary, on="order_id", how="left")

    reviews = _latest_review(files["order_reviews.csv"])
    reviews["has_review"] = 1
    orders = orders.merge(reviews[["order_id", "review_score", "has_review"]], on="order_id", how="left")
    orders["has_review"] = orders["has_review"].fillna(0).astype(int)
    orders["has_comment"] = 0
    orders.loc[orders["order_id"].isin(files["order_reviews.csv"].loc[files["order_reviews.csv"]["review_comment_message"].notna(), "order_id"]), "has_comment"] = 1

    orders["is_delivered"] = ((orders["order_status"] == "delivered") & orders["delivered_ts"].notna()).astype(int)
    orders["is_canceled"] = (orders["order_status"] == "canceled").astype(int)
    orders["is_unavailable"] = (orders["order_status"] == "unavailable").astype(int)
    orders["is_valid_gmv"] = (~orders["order_status"].isin(["canceled", "unavailable"])).astype(int)
    orders["purchase_month"] = orders["purchase_ts"].dt.strftime("%Y-%m")
    orders["purchase_weekday"] = orders["purchase_ts"].dt.weekday
    orders["purchase_hour"] = orders["purchase_ts"].dt.hour
    orders["delivery_days"] = (orders["delivered_ts"] - orders["purchase_ts"]).dt.total_seconds() / 86400.0
    orders["estimated_days"] = (orders["estimated_ts"] - orders["purchase_ts"]).dt.total_seconds() / 86400.0
    orders["late_days"] = (orders["delivered_ts"] - orders["estimated_ts"]).dt.total_seconds() / 86400.0
    orders["is_late"] = np.where(
        orders["is_delivered"].eq(1) & orders["estimated_ts"].notna() & orders["delivered_ts"].notna(),
        (orders["delivered_ts"] > orders["estimated_ts"]).astype(int),
        np.nan,
    )
    orders["has_review"] = orders["has_review"].astype(int)
    orders["review_score"] = pd.to_numeric(orders["review_score"], errors="coerce")
    orders["is_low_review"] = np.where(orders["review_score"].notna(), (orders["review_score"] <= 2).astype(float), np.nan)
    orders["is_high_review"] = np.where(orders["review_score"].notna(), (orders["review_score"] >= 4).astype(float), np.nan)
    orders["same_state"] = (orders["customer_state"] == orders["main_seller_state"]).astype(float)
    orders["same_state"] = np.where(orders["main_seller_state"].notna(), orders["same_state"], np.nan)
    orders["freight_share"] = orders["total_freight"] / orders["gmv"].replace(0, np.nan)
    orders["log_price"] = np.log1p(orders["total_price"].fillna(0).clip(lower=0))
    orders["log_freight"] = np.log1p(orders["total_freight"].fillna(0).clip(lower=0))
    orders["purchase_month_idx"] = (orders["purchase_ts"].dt.year - 2016) * 12 + orders["purchase_ts"].dt.month

    PROCESSED.mkdir(parents=True, exist_ok=True)
    orders.to_parquet(PROCESSED / "orders_master.parquet", index=False)
    items.to_parquet(PROCESSED / "order_items_enriched.parquet", index=False)
    summary = {
        "orders": int(len(orders)),
        "items": int(len(items)),
        "customers": int(orders["customer_unique_id"].nunique()),
        "sellers": int(orders["main_seller_id"].dropna().nunique()),
        "date_min": str(orders["purchase_ts"].min()),
        "date_max": str(orders["purchase_ts"].max()),
        "gmv_items": round(float(items["line_total"].sum()), 2),
        "gmv_orders_valid": round(float(orders.loc[orders["is_valid_gmv"].eq(1), "gmv"].fillna(0).sum()), 2),
        "delivered_orders": int(orders["is_delivered"].sum()),
        "late_orders": int(orders["is_late"].fillna(0).sum()),
        "late_rate_delivered": round(float(orders.loc[orders["is_delivered"].eq(1), "is_late"].mean()), 5),
        "review_coverage_delivered": round(float(orders.loc[orders["is_delivered"].eq(1), "review_score"].notna().mean()), 4),
        "reviews_deduplicated": int(orders["review_score"].notna().sum()),
    }
    (PROCESSED / "prepare_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


if __name__ == "__main__":
    build_datasets()
