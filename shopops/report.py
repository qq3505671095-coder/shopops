"""Build ShopOps dashboard JSON, Chinese report and README."""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from .config import DOCS, PROCESSED, REPORTS, ROOT, load_config


def _json_safe(obj):
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, float) and (np.isnan(obj) or np.isinf(obj)):
        return None
    return obj


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _aggregate_other(df: pd.DataFrame, key: str, n_top: int, by: str):
    top = df.sort_values(by, ascending=False).head(n_top).copy()
    rest = df.sort_values(by, ascending=False).iloc[n_top:]
    if len(rest):
        weights = rest["orders"].sum()
        other = {"orders": int(weights), "gmv": float(rest["gmv"].sum())}
        for col in ["late_rate", "avg_review", "low_review_rate", "avg_delivery_days", "avg_freight", "avg_freight_share", "gmv_share"]:
            if col in rest.columns:
                other[col] = float((rest[col] * rest["orders"]).sum() / max(weights, 1)) if col != "avg_freight_share" else float((rest[col] * rest["orders"]).sum() / max(weights, 1))
        other[key] = "其他"
        top = pd.concat([top, pd.DataFrame([other])], ignore_index=True)
    return top


def build_site_data():
    cfg = load_config()
    summary = _read_json(PROCESSED / "analysis_summary.json")
    delivery = _read_json(PROCESSED / "delivery_effect.json")
    risk = _read_json(PROCESSED / "risk_model.json")
    monthly = pd.read_csv(PROCESSED / "monthly_kpis.csv")
    cats = pd.read_csv(PROCESSED / "category_stats.csv")
    states = pd.read_csv(PROCESSED / "state_stats.csv")
    sellers = pd.read_csv(PROCESSED / "seller_stats.csv")
    cohorts = pd.read_csv(PROCESSED / "cohort_retention.csv")
    rfm = pd.read_csv(PROCESSED / "rfm_segments.csv")
    by_cat = pd.read_csv(PROCESSED / "delivery_by_category.csv")
    by_state = pd.read_csv(PROCESSED / "delivery_by_state.csv")

    data_dir = DOCS / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    kpi = summary["kpi"]

    # Meta + highlights
    q = summary["seller_quadrants"]
    active_total_gmv = float(sellers["gmv"].sum())
    quad_gmv = sellers.groupby("quadrant")["gmv"].sum().to_dict()
    quad_share = {k: round(float(v) / active_total_gmv, 4) for k, v in quad_gmv.items()}
    top_reg = sellers.sort_values("gmv", ascending=False).query("quadrant == '重点治理（规模大·迟到高）'").head(5)
    top_reg_n = int(q.get("重点治理（规模大·迟到高）", 0))
    reg_share = quad_share.get("重点治理（规模大·迟到高）", 0)
    reg = delivery["regression"]
    risk_top20 = next(t for t in risk["topk"] if abs(t["k"] - 0.20) < 1e-9)
    risk_top10 = next(t for t in risk["topk"] if abs(t["k"] - 0.10) < 1e-9)
    highlights = [
        {
            "kicker": "履约 × 口碑",
            "stat": f"{reg['review_score']['coef']:.2f}",
            "unit": "分（调整后评分差）",
            "title": "迟到不是小事：一单迟到，评分掉 1.7 分",
            "body": (
                f"迟到订单平均评分 {delivery['descriptive']['late']['avg_review']:.2f}，准时订单 "
                f"{delivery['descriptive']['on_time']['avg_review']:.2f}。控制品类、州、价格、运费、承诺时效与月份后，"
                f"迟到仍对应 {reg['review_score']['coef']:.2f} 分（95% CI [{reg['review_score']['ci_low']:.2f}, {reg['review_score']['ci_high']:.2f}]）；"
                f"1–2 星概率高 {reg['low_review']['coef']*100:.1f} 个百分点。"
            ),
        },
        {
            "kicker": "经营基本盘",
            "stat": f"{kpi['gmv']/1e6:.2f}M",
            "unit": "R$ GMV",
            "title": "9.9 万笔订单，8.1% 迟到",
            "body": (
                f"有效 GMV R$ {kpi['gmv']/1e6:.2f}M、客单价 R$ {kpi['aov']:.0f}，交付订单迟到率 {kpi['late_rate']*100:.2f}%，"
                f"平均评价 {kpi['avg_review']:.2f} 分。复购客户仅占 {kpi['repeat_rate']*100:.2f}%——这是一个低复购、拉新驱动的市场。"
            ),
        },
        {
            "kicker": "卖家治理",
            "stat": f"{top_reg_n}",
            "unit": "家重点治理卖家",
            "title": "规模前 25% 且迟到率前 25% 的卖家，占 GMV 的多少？",
            "body": (
                f"在 ≥{cfg['analysis']['min_seller_orders']} 单的 {summary['seller_thresholds']['active_sellers']} 家活跃卖家中，"
                f"{top_reg_n} 家同时落在“高规模 × 高迟到”象限，贡献活跃卖家 GMV 的 {reg_share*100:.1f}%。"
                f"它们是最值得先做履约治理的对象，而不是平均用力。"
            ),
        },
        {
            "kicker": "风险预警",
            "stat": f"{risk_top20['capture_rate']*100:.1f}%",
            "unit": "迟到单被 top-20% 捕获",
            "title": "只盯 20% 的订单，能拦住三分之一的迟到",
            "body": (
                f"用下单时可得信息训练迟到风险模型：AUC {risk['model']['auc']:.3f}（卖家历史基线 {risk['baseline_seller_history']['auc']:.3f}）。"
                f"按预测风险排序，top-10% 订单捕获 {risk_top10['capture_rate']*100:.1f}% 迟到单（lift {risk_top10['lift']:.2f}），"
                f"top-20% 捕获 {risk_top20['capture_rate']*100:.1f}%（lift {risk_top20['lift']:.2f}）。"
            ),
        },
    ]

    kpi_for_site = {
        "orders": kpi["orders"],
        "validOrders": kpi["valid_orders"],
        "gmv": kpi["gmv"],
        "aov": kpi["aov"],
        "deliveredOrders": kpi["delivered_orders"],
        "lateOrders": kpi["late_orders"],
        "lateRate": kpi["late_rate"],
        "avgReview": kpi["avg_review"],
        "lowReviewRate": kpi["low_review_rate"],
        "highReviewRate": kpi["high_review_rate"],
        "avgDeliveryDays": kpi["avg_delivery_days"],
        "customers": kpi["customers"],
        "repeatCustomers": kpi["repeat_customers"],
        "repeatRate": kpi["repeat_rate"],
        "canceledRate": kpi["canceled_rate"],
        "avgEstimatedDays": kpi["avg_estimated_days"],
    }
    meta = {
        "generatedAt": time.strftime("%Y-%m-%d", time.localtime()),
        "title": "ShopOps · 电商经营与履约运营驾驶舱",
        "stats": {
            "orders": kpi["orders"],
            "items": int(summary["data_quality"]["items_rows"]),
            "sellers": int(sellers["seller_id"].nunique()),
            "categories": int(cats["main_category"].nunique()),
            "customers": kpi["customers"],
            "states": int(states["customer_state"].nunique()),
            "dateRange": [str(monthly["month"].min()), str(monthly["month"].max())],
        },
        "kpi": kpi_for_site,
        "highlights": highlights,
        "seller": {
            "thresholds": summary["seller_thresholds"],
            "quadrants": summary["seller_quadrants"],
            "quadrantGmvShare": quad_share,
            "topRegulated": top_reg[["seller_id", "seller_state", "orders", "gmv", "late_rate", "avg_review"]].round(4).to_dict(orient="records"),
        },
        "risk": {
            "auc": risk["model"]["auc"],
            "prAuc": risk["model"]["pr_auc"],
            "baselineAuc": risk["baseline_seller_history"]["auc"],
            "baselinePrAuc": risk["baseline_seller_history"]["pr_auc"],
            "top10Capture": risk_top10["capture_rate"],
            "top20Capture": risk_top20["capture_rate"],
        },
        "method": {
            "gmv": "有效 GMV = 订单状态不为 canceled / unavailable 的订单商品价格 + 运费之和。",
            "late": "迟到 = 实际签收时间晚于平台承诺送达时间；迟到率分母为已签收且承诺时间完整的订单。",
            "review": "同一订单多条评价取最新一条；评分 1–5，低分 = 1–2 星，好评 = 4–5 星。",
            "repeat": "复购客户 = 有效成交订单数 ≥ 2 的 customer_unique_id。",
            "seller": f"活跃卖家 = 已签收订单数 ≥ {cfg['analysis']['min_seller_orders']}；规模线 = 活跃卖家 GMV 的 P75，迟到线 = 活跃卖家迟到率的 P75。",
            "risk": "风险模型只使用下单时点可得特征及按时间展开的卖家历史迟到率；训练集 2018-04-01 之前，测试集之后，不使用签收时间或评价等事后字段。",
            "causal": "迟到与评价的关系使用 OLS + 倾向得分分层控制可观测变量，报告为条件关联而非随机实验的因果效应。",
        },
        "dataQuality": summary["data_quality"],
        "source": {"dataset": cfg["source"]["dataset"], "revision": cfg["source"]["revision"], "license": cfg["source"]["license"]},
    }

    def write(name, obj):
        (data_dir / name).write_text(json.dumps(_json_safe(obj), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    write("meta.json", meta)
    write("monthly.json", monthly.round(4).to_dict(orient="records"))

    cats2 = _aggregate_other(cats.drop(columns=["gmv_share"], errors="ignore"), "main_category", 14, "gmv")
    if "gmv_share" in cats2.columns:
        cats2 = cats2.drop(columns=["gmv_share"])
    states2 = _aggregate_other(states, "customer_state", 14, "orders")
    write(
        "structure.json",
        {
            "categories": cats2.round(4).to_dict(orient="records"),
            "states": states2.round(4).to_dict(orient="records"),
            "categoryCount": int(len(cats)),
            "stateCount": int(len(states)),
            "topCategoryConcentration": {
                "top5": round(float(cats.sort_values("gmv", ascending=False).head(5)["gmv"].sum() / cats["gmv"].sum()), 4),
                "top10": round(float(cats.sort_values("gmv", ascending=False).head(10)["gmv"].sum() / cats["gmv"].sum()), 4),
            },
        },
    )
    sellers_out = sellers.sort_values("gmv", ascending=False).copy()
    write(
        "sellers.json",
        {
            "thresholds": summary["seller_thresholds"],
            "quadrants": summary["seller_quadrants"],
            "quadrantGmvShare": quad_share,
            "sellers": sellers_out[["seller_id", "seller_state", "orders", "gmv", "late_rate", "avg_review", "low_review_rate", "avg_delivery_days", "quadrant"]].round(4).to_dict(orient="records"),
            "activeCount": int(len(sellers)),
            "totalActiveGmv": round(active_total_gmv, 2),
        },
    )
    write(
        "users.json",
        {
            "customers": kpi["customers"],
            "repeatCustomers": kpi["repeat_customers"],
            "repeatRate": kpi["repeat_rate"],
            "retention": cohorts.round(5).to_dict(orient="records"),
            "cohorts": sorted(cohorts["cohort_month"].unique().tolist()),
            "rfm": rfm.round(4).to_dict(orient="records"),
        },
    )
    write(
        "delivery.json",
        {
            "descriptive": delivery["descriptive"],
            "regression": delivery["regression"],
            "propensityStrata": delivery["propensity_strata"],
            "byCategory": by_cat.sort_values("orders", ascending=False).head(20).round(4).to_dict(orient="records"),
            "byState": by_state.sort_values("orders", ascending=False).head(20).round(4).to_dict(orient="records"),
            "note": delivery["note"],
        },
    )
    write(
        "risk.json",
        {
            "split": risk["split"],
            "features": risk["features"],
            "model": risk["model"],
            "baseline": risk["baseline_seller_history"],
            "topk": risk["topk"],
            "deciles": risk["deciles"],
            "importance": risk["importance"],
            "watchlist": risk["watchlist"][:20],
            "watchlistSummary": risk["watchlist_summary"],
            "params": risk["params"],
        },
    )
    return meta, highlights, delivery, risk, summary


def build_report_and_site():
    meta, highlights, delivery, risk, summary = build_site_data()
    cfg = load_config()
    kpi = meta["kpi"]
    reg = delivery["regression"]
    psm = delivery["propensity_strata"]
    top10 = next(t for t in risk["topk"] if abs(t["k"] - 0.10) < 1e-9)
    top20 = next(t for t in risk["topk"] if abs(t["k"] - 0.20) < 1e-9)
    risk20 = meta["risk"]

    # Analysis report
    lines = []
    lines.append("# ShopOps：Olist 电商经营与履约运营分析报告\n")
    lines.append(f"生成日期：{meta['generatedAt']} · 在线看板：https://qq3505671095-coder.github.io/shopops/\n")
    lines.append("## 一页摘要\n")
    for h in highlights:
        lines.append(f"- **{h['title']}**：{h['body']}")
    lines.append("")
    lines.append("## 1. 数据与口径\n")
    lines.append(
        f"数据来自 Olist 巴西电商公开数据（2016-09 至 2018-10）：{kpi['orders']:,} 笔订单、{summary['data_quality']['items_rows']:,} 条订单明细、"
        f"{kpi['customers']:,} 位唯一客户、{meta['stats']['sellers']:,} 家卖家、{meta['stats']['categories']} 个商品品类。"
        "同一订单多条评价取最新一条；原始数据与处理后的 Parquet 均已记录校验信息，仅作非商业作品展示。\n"
    )
    lines.append(
        "- **有效 GMV**：订单状态不为 canceled / unavailable 的商品价格 + 运费之和。\n"
        "- **迟到**：实际签收时间晚于平台承诺送达时间；迟到率分母为已签收且承诺时间完整的订单。\n"
        "- **低分评价**：1–2 星；好评：4–5 星；复购客户：有效成交订单数 ≥ 2 的 customer_unique_id。\n"
        "- **完整月**：2017-01 至 2018-08；2016 年与 2018-09 之后的月份样本不完整，在趋势图中单独标注。\n"
    )
    lines.append("## 2. 经营基本盘\n")
    lines.append(
        f"- 有效 GMV：**R$ {kpi['gmv']:,.2f}**；有效订单 {kpi['validOrders']:,}；客单价 R$ {kpi['aov']:.2f}；取消率 {kpi['canceledRate']*100:.2f}%。\n"
        f"- 已签收订单 {kpi['deliveredOrders']:,}；迟到 {kpi['lateOrders']:,} 单，迟到率 **{kpi['lateRate']*100:.2f}%**；平均签收时长 {kpi['avgDeliveryDays']:.1f} 天（承诺平均 {kpi['avgEstimatedDays']:.1f} 天）。\n"
        f"- 平均评分 **{kpi['avgReview']:.2f}**；低分率 {kpi['lowReviewRate']*100:.2f}%；好评率 {kpi['highReviewRate']*100:.2f}%。\n"
        f"- 客户 {kpi['customers']:,} 位，其中复购客户 {kpi['repeatCustomers']:,}（**{kpi['repeatRate']*100:.2f}%**）——这是一个低复购、拉新驱动的市场，不应套用“高留存”叙事。\n"
    )
    lines.append("## 3. 履约体验：迟到与评价\n")
    d = delivery["descriptive"]
    lines.append(
        f"- 迟到订单平均评分 **{d['late']['avg_review']:.2f}**，准时订单 {d['on_time']['avg_review']:.2f}，未调整差 {d['unadjusted_review_diff']:.2f} 分；"
        f"低分率 {d['late']['low_review_rate']*100:.1f}% vs {d['on_time']['low_review_rate']*100:.1f}%。\n"
        f"- 控制客户州、卖家州、品类、价格、运费、承诺时效、件数、分期数和月份后：迟到与评分 **{reg['review_score']['coef']:.2f} 分**相关"
        f"（95% CI [{reg['review_score']['ci_low']:.2f}, {reg['review_score']['ci_high']:.2f}]，n={reg['review_score']['n']:,}）；"
        f"与 1–2 星概率 **+{reg['low_review']['coef']*100:.1f} 个百分点**相关（95% CI [{reg['low_review']['ci_low']*100:.1f}, {reg['low_review']['ci_high']*100:.1f}]）。\n"
        f"- 倾向得分 10 层分层稳健性：评分差 {psm['review_score']['estimate']:.2f}（95% CI [{psm['review_score']['ci_low']:.2f}, {psm['review_score']['ci_high']:.2f}]），"
        f"低分概率差 +{psm['low_review']['estimate']*100:.1f} 个百分点（95% CI [{psm['low_review']['ci_low']*100:.1f}, {psm['low_review']['ci_high']*100:.1f}]）。\n"
        "- 这类估计仍受未观测混杂影响（例如商品易损性、买家预期等），只能解释为条件关联。\n"
    )
    lines.append("## 4. 晚到风险模型与运营优先级\n")
    lines.append(
        f"- 训练集：2018-04-01 之前（{risk['split']['train_rows']:,} 单）；时间外测试集：之后（{risk['split']['test_rows']:,} 单，迟到率 {risk['model']['late_rate']*100:.2f}%）。\n"
        f"- LightGBM：AUC **{risk['model']['auc']:.3f}**、PR-AUC **{risk['model']['pr_auc']:.3f}**；只用卖家历史迟到率的基线：AUC {risk['baseline_seller_history']['auc']:.3f}、PR-AUC {risk['baseline_seller_history']['pr_auc']:.3f}。\n"
        f"- 只排查预测风险最高的 10% 订单，可捕获 **{top10['capture_rate']*100:.1f}%** 的迟到单（precision {top10['precision']*100:.1f}%，相对整体 lift {top10['lift']:.2f}）；top-20% 捕获 **{top20['capture_rate']*100:.1f}%**（lift {top20['lift']:.2f}）。\n"
        f"- 风险最高十分位的实际迟到率 {risk['deciles'][0]['actual_late_rate']*100:.1f}%，最低十分位仅 {risk['deciles'][-1]['actual_late_rate']*100:.1f}%：排序具有业务区分度，但绝对精度仍有限（AUC {risk['model']['auc']:.2f}），适合用于“排序优先级”而不是自动承诺。\n"
    )
    lines.append("### 运营动作清单（信号 → 动作 → 负责人 → 观察指标）\n")
    lines.append("| 信号 | 动作 | 负责人 | 观察指标 |\n|---|---|---|---|")
    lines.append("| 订单预测迟到风险进入 top-10% | 发货前人工检查 + 提前通知买家新的预计时效 | 履约运营 / 客服 | 迟到率、CNC 咨询量、取消率 |")
    lines.append("| 某卖家连续两周迟到率位于 P75 以上且订单量 ≥ 20 | 与卖家复盘承运商、备货时长与承诺时效，必要时下调承诺 | 商家运营 | 迟到率、低分率、GMV |")
    lines.append("| 某品类迟到率或低分率显著高于整体 | 复核品类运费模板与包装/易损性，调整承诺时长 | 品类运营 | 品类迟到率、评分、退款率 |")
    lines.append("| 迟到订单进入签收后 3 天内 | 自动触发道歉与服务补救（优惠券/退款/换货） | 客服运营 | 1–2 星率、复购率、客服成本 |")
    lines.append("| 高风险订单积压或模型 AUC 连续下滑 | 重新训练模型、检查特征漂移与数据质量 | 数据运营 | AUC、PR-AUC、top-20% 捕获率 |\n")
    lines.append("## 5. 产品与工程\n")
    lines.append(
        "- **看板**：总览、经营结构、用户与复购、履约与口碑、风险与行动、口径六页；全部静态 JSON + 原生 JS，无前端构建依赖。\n"
        "- **SQL**：DuckDB staging → marts（订单、品类、卖家、州）与 15 条业务查询，覆盖窗口函数、CTE、队列与集中度分析；`reports/sql_checks.json` 保存运行校验。\n"
        "- **复现**：`download → build → analyze → sql → report → test` 一条链路；核心数字均有单元测试与数据不变量约束。\n"
    )
    lines.append("## 6. 局限\n")
    lines.append(
        "1. 数据为巴西 Olist 平台 2016–2018 年公开数据：客单价、品类、物流与履约基建与中国市场不同，结论只作为方法样例，不能直接外推。\n"
        "2. 迟到与评价的关系是观察性关联：控制变量后仍可能有遗漏变量；倾向分层只是稳健性检查，不是随机实验。\n"
        "3. 风险模型只使用下单时点信息，AUC ≈ 0.64，属于“弱到中等”排序能力；它适合做人工排查优先级，不应直接用作自动拒单或自动赔付规则。\n"
        "4. 复购率极低（3% 左右），队列留存与 RFM 的商业含义有限，报告中已明确提示，避免过度解读。\n"
        "5. 数据许可：上游 Olist 数据按 CC BY-NC-SA 4.0 发布，本项目仅作非商业研究/作品展示；引用与来源见 README。\n"
    )
    lines.append("---\n数据：Olist Brazilian E-Commerce Public Dataset（via Hugging Face mirror）· 分析、建模、看板与报告：林存哲 / ShopOps\n")
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "analysis_report.md").write_text("\n".join(lines), encoding="utf-8")

    # README
    readme = []
    readme.append("# ShopOps · 电商经营与履约运营驾驶舱\n")
    readme.append("> 把 9.9 万笔电商订单，变成一张运营行动表。\n")
    readme.append("- 在线看板：https://qq3505671095-coder.github.io/shopops/")
    readme.append("- 代码仓库：https://github.com/qq3505671095-coder/shopops\n")
    readme.append("## 这是什么\n")
    readme.append(
        "基于 Olist 巴西电商公开数据（99,441 笔订单、112,650 条明细、2016–2018），从订单明细重建经营 KPI、品类/卖家结构、首购队列与 RFM，"
        "用回归 + 倾向得分分层量化“迟到与评价”的关联，再用 LightGBM 做下单时点的迟到风险排序，最后把结论做成可交互看板与运营动作清单。\n"
    )
    readme.append("## 核心结果\n")
    readme.append(f"- **经营**：有效 GMV **R$ {kpi['gmv']/1e6:.2f}M**、客单价 R$ {kpi['aov']:.0f}、已签收 {kpi['deliveredOrders']:,} 单、迟到率 **{kpi['lateRate']*100:.2f}%**、平均评分 **{kpi['avgReview']:.2f}**；复购率仅 **{kpi['repeatRate']*100:.2f}%**。\n")
    readme.append(f"- **履约体验**：迟到订单平均评分 {delivery['descriptive']['late']['avg_review']:.2f} vs 准时 {delivery['descriptive']['on_time']['avg_review']:.2f}；控制品类/州/价格/运费/时效/月份后，迟到对应 **{reg['review_score']['coef']:.2f} 分**（95% CI [{reg['review_score']['ci_low']:.2f}, {reg['review_score']['ci_high']:.2f}]），1–2 星概率 +{reg['low_review']['coef']*100:.1f}pp；倾向分层结果一致（{psm['review_score']['estimate']:.2f} 分）。\n")
    readme.append(f"- **风险模型**：LightGBM AUC **{risk['model']['auc']:.3f}**、PR-AUC **{risk['model']['pr_auc']:.3f}**，优于“只看卖家历史迟到率”基线（AUC {risk['baseline_seller_history']['auc']:.3f}）；top-10% 高风险订单捕获 **{top10['capture_rate']*100:.1f}%** 迟到单（lift {top10['lift']:.2f}），top-20% 捕获 **{top20['capture_rate']*100:.1f}%**（lift {top20['lift']:.2f}）。\n")
    readme.append(f"- **卖家治理**：{meta['seller']['quadrants'].get('重点治理（规模大·迟到高）', 0)} 家“高规模 × 高迟到”活跃卖家贡献活跃卖家 GMV 的 {meta['seller']['quadrantGmvShare'].get('重点治理（规模大·迟到高）', 0)*100:.1f}%，是最优先的履约治理对象。\n")
    readme.append("![ShopOps 看板截图](docs/screenshot.png)\n")
    readme.append("## 看板功能\n")
    readme.append(
        "- **总览**：GMV/订单/迟到率/评分趋势、四大核心发现。\n"
        "- **经营结构**：品类与州分布、卖家规模 × 迟到散点、重点治理清单。\n"
        "- **用户与复购**：首购月队列留存热力图、RFM 分层（并提示低复购现实）。\n"
        "- **履约与口碑**：迟到 vs 准时评分差、回归与倾向分层估计、品类/州履约体验。\n"
        "- **风险与行动**：模型对比、top-K 覆盖率、风险十分位、特征重要性与回溯风险清单。\n"
        "- **口径**：所有指标定义、数据规则与局限。\n"
    )
    readme.append("## 快速开始\n")
    readme.append(
        "```powershell\npy -3 -m pip install -r requirements.txt\n"
        "py -3 -m shopops download      # 从 Hugging Face 固定 revision 下载 8 个 CSV（约 57MB）\n"
        "py -3 -m shopops build         # 订单主表 + 明细表（Parquet）\n"
        "py -3 -m shopops analyze       # KPI、队列/RFM、迟到效应、风险模型\n"
        "py -3 -m shopops sql           # DuckDB staging → marts → 15 条业务查询\n"
        "py -3 -m shopops report        # 看板 JSON、报告与 README\n"
        "py -3 -m shopops test\n```\n"
        "或一条命令：`py -3 -m shopops all`。\n"
    )
    readme.append("## 目录\n")
    readme.append(
        "```text\nshopops/\n├─ config.json\n├─ shopops/                 # download → prepare → analyze → report\n"
        "├─ sql/                     # 01_staging / 02_marts / 03_queries（15 条可讲解 SQL）\n"
        "├─ data/processed/          # 聚合 CSV/JSON + 校验产物（Parquet 主表由 build 生成，不入库）\n"
        "├─ docs/                    # GitHub Pages 静态看板\n├─ reports/                 # 中文分析报告 + SQL 校验结果\n└─ tests/\n```\n"
    )
    readme.append("## 简历写法（3 条）\n")
    readme.append(f"- 基于 Olist 99,441 笔订单搭建电商运营分析链路（SQL/Parquet/DuckDB）：重建 GMV、迟到率、复购与卖家分层指标，识别 {meta['seller']['quadrants'].get('重点治理（规模大·迟到高）', 0)} 家高规模高迟到卖家（占活跃卖家 GMV {meta['seller']['quadrantGmvShare'].get('重点治理（规模大·迟到高）', 0)*100:.1f}%）。\n")
    readme.append(f"- 用 OLS + 倾向得分分层量化履约体验：控制品类/州/价格/运费/时效后，迟到对应评分 {reg['review_score']['coef']:.2f} 分（95% CI [{reg['review_score']['ci_low']:.2f}, {reg['review_score']['ci_high']:.2f}]）、1–2 星概率 +{reg['low_review']['coef']*100:.1f}pp。\n")
    readme.append(f"- 用下单时点特征构建 LightGBM 迟到风险模型（AUC {risk['model']['auc']:.3f} vs 基线 {risk['baseline_seller_history']['auc']:.3f}），top-20% 高风险订单捕获 {top20['capture_rate']*100:.1f}% 迟到单，并输出运营动作清单与回溯风险清单。\n")
    readme.append("## 60–90 秒演示稿\n")
    readme.append(
        "“这个项目来自 Olist 的 9.9 万笔真实电商订单。我先从订单明细重建了 GMV、迟到率、复购和卖家分层这些经营指标；"
        "然后聚焦一个具体问题：迟到到底值多少钱？控制品类、州、价格、运费、承诺时效和月份之后，迟到订单的评分仍然低约 1.7 分，1–2 星概率高 44 个百分点，倾向分层结果也一致。"
        "最后我用下单时就能拿到的字段训练迟到风险模型，AUC 0.64，虽然不算高，但 top-20% 的订单能覆盖约三分之一的迟到单——它适合做人工排查的优先级，而不是自动拒单。"
        "整个项目有离线 SQL、可复现数据和在线看板，报告里也写清楚了观察性数据的边界。”\n"
    )
    readme.append("## 面试高频 10 问\n")
    qa = [
        ("为什么 GMV 不直接用订单表的总和？", "订单明细可能多件、多运费；GMV 按明细价格 + 运费求和，并排除 canceled / unavailable；订单主表与明细表在测试中对账。"),
        ("为什么先看迟到率，而不是直接看评分？", "评分混合了商品、价格、预期、物流等多种因素；迟到是运营能直接干预的抓手，且能用承诺时效定义清楚。"),
        ("迟到效应 1.7 分怎么来的？", "先做描述统计，再用 OLS 控制品类、州、价格、运费、承诺时效、件数、分期和月份，HC1 稳健标准误；再用倾向得分 10 层分层复核。"),
        ("这是因果结论吗？", "不是。可能存在未观测混杂（如易损商品、买家预期），所以措辞是条件关联；若要做因果，需要随机化或更强的准实验设计。"),
        ("风险模型为什么用时间切分？", "线上预测是拿过去预测未来；随机切分会把未来信息泄漏进训练。这里训练集在 2018-04-01 之前，测试集在其后。"),
        ("AUC 0.64 是否太低？", "0.64 属于弱到中等排序能力；在 8% 迟到率、信息有限（只有下单时字段）的场景里，比卖家历史基线 0.55 有提升；top-20% 能捕获 34% 迟到单，且报告明确不建议自动决策。"),
        ("top-K 覆盖率怎么理解？", "把测试集订单按预测风险从高到低排，只排查前 K% 时，能覆盖全部迟到单的多大比例；同时看 precision 和 lift，避免只看 recall。"),
        ("为什么复购率只有 3%？", "Olist 是巴西平台型数据，很多买家一次性购买；我们如实报告这个事实，因此没有把复购留存当作核心指标，而把重点放在拉新、履约和卖家治理。"),
        ("DuckDB SQL 里最能体现能力的一条？", "卖家集中度与累计份额：用窗口函数计算 ROW_NUMBER、累计 GMV 与总 GMV 占比；以及 cohort M1 留存用 CTE 和时间偏移。"),
        ("数据有什么局限？", "巴西 2016–2018 年、非实验数据、缺 geolocation 精确距离、评论只有星级与文本字段；外部效度有限，所有结论仅作为方法样例。"),
    ]
    for i, (question, answer) in enumerate(qa, 1):
        readme.append(f"{i}. **{question}** {answer}")
    readme.append("\n## 数据来源与许可\n")
    readme.append(
        "- 数据：Olist Brazilian E-Commerce Public Dataset（Kaggle 原始发布），本仓库通过 Hugging Face 镜像 `thxlxooo/olist-brazil-ecommerce-data` 固定 revision 获取：`"
        + cfg["source"]["revision"]
        + "`。\n- 许可：CC BY-NC-SA 4.0（上游 Olist 条款），仅作非商业研究/作品展示；原始 CSV 不入库。\n- 交易货币：巴西雷亚尔（R$）。\n"
    )
    readme.append("---\n作者：林存哲 · 上海对外经贸大学 · 2026\n")
    (ROOT / "README.md").write_text("\n".join(readme), encoding="utf-8")
    sizes = {p.name: round(p.stat().st_size / 1024, 1) for p in sorted((DOCS / "data").glob("*.json"))}
    print("site data (KB):", json.dumps(sizes, ensure_ascii=False))
    print("report: reports/analysis_report.md; README.md updated")
    return meta


if __name__ == "__main__":
    build_report_and_site()
