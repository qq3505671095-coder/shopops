"""Temporal drift attribution, rolling retraining, and calibration experiments for ShopOps.

This module evaluates alternatives to the committed static LightGBM ranking model
on the exact same out-of-time window (2018-04 to 2018-08) without changing the
default queue score unless the dual-gate criteria are satisfied and recorded in an ADR.
"""

from __future__ import annotations

import json
import warnings

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .config import DOCS, PROCESSED, load_config

warnings.filterwarnings("ignore")

CAT_COLS = ["customer_state", "main_seller_state", "main_category", "primary_payment_type"]
NUM_COLS = [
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


def _round(value, digits=4):
    if value is None or pd.isna(value):
        return None
    return round(float(value), digits)


def _metrics(y_true, p):
    y = np.asarray(y_true, dtype=int)
    pr = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    n = len(y)
    top_n = max(1, int(round(n * 0.20)))
    order = np.argsort(-pr, kind="mergesort")
    captured = int(y[order[:top_n]].sum())
    total_late = int(y.sum())
    precision = captured / top_n if top_n else 0.0
    late_rate = float(y.mean()) if n else 0.0
    return {
        "n": int(n),
        "late_orders": total_late,
        "late_rate": _round(late_rate, 4),
        "mean_pred": _round(float(pr.mean()), 4),
        "auc": _round(roc_auc_score(y, pr), 4) if len(np.unique(y)) > 1 else None,
        "pr_auc": _round(average_precision_score(y, pr), 4) if len(np.unique(y)) > 1 else None,
        "brier": _round(brier_score_loss(y, pr), 5),
        "log_loss": _round(log_loss(y, pr, labels=[0, 1]), 5),
        "top20_capture": _round(captured / total_late, 4) if total_late else None,
        "top20_precision": _round(precision, 4),
        "top20_lift": _round(precision / late_rate, 2) if late_rate else None,
    }


def _logit(p):
    pr = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(pr / (1.0 - pr))


def _fit_platt(val_p, val_y, test_p):
    lr = LogisticRegression(C=1.0, solver="lbfgs")
    lr.fit(_logit(val_p).reshape(-1, 1), np.asarray(val_y, dtype=int))
    return lr.predict_proba(_logit(test_p).reshape(-1, 1))[:, 1]


def _fit_isotonic(val_p, val_y, test_p):
    iso = IsotonicRegression(out_of_bounds="clip", y_min=1e-4, y_max=1 - 1e-4)
    iso.fit(np.asarray(val_p, dtype=float), np.asarray(val_y, dtype=float))
    return iso.predict(np.asarray(test_p, dtype=float))


def _add_time_safe_seller_history(orders: pd.DataFrame, prior_strength: float) -> pd.DataFrame:
    d = orders[orders["is_delivered"].eq(1) & orders["is_late"].notna()].sort_values("purchase_ts").copy()
    d["is_late_int"] = d["is_late"].astype(int)
    d["month"] = pd.to_datetime(d["purchase_ts"]).dt.strftime("%Y-%m")
    # Expanding global prior estimated causally with a soft initial burn-in
    d["seller_hist_late_rate"] = np.nan
    d["seller_hist_orders"] = 0.0
    prior = float(d["is_late_int"].mean())
    counts: dict[str, int] = {}
    lates: dict[str, int] = {}
    hist_rates = np.empty(len(d), dtype=np.float64)
    hist_orders = np.empty(len(d), dtype=np.float64)
    for pos, (sid, late_v) in enumerate(zip(d["main_seller_id"].to_numpy(), d["is_late_int"].to_numpy())):
        if pd.isna(sid):
            hist_rates[pos] = prior
            hist_orders[pos] = 0.0
            continue
        n = counts.get(sid, 0)
        l = lates.get(sid, 0)
        hist_rates[pos] = (prior_strength * prior + l) / (prior_strength + n)
        hist_orders[pos] = n
        counts[sid] = n + 1
        lates[sid] = l + int(late_v)
    d["seller_hist_late_rate"] = hist_rates
    d["seller_hist_orders"] = hist_orders
    return d


def _fit_lgb(X_tr, y_tr, X_va, y_va, seed: int):
    model = lgb.LGBMClassifier(
        n_estimators=700,
        learning_rate=0.04,
        num_leaves=31,
        min_child_samples=200,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.8,
        reg_lambda=1.0,
        random_state=seed,
        verbose=-1,
    )
    model.fit(
        X_tr,
        y_tr,
        eval_set=[(X_va, y_va)],
        eval_metric="auc",
        callbacks=[lgb.early_stopping(60, verbose=False)],
        categorical_feature=CAT_COLS,
    )
    return model


def _fit_logit(df_tr, y_tr):
    pipe = Pipeline(
        [
            (
                "pre",
                ColumnTransformer(
                    [
                        ("cat", OneHotEncoder(handle_unknown="ignore"), CAT_COLS),
                        ("num", StandardScaler(), NUM_COLS),
                    ]
                ),
            ),
            ("clf", LogisticRegression(C=0.3, max_iter=300, solver="lbfgs")),
        ]
    )
    pipe.fit(df_tr[CAT_COLS + NUM_COLS], y_tr)
    return pipe


def _psi(ref_vals, cur_vals, bins=10):
    ref = np.asarray(ref_vals, dtype=float)
    cur = np.asarray(cur_vals, dtype=float)
    ref = ref[np.isfinite(ref)]
    cur = cur[np.isfinite(cur)]
    if len(ref) < 20 or len(cur) < 20:
        return None
    edges = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3:
        return None
    edges[0] = -np.inf
    edges[-1] = np.inf
    rp = np.histogram(ref, bins=edges)[0] / len(ref)
    cp = np.histogram(cur, bins=edges)[0] / len(cur)
    rp = np.clip(rp, 1e-4, 1.0)
    cp = np.clip(cp, 1e-4, 1.0)
    return _round(np.sum((cp - rp) * np.log(cp / rp)), 4)


def _feature_drift(train_df: pd.DataFrame, prev_df: pd.DataFrame, aug_df: pd.DataFrame):
    cols = [
        ("estimated_days", "承诺送达天数"),
        ("seller_hist_late_rate", "卖家历史迟到率"),
        ("seller_hist_orders", "卖家历史订单数"),
        ("same_state", "是否同州"),
        ("log_price", "对数价格"),
        ("log_freight", "对数运费"),
        ("freight_share", "运费占比"),
        ("item_count", "商品件数"),
        ("seller_count", "卖家数"),
    ]
    rows = []
    for col, label in cols:
        t_mean = float(train_df[col].mean())
        p_mean = float(prev_df[col].mean())
        a_mean = float(aug_df[col].mean())
        pooled_sd = float(np.sqrt(0.5 * (train_df[col].var(ddof=0) + aug_df[col].var(ddof=0)))) or 1.0
        rows.append(
            {
                "feature": col,
                "label": label,
                "train_mean": _round(t_mean, 4),
                "prev_window_mean": _round(p_mean, 4),
                "aug_mean": _round(a_mean, 4),
                "smd_aug_vs_train": _round((a_mean - t_mean) / pooled_sd, 3),
                "psi_aug_vs_train": _psi(train_df[col], aug_df[col]),
            }
        )
    rows.sort(key=lambda r: abs(r["smd_aug_vs_train"] or 0), reverse=True)
    return rows


def run_diagnostics():
    cfg = load_config()
    seed = int(cfg["analysis"]["random_state"])
    orders = pd.read_parquet(PROCESSED / "orders_master.parquet")
    pred_existing = pd.read_csv(PROCESSED / "risk_test_predictions.csv")
    d = _add_time_safe_seller_history(orders, float(cfg["analysis"]["seller_prior_strength"]))

    for c in CAT_COLS:
        d[c] = d[c].fillna("unknown").astype(str).astype("category")
    d[NUM_COLS] = d[NUM_COLS].apply(pd.to_numeric, errors="coerce").fillna(0.0)
    d_lin = d.copy()
    for c in CAT_COLS:
        d_lin[c] = d_lin[c].astype(str)

    split_ts = pd.Timestamp(cfg["analysis"]["train_end"])
    train_all = d[d["purchase_ts"] < split_ts]
    test_all = d[d["purchase_ts"] >= split_ts].copy()
    test_months = sorted(test_all["month"].unique().tolist())

    # 1. Static LightGBM + Platt / Isotonic calibrated on last 15% of train
    val_cut = int(len(train_all) * 0.85)
    tr_idx, va_idx = train_all.index[:val_cut], train_all.index[val_cut:]
    X_all = d[CAT_COLS + NUM_COLS]
    y_all = d["is_late_int"]
    static_model = _fit_lgb(X_all.loc[tr_idx], y_all.loc[tr_idx], X_all.loc[va_idx], y_all.loc[va_idx], seed)
    va_pred_static = static_model.predict_proba(X_all.loc[va_idx])[:, 1]
    te_pred_static = static_model.predict_proba(X_all.loc[test_all.index])[:, 1]

    # Reconcile against committed risk_test_predictions.csv
    check_map = dict(zip(pred_existing["order_id"], pred_existing["pred_late_prob"]))
    existing_aligned = test_all["order_id"].map(check_map).to_numpy()
    te_baseline = test_all["seller_hist_late_rate"].to_numpy()
    te_y = test_all["is_late_int"].to_numpy()

    preds = {
        "baseline_seller_history": te_baseline,
        "lgb_static_raw": existing_aligned,
        "lgb_static_platt": _fit_platt(va_pred_static, y_all.loc[va_idx], te_pred_static),
        "lgb_static_isotonic": _fit_isotonic(va_pred_static, y_all.loc[va_idx], te_pred_static),
        "lgb_rolling_raw": np.zeros(len(test_all)),
        "lgb_rolling_platt": np.zeros(len(test_all)),
        "lgb_rolling_isotonic": np.zeros(len(test_all)),
        "logit_rolling": np.zeros(len(test_all)),
    }

    # 2. Expanding-window monthly rolling retrain (strictly prior months only)
    for m_str in test_months:
        m_start = pd.Timestamp(f"{m_str}-01")
        tr_win = d[d["purchase_ts"] < m_start]
        tr_lin = d_lin[d_lin["purchase_ts"] < m_start]
        te_mask = (test_all["month"] == m_str).to_numpy()
        te_idx = test_all.index[te_mask]
        vc = int(len(tr_win) * 0.85)
        r_tr, r_va = tr_win.index[:vc], tr_win.index[vc:]
        rm = _fit_lgb(X_all.loc[r_tr], y_all.loc[r_tr], X_all.loc[r_va], y_all.loc[r_va], seed)
        r_va_p = rm.predict_proba(X_all.loc[r_va])[:, 1]
        r_te_p = rm.predict_proba(X_all.loc[te_idx])[:, 1]
        preds["lgb_rolling_raw"][te_mask] = r_te_p
        preds["lgb_rolling_platt"][te_mask] = _fit_platt(r_va_p, y_all.loc[r_va], r_te_p)
        preds["lgb_rolling_isotonic"][te_mask] = _fit_isotonic(r_va_p, y_all.loc[r_va], r_te_p)
        lm = _fit_logit(tr_lin, y_all.loc[tr_lin.index])
        preds["logit_rolling"][te_mask] = lm.predict_proba(d_lin.loc[te_idx, CAT_COLS + NUM_COLS])[:, 1]

    labels = {
        "baseline_seller_history": "卖家历史基线",
        "lgb_static_raw": "现行 LightGBM（静态·未校准）",
        "lgb_static_platt": "静态 LightGBM + Platt 校准",
        "lgb_static_isotonic": "静态 LightGBM + Isotonic 校准",
        "lgb_rolling_raw": "月度滚动 LightGBM（未校准）",
        "lgb_rolling_platt": "月度滚动 LightGBM + Platt 校准",
        "lgb_rolling_isotonic": "月度滚动 LightGBM + Isotonic 校准",
        "logit_rolling": "月度滚动逻辑回归（L2 C=0.3）",
    }

    base_all = _metrics(te_y, preds["baseline_seller_history"])
    raw_all = _metrics(te_y, preds["lgb_static_raw"])
    aug_mask = (test_all["month"] == "2018-08").to_numpy()
    base_aug = _metrics(te_y[aug_mask], preds["baseline_seller_history"][aug_mask])
    raw_aug = _metrics(te_y[aug_mask], preds["lgb_static_raw"][aug_mask])

    comparison = []
    for key, arr in preds.items():
        overall = _metrics(te_y, arr)
        by_month = []
        for m_str in test_months:
            mm = (test_all["month"] == m_str).to_numpy()
            row = _metrics(te_y[mm], arr[mm])
            row["month"] = m_str
            by_month.append(row)
        aug_m = next(r for r in by_month if r["month"] == "2018-08")
        ranking_ok = bool(
            overall["auc"] >= raw_all["auc"] - 0.002
            and overall["top20_capture"] >= raw_all["top20_capture"] - 0.005
        )
        prob_ok = bool(
            overall["brier"] < raw_all["brier"]
            and overall["log_loss"] < raw_all["log_loss"]
            and overall["brier"] <= base_all["brier"]
            and overall["log_loss"] <= base_all["log_loss"]
        )
        aug_ok = bool(
            aug_m["auc"] > raw_aug["auc"]
            and aug_m["auc"] >= base_aug["auc"]
            and aug_m["top20_lift"] >= 1.0
        )
        is_candidate = key not in ("baseline_seller_history", "lgb_static_raw")
        comparison.append(
            {
                "id": key,
                "label": labels[key],
                "is_default": key == "lgb_static_raw",
                "overall": overall,
                "aug": aug_m,
                "by_month": by_month,
                "dual_gate": {
                    "ranking_ok": ranking_ok,
                    "prob_error_ok": prob_ok,
                    "aug_ok": aug_ok,
                    "passes": bool(is_candidate and ranking_ok and prob_ok and aug_ok),
                },
            }
        )

    # Monthly drift diagnostics (especially explaining why 2018-08 broke down)
    monthly_drift = []
    for m_str in test_months:
        sub = test_all[test_all["month"] == m_str]
        mm = (test_all["month"] == m_str).to_numpy()
        raw_m = _metrics(te_y[mm], preds["lgb_static_raw"][mm])
        base_m = _metrics(te_y[mm], preds["baseline_seller_history"][mm])
        monthly_drift.append(
            {
                "month": m_str,
                "orders": int(len(sub)),
                "late_orders": int(sub["is_late_int"].sum()),
                "late_rate": _round(sub["is_late_int"].mean(), 4),
                "mean_pred": raw_m["mean_pred"],
                "pred_over_actual": _round(raw_m["mean_pred"] / max(raw_m["late_rate"], 1e-6), 2),
                "auc": raw_m["auc"],
                "baseline_auc": base_m["auc"],
                "brier": raw_m["brier"],
                "log_loss": raw_m["log_loss"],
                "top20_lift": raw_m["top20_lift"],
                "mean_estimated_days": _round(sub["estimated_days"].mean(), 2),
                "mean_actual_days": _round(sub["delivery_days"].mean(), 2),
                "p90_actual_days": _round(sub["delivery_days"].quantile(0.90), 2),
                "new_seller_share": _round((sub["seller_hist_orders"] == 0).mean(), 4),
                "same_state_share": _round(sub["same_state"].mean(), 4),
                "mean_seller_hist_late_rate": _round(sub["seller_hist_late_rate"].mean(), 4),
                "mean_log_price": _round(sub["log_price"].mean(), 3),
                "max_purchase_date": str(pd.to_datetime(sub["purchase_ts"]).max())[:10],
            }
        )

    prev_win = test_all[test_all["month"] != "2018-08"]
    aug_win = test_all[test_all["month"] == "2018-08"]
    drift_features = _feature_drift(train_all, prev_win, aug_win)

    any_pass = any(c["dual_gate"]["passes"] for c in comparison)
    payload = {
        "window": {
            "train_end": cfg["analysis"]["train_end"],
            "test_months": test_months,
            "test_rows": int(len(test_all)),
        },
        "dual_gate_rule": "新方案须同时满足：(1) 全窗口 AUC 退化 ≤ 0.002 且 top-20% 捕获退化 ≤ 0.005；(2) 全窗口 Brier/log loss 同时优于现行模型且不差于卖家历史基线；(3) 2018-08 AUC 高于现行模型且不低于基线、Lift ≥ 1.0。全部满足且新增 ADR 后才切换默认。",
        "switch_recommended": bool(any_pass),
        "default_kept": "lgb_static_raw" if not any_pass else None,
        "comparison": comparison,
        "monthly_drift": monthly_drift,
        "feature_drift_aug_vs_train": drift_features,
    }
    PROCESSED.mkdir(parents=True, exist_ok=True)
    (PROCESSED / "risk_diagnostics.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (DOCS / "data" / "risk_diagnostics.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({
        "switch_recommended": payload["switch_recommended"],
        "models": [
            {
                "id": c["id"],
                "auc": c["overall"]["auc"],
                "brier": c["overall"]["brier"],
                "ll": c["overall"]["log_loss"],
                "cap20": c["overall"]["top20_capture"],
                "aug_auc": c["aug"]["auc"],
                "aug_lift": c["aug"]["top20_lift"],
                "gate": c["dual_gate"],
            }
            for c in comparison
        ],
    }, ensure_ascii=False, indent=2))
    return payload


if __name__ == "__main__":
    run_diagnostics()
