"""ShopOps analyses: KPIs, cohorts/RFM, delivery experience and late-risk prioritisation."""

from __future__ import annotations

import json
import warnings

import lightgbm as lgb
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .config import PROCESSED, load_config

warnings.filterwarnings("ignore")


def _round(v, n=4):
    try:
        if pd.isna(v):
            return None
        return round(float(v), n)
    except Exception:
        return v


def _month_index(month_str: str) -> int:
    y, m = month_str.split("-")
    return int(y) * 12 + (int(m) - 1)


def _month_diff(a: str, b: str) -> int:
    return _month_index(a) - _month_index(b)


def build_kpis(orders: pd.DataFrame, cfg: dict):
    valid = orders[orders["is_valid_gmv"].eq(1)]
    delivered = orders[orders["is_delivered"].eq(1)]
    reviewed = delivered[delivered["review_score"].notna()]
    cust = orders.groupby("customer_unique_id").agg(orders=("order_id", "count"))
    repeat_customers = int((cust["orders"] > 1).sum())
    summary = {
        "orders": int(len(orders)),
        "valid_orders": int(len(valid)),
        "gmv": _round(valid["gmv"].fillna(0).sum(), 2),
        "aov": _round(valid["gmv"].sum() / max(len(valid), 1), 2),
        "delivered_orders": int(len(delivered)),
        "canceled_rate": _round(orders["is_canceled"].mean(), 4),
        "late_orders": int(delivered["is_late"].fillna(0).sum()),
        "late_rate": _round(delivered["is_late"].mean(), 4),
        "avg_review": _round(reviewed["review_score"].mean(), 3),
        "low_review_rate": _round(reviewed["is_low_review"].mean(), 4),
        "high_review_rate": _round(reviewed["is_high_review"].mean(), 4),
        "avg_delivery_days": _round(delivered["delivery_days"].mean(), 2),
        "on_time_avg_delivery_days": _round(delivered.loc[delivered["is_late"].eq(0), "delivery_days"].mean(), 2),
        "late_avg_delivery_days": _round(delivered.loc[delivered["is_late"].eq(1), "delivery_days"].mean(), 2),
        "avg_estimated_days": _round(orders["estimated_days"].mean(), 2),
        "customers": int(orders["customer_unique_id"].nunique()),
        "repeat_customers": repeat_customers,
        "repeat_rate": _round(repeat_customers / max(orders["customer_unique_id"].nunique(), 1), 4),
        "late_rate_on_time_base": _round(delivered["is_late"].mean(), 4),
    }
    # Monthly series
    rows = []
    for month, g in orders.groupby("purchase_month"):
        gv = g[g["is_valid_gmv"].eq(1)]
        gd = g[g["is_delivered"].eq(1)]
        gr = gd[gd["review_score"].notna()]
        rows.append(
            {
                "month": month,
                "orders": int(len(g)),
                "valid_orders": int(len(gv)),
                "gmv": _round(gv["gmv"].fillna(0).sum(), 2),
                "aov": _round(gv["gmv"].sum() / max(len(gv), 1), 2),
                "canceled_rate": _round(g["is_canceled"].mean(), 4),
                "delivered_orders": int(len(gd)),
                "late_rate": _round(gd["is_late"].mean(), 4),
                "avg_delivery_days": _round(gd["delivery_days"].mean(), 2),
                "avg_review": _round(gr["review_score"].mean(), 3),
                "low_review_rate": _round(gr["is_low_review"].mean(), 4),
                "is_complete": int(cfg["analysis"]["complete_month_start"] <= month <= cfg["analysis"]["complete_month_end"]),
            }
        )
    monthly = pd.DataFrame(rows).sort_values("month")
    monthly.to_csv(PROCESSED / "monthly_kpis.csv", index=False, encoding="utf-8")

    # Category & state tables (delivered orders, latest review per order)
    cat = (
        orders[orders["is_delivered"].eq(1) & orders["main_category"].notna()]
        .groupby("main_category")
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            late_rate=("is_late", "mean"),
            avg_review=("review_score", "mean"),
            low_review_rate=("is_low_review", "mean"),
            avg_delivery_days=("delivery_days", "mean"),
            avg_freight=("total_freight", "mean"),
            avg_freight_share=("freight_share", "mean"),
        )
        .reset_index()
        .sort_values("gmv", ascending=False)
    )
    cat["gmv_share"] = cat["gmv"] / cat["gmv"].sum()
    cat.to_csv(PROCESSED / "category_stats.csv", index=False, encoding="utf-8")

    state = (
        orders[orders["is_delivered"].eq(1) & orders["customer_state"].notna()]
        .groupby("customer_state")
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            late_rate=("is_late", "mean"),
            avg_review=("review_score", "mean"),
            low_review_rate=("is_low_review", "mean"),
            avg_delivery_days=("delivery_days", "mean"),
            avg_freight=("total_freight", "mean"),
        )
        .reset_index()
        .sort_values("orders", ascending=False)
    )
    state.to_csv(PROCESSED / "state_stats.csv", index=False, encoding="utf-8")
    return summary, monthly, cat, state


def build_sellers(orders: pd.DataFrame, cfg: dict):
    d = orders[orders["is_delivered"].eq(1) & orders["main_seller_id"].notna()].copy()
    s = (
        d.groupby(["main_seller_id", "main_seller_state"])
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            late_rate=("is_late", "mean"),
            avg_review=("review_score", "mean"),
            low_review_rate=("is_low_review", "mean"),
            avg_delivery_days=("delivery_days", "mean"),
        )
        .reset_index()
        .rename(columns={"main_seller_id": "seller_id", "main_seller_state": "seller_state"})
    )
    active = s[s["orders"] >= cfg["analysis"]["min_seller_orders"]].copy()
    gmv_q75 = active["gmv"].quantile(0.75)
    late_q75 = active["late_rate"].quantile(0.75)
    active["high_scale"] = active["gmv"] >= gmv_q75
    active["high_late"] = active["late_rate"] >= late_q75
    active["quadrant"] = np.select(
        [active["high_scale"] & active["high_late"], active["high_scale"] & ~active["high_late"], ~active["high_scale"] & active["high_late"]],
        ["重点治理（规模大·迟到高）", "标杆（规模大·迟到低）", "观察（规模小·迟到高）"],
        default="其他（规模小·迟到低）",
    )
    active = active.sort_values("gmv", ascending=False)
    active.to_csv(PROCESSED / "seller_stats.csv", index=False, encoding="utf-8")
    thresholds = {
        "active_sellers": int(len(active)),
        "min_orders": cfg["analysis"]["min_seller_orders"],
        "gmv_q75": _round(gmv_q75, 2),
        "late_q75": _round(late_q75, 4),
    }
    quadrant_counts = active["quadrant"].value_counts().to_dict()
    top_sellers = active.head(40).copy()
    for c in ["gmv", "late_rate", "avg_review", "low_review_rate", "avg_delivery_days"]:
        top_sellers[c] = top_sellers[c].astype(float).round(4)
    return thresholds, quadrant_counts, top_sellers


def build_customers(orders: pd.DataFrame):
    order_level = orders[orders["is_valid_gmv"].eq(1)].copy()
    cust = order_level.groupby("customer_unique_id").agg(
        first_month=("purchase_month", "min"),
        last_month=("purchase_month", "max"),
        orders=("order_id", "count"),
        gmv=("gmv", "sum"),
        last_purchase=("purchase_ts", "max"),
    )
    snapshot = orders["purchase_ts"].max()
    cust["recency"] = (snapshot - cust["last_purchase"]).dt.days
    # Monthly acquisition cohorts and repeat-purchase curves (calendar-month retention)
    monthly_active = order_level.groupby(["customer_unique_id", "purchase_month"]).size().reset_index(name="n")
    monthly_active["cohort_month"] = monthly_active["customer_unique_id"].map(cust["first_month"])
    max_month = orders["purchase_month"].max()
    cohorts = []
    cohort_sizes = cust["first_month"].value_counts()
    for cohort in sorted(cohort_sizes.index):
        size = int(cohort_sizes[cohort])
        if size < 100:
            continue
        members = set(cust.index[cust["first_month"] == cohort])
        sub = monthly_active[monthly_active["customer_unique_id"].isin(members)]
        for offset in range(0, 13):
            target_idx = _month_index(cohort) + offset
            target = str(target_idx // 12).zfill(4) + "-" + str(target_idx % 12 + 1).zfill(2)
            if target > max_month:
                break
            active_n = int(sub.loc[sub["purchase_month"] == target, "customer_unique_id"].nunique())
            cohorts.append(
                {
                    "cohort_month": cohort,
                    "cohort_size": size,
                    "offset": offset,
                    "active_customers": active_n,
                    "retention": round(active_n / size, 5),
                    "observed": 1,
                }
            )
    cohort_df = pd.DataFrame(cohorts)
    cohort_df.to_csv(PROCESSED / "cohort_retention.csv", index=False, encoding="utf-8")

    # RFM (quintile scores; frequency handled with rank to break ties)
    rfm = cust.copy()
    rfm["R"] = pd.qcut(rfm["recency"].rank(method="first"), 5, labels=[5, 4, 3, 2, 1]).astype(int)
    rfm["F"] = pd.qcut(rfm["orders"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    rfm["M"] = pd.qcut(rfm["gmv"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)

    def segment(r):
        if r["R"] >= 4 and r["F"] >= 3 and r["M"] >= 4:
            return "重要价值"
        if r["R"] >= 4 and r["F"] >= 2:
            return "潜力/复购"
        if r["R"] >= 4 and r["F"] <= 1 and r["M"] >= 3:
            return "高客单新客"
        if r["R"] <= 2 and r["F"] >= 2:
            return "流失预警"
        return "一次性/沉睡"

    rfm["segment"] = rfm.apply(segment, axis=1)
    seg = (
        rfm.groupby("segment")
        .agg(
            customers=("orders", "size"),
            share=("orders", lambda s: len(s) / len(rfm)),
            gmv=("gmv", "sum"),
            avg_orders=("orders", "mean"),
            avg_gmv=("gmv", "mean"),
            avg_recency_days=("recency", "mean"),
        )
        .reset_index()
        .sort_values("gmv", ascending=False)
    )
    seg["gmv_share"] = seg["gmv"] / seg["gmv"].sum()
    seg.to_csv(PROCESSED / "rfm_segments.csv", index=False, encoding="utf-8")
    return cust, cohort_df, seg


def build_delivery_effect(orders: pd.DataFrame):
    d = orders[
        orders["is_delivered"].eq(1)
        & orders["review_score"].notna()
        & orders["is_late"].notna()
        & orders["main_category"].notna()
        & orders["customer_state"].notna()
        & orders["main_seller_state"].notna()
    ].copy()
    d["late"] = d["is_late"].astype(int)
    d["low_review"] = (d["review_score"] <= 2).astype(int)
    d["state_s"] = d["customer_state"].astype(str)
    d["seller_state_s"] = d["main_seller_state"].astype(str)
    d["cat_s"] = d["main_category"].astype(str)
    d["month_s"] = d["purchase_month"].astype(str)
    d["same_state_f"] = d["same_state"].fillna(0).astype(int)
    d["installments_f"] = d["max_installments"].fillna(1).astype(float)
    d["item_count_f"] = d["item_count"].fillna(1).astype(float)
    d["estimated_days_f"] = d["estimated_days"].astype(float)
    d["log_price_f"] = d["log_price"].astype(float)
    d["log_freight_f"] = d["log_freight"].astype(float)
    controls = "log_price_f + log_freight_f + estimated_days_f + same_state_f + item_count_f + installments_f + C(state_s) + C(seller_state_s) + C(cat_s) + C(month_s)"
    m1 = smf.ols(f"review_score ~ late + {controls}", data=d).fit(cov_type="HC1")
    m2 = smf.ols(f"low_review ~ late + {controls}", data=d).fit(cov_type="HC1")
    def pack(res, name):
        beta = float(res.params["late"])
        lo, hi = res.conf_int().loc["late"].tolist()
        return {
            "model": name,
            "coef": _round(beta, 4),
            "se": _round(res.bse["late"], 4),
            "ci_low": _round(lo, 4),
            "ci_high": _round(hi, 4),
            "p_value": float(res.pvalues["late"]),
            "n": int(res.nobs),
            "r2": _round(res.rsquared, 4),
            "controls": "price, freight, estimated days, same-state, item count, installments, customer state, seller state, category, month",
        }
    desc = {
        "n": int(len(d)),
        "late_n": int(d["late"].sum()),
        "on_time_n": int((1 - d["late"]).sum()),
        "late_share": _round(d["late"].mean(), 4),
        "on_time": {
            "avg_review": _round(d.loc[d["late"].eq(0), "review_score"].mean(), 3),
            "low_review_rate": _round(d.loc[d["late"].eq(0), "low_review"].mean(), 4),
            "avg_delivery_days": _round(d.loc[d["late"].eq(0), "delivery_days"].mean(), 2),
        },
        "late": {
            "avg_review": _round(d.loc[d["late"].eq(1), "review_score"].mean(), 3),
            "low_review_rate": _round(d.loc[d["late"].eq(1), "low_review"].mean(), 4),
            "avg_delivery_days": _round(d.loc[d["late"].eq(1), "delivery_days"].mean(), 2),
            "avg_late_days": _round(d.loc[d["late"].eq(1), "late_days"].mean(), 2),
        },
        "unadjusted_review_diff": _round(d.loc[d["late"].eq(1), "review_score"].mean() - d.loc[d["late"].eq(0), "review_score"].mean(), 4),
        "unadjusted_low_review_diff": _round(d.loc[d["late"].eq(1), "low_review"].mean() - d.loc[d["late"].eq(0), "low_review"].mean(), 4),
    }
    # Propensity-score stratification robustness (10 strata by late propensity)
    ps_cat = ["state_s", "seller_state_s", "cat_s", "month_s"]
    ps_num = ["log_price_f", "log_freight_f", "estimated_days_f", "same_state_f", "item_count_f", "installments_f"]
    ps_pipe = Pipeline(
        [
            (
                "pre",
                ColumnTransformer(
                    [
                        ("cat", OneHotEncoder(handle_unknown="ignore"), ps_cat),
                        ("num", StandardScaler(), ps_num),
                    ]
                ),
            ),
            ("clf", LogisticRegression(max_iter=300, solver="lbfgs", n_jobs=-1)),
        ]
    )
    ps_pipe.fit(d[ps_cat + ps_num], d["late"])
    d["ps"] = ps_pipe.predict_proba(d[ps_cat + ps_num])[:, 1]
    d["stratum"] = pd.qcut(d["ps"].rank(method="first"), 10, labels=False)
    def stratified(y):
        est = 0.0
        var = 0.0
        used = 0
        weights = 0.0
        for _, g in d.groupby("stratum"):
            t = g[g["late"].eq(1)][y]
            c = g[g["late"].eq(0)][y]
            if len(t) == 0 or len(c) == 0:
                continue
            w = len(g) / len(d)
            est += w * (t.mean() - c.mean())
            var += (w ** 2) * (t.var(ddof=1) / len(t) if len(t) > 1 else 0.0) + (w ** 2) * (c.var(ddof=1) / len(c) if len(c) > 1 else 0.0)
            weights += w
            used += len(g)
        est = est / weights if weights else float("nan")
        se = float(np.sqrt(var)) / weights if weights else float("nan")
        return {
            "estimate": _round(est, 4),
            "se": _round(se, 4),
            "ci_low": _round(est - 1.96 * se, 4),
            "ci_high": _round(est + 1.96 * se, 4),
            "n": int(used),
            "strata": 10,
        }
    psm = {
        "review_score": stratified("review_score"),
        "low_review": stratified("low_review"),
        "interpretation": "10 个倾向得分分层内的加权差；控制变量同回归模型，仍为观察性关联。",
    }
    # Late/review by state and category
    by_state = (
        d.groupby("customer_state")
        .agg(orders=("order_id", "count"), late_rate=("late", "mean"), avg_review=("review_score", "mean"), low_review_rate=("low_review", "mean"), avg_delivery_days=("delivery_days", "mean"))
        .reset_index()
        .sort_values("orders", ascending=False)
    )
    by_cat = (
        d.groupby("cat_s")
        .agg(orders=("order_id", "count"), late_rate=("late", "mean"), avg_review=("review_score", "mean"), low_review_rate=("low_review", "mean"), avg_delivery_days=("delivery_days", "mean"))
        .reset_index()
        .rename(columns={"cat_s": "category"})
        .sort_values("orders", ascending=False)
    )
    by_state.to_csv(PROCESSED / "delivery_by_state.csv", index=False, encoding="utf-8")
    by_cat.to_csv(PROCESSED / "delivery_by_category.csv", index=False, encoding="utf-8")
    result = {
        "descriptive": desc,
        "regression": {"review_score": pack(m1, "OLS · 评分（1–5）"), "low_review": pack(m2, "OLS · 1–2 星概率（线性概率模型）")},
        "propensity_strata": psm,
        "note": "控制客户州、卖家州、品类、价格、运费、承诺时效、件数、分期数和月份；报告的是条件关联，不是随机实验的因果效应。",
    }
    (PROCESSED / "delivery_effect.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result, by_state, by_cat


def build_risk_model(orders: pd.DataFrame, cfg: dict):
    d = orders[orders["is_delivered"].eq(1) & orders["is_late"].notna()].sort_values("purchase_ts").copy()
    d["is_late_int"] = d["is_late"].astype(int)
    d["seller_hist_late_rate"] = np.nan
    d["seller_hist_orders"] = 0.0
    # Time-safe seller history (prior-smoothed, only earlier orders)
    prior = float(d["is_late_int"].mean())
    alpha = float(cfg["analysis"]["seller_prior_strength"])
    counts = {}
    lates = {}
    for idx, row in d.iterrows():
        sid = row["main_seller_id"]
        if pd.isna(sid):
            d.at[idx, "seller_hist_late_rate"] = prior
            continue
        n = counts.get(sid, 0)
        l = lates.get(sid, 0)
        d.at[idx, "seller_hist_late_rate"] = (alpha * prior + l) / (alpha + n)
        d.at[idx, "seller_hist_orders"] = n
        counts[sid] = n + 1
        lates[sid] = l + int(row["is_late_int"])

    cat_cols = ["customer_state", "main_seller_state", "main_category", "primary_payment_type"]
    num_cols = [
        "same_state",
        "log_price",
        "log_freight",
        "freight_share",
        "item_count",
        "seller_count",
        "max_installments",
        "estimated_days",
        "purchase_weekday",
        "purchase_hour",
        "purchase_month_idx",
        "max_weight_g",
        "photos_qty",
        "seller_hist_late_rate",
        "seller_hist_orders",
    ]
    for c in cat_cols:
        d[c] = d[c].fillna("unknown").astype(str).astype("category")
    X = d[cat_cols + num_cols].copy()
    y = d["is_late_int"]
    split = pd.Timestamp(cfg["analysis"]["train_end"])
    train_mask = d["purchase_ts"] < split
    test_mask = ~train_mask
    train = d[train_mask]
    # time-ordered validation slice = last 15% of training rows
    val_split = int(len(train) * 0.85)
    tr_idx = train.index[:val_split]
    va_idx = train.index[val_split:]
    te_idx = d.index[test_mask]
    model = lgb.LGBMClassifier(
        n_estimators=700,
        learning_rate=0.04,
        num_leaves=31,
        min_child_samples=200,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.8,
        reg_lambda=1.0,
        random_state=cfg["analysis"]["random_state"],
        verbose=-1,
    )
    model.fit(
        X.loc[tr_idx],
        y.loc[tr_idx],
        eval_set=[(X.loc[va_idx], y.loc[va_idx])],
        eval_metric="auc",
        callbacks=[lgb.early_stopping(60, verbose=False)],
        categorical_feature=cat_cols,
    )
    p_test = model.predict_proba(X.loc[te_idx])[:, 1]
    y_test = y.loc[te_idx].to_numpy()
    baseline_score = d.loc[te_idx, "seller_hist_late_rate"].fillna(prior).to_numpy()
    def metrics(y_true, p):
        p = np.clip(p, 1e-6, 1 - 1e-6)
        return {
            "auc": round(float(roc_auc_score(y_true, p)), 4),
            "pr_auc": round(float(average_precision_score(y_true, p)), 4),
            "brier": round(float(brier_score_loss(y_true, p)), 5),
            "log_loss": round(float(log_loss(y_true, p)), 5),
            "n": int(len(y_true)),
            "late_rate": round(float(np.mean(y_true)), 4),
        }
    topk = []
    for k in cfg["analysis"]["risk_topk"]:
        kk = max(1, int(round(len(p_test) * k)))
        order = np.argsort(-p_test)
        chosen = order[:kk]
        captured = int(y_test[chosen].sum())
        total_late = int(y_test.sum())
        precision = captured / kk
        topk.append(
            {
                "k": k,
                "selected": int(kk),
                "late_captured": captured,
                "total_late": total_late,
                "capture_rate": round(captured / total_late, 4),
                "precision": round(precision, 4),
                "lift": round(precision / float(np.mean(y_test)), 2),
                "threshold": round(float(p_test[chosen[-1]]), 4),
            }
        )
    dec = pd.DataFrame({"pred": p_test, "y": y_test})
    dec["risk_decile"] = pd.qcut(dec["pred"].rank(method="first", ascending=False), 10, labels=False) + 1
    deciles = (
        dec.groupby("risk_decile")
        .agg(orders=("y", "size"), mean_pred=("pred", "mean"), actual_late_rate=("y", "mean"), late_orders=("y", "sum"))
        .reset_index()
        .sort_values("risk_decile")
    )
    deciles["late_capture_share"] = deciles["late_orders"] / max(int(deciles["late_orders"].sum()), 1)
    booster = model.booster_
    imp = pd.DataFrame({"feature": X.columns, "gain": booster.feature_importance(importance_type="gain")})
    imp["gain_share"] = imp["gain"] / max(imp["gain"].sum(), 1)
    imp = imp.sort_values("gain", ascending=False).head(15)

    pred_df = pd.DataFrame(
        {
            "order_id": d.loc[te_idx, "order_id"].values,
            "purchase_ts": d.loc[te_idx, "purchase_ts"].values,
            "pred_late_prob": p_test,
            "is_late": y_test,
            "seller_hist_late_rate": baseline_score,
        }
    )
    pred_df.to_csv(PROCESSED / "risk_test_predictions.csv", index=False, encoding="utf-8")
    # Retrospective watchlist for 2018-08 (latest full month in the data)
    watch_month = "2018-08"
    wm = pred_df.copy()
    wm["purchase_ts"] = pd.to_datetime(wm["purchase_ts"])
    wm["month"] = wm["purchase_ts"].dt.strftime("%Y-%m")
    wm = wm[wm["month"] == watch_month].sort_values("pred_late_prob", ascending=False)
    merged = wm.head(100).merge(
        orders[["order_id", "customer_state", "main_category", "gmv", "main_seller_state", "estimated_days"]],
        on="order_id",
        how="left",
    )
    watchlist = []
    for r in merged.itertuples():
        watchlist.append(
            {
                "order_id": r.order_id,
                "purchase_date": pd.Timestamp(r.purchase_ts).strftime("%Y-%m-%d"),
                "customer_state": r.customer_state,
                "seller_state": r.main_seller_state,
                "category": r.main_category,
                "gmv": round(float(r.gmv), 2) if pd.notna(r.gmv) else None,
                "estimated_days": round(float(r.estimated_days), 1) if pd.notna(r.estimated_days) else None,
                "risk": round(float(r.pred_late_prob), 4),
                "actual_late": int(r.is_late),
            }
        )
    month_summary = {
        "month": watch_month,
        "orders": int(len(wm)),
        "late_orders": int(wm["is_late"].sum()),
        "late_rate": _round(wm["is_late"].mean(), 4),
        "watchlist_n": 100,
        "top100_late_captured": int(wm.head(100)["is_late"].sum()),
        "top100_capture_rate": _round(wm.head(100)["is_late"].sum() / max(wm["is_late"].sum(), 1), 4),
    }
    result = {
        "split": {"train_end": cfg["analysis"]["train_end"], "train_rows": int(train_mask.sum()), "test_rows": int(test_mask.sum()), "test_start": str(d.loc[te_idx, "purchase_ts"].min()), "test_end": str(d.loc[te_idx, "purchase_ts"].max())},
        "features": {"categorical": cat_cols, "numeric": num_cols, "note": "仅使用下单时点可得的字段与按时间展开的卖家历史迟到率；不使用签收时间、评价等事后字段。"},
        "model": metrics(y_test, p_test),
        "baseline_seller_history": metrics(y_test, baseline_score),
        "topk": topk,
        "deciles": deciles.round(4).to_dict(orient="records"),
        "importance": imp.round(4).to_dict(orient="records"),
        "watchlist": watchlist,
        "watchlist_summary": month_summary,
        "params": {"n_estimators": int(model.best_iteration_ or model.n_estimators), "learning_rate": 0.04, "num_leaves": 31, "min_child_samples": 200},
    }
    (PROCESSED / "risk_model.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result, d


def run_analysis():
    cfg = load_config()
    orders = pd.read_parquet(PROCESSED / "orders_master.parquet")
    items = pd.read_parquet(PROCESSED / "order_items_enriched.parquet")
    kpi, monthly, cat, state = build_kpis(orders, cfg)
    thresholds, quadrant_counts, top_sellers = build_sellers(orders, cfg)
    _, cohort_df, seg = build_customers(orders)
    delivery, by_state, by_cat = build_delivery_effect(orders)
    risk, d = build_risk_model(orders, cfg)
    summary = {
        "kpi": kpi,
        "seller_thresholds": thresholds,
        "seller_quadrants": quadrant_counts,
        "cohort": {
            "cohorts": int(cohort_df["cohort_month"].nunique()),
            "max_offset": int(cohort_df["offset"].max()),
            "repeat_rate": kpi["repeat_rate"],
        },
        "delivery": delivery["descriptive"],
        "risk": {"model": risk["model"], "baseline": risk["baseline_seller_history"], "topk": risk["topk"], "watchlist_summary": risk["watchlist_summary"]},
        "data_quality": {
            "orders_rows": int(len(orders)),
            "items_rows": int(len(items)),
            "gmv_reconciles_items": abs(float(orders["gmv"].fillna(0).sum()) - float(items["line_total"].sum())) < 5.0,
            "items_line_total": round(float(items["line_total"].sum()), 2),
            "orders_gmv_sum": round(float(orders["gmv"].fillna(0).sum()), 2),
            "late_rate_recomputed": bool(abs(float(orders.loc[orders["is_delivered"].eq(1), "is_late"].mean()) - float(kpi["late_rate"])) < 5e-5),
            "review_coverage_delivered": round(float(orders.loc[orders["is_delivered"].eq(1), "review_score"].notna().mean()), 4),
        },
    }
    (PROCESSED / "analysis_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("kpi", "delivery", "risk", "data_quality")}, ensure_ascii=False, indent=2)[:5000])
    return summary


if __name__ == "__main__":
    run_analysis()
