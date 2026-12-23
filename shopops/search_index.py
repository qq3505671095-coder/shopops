"""Build ShopOps' searchable records from its own dashboard JSON files."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote


BASE_URL = "https://qq3505671095-coder.github.io/shopops/"
CATEGORY_CN = {
    "health_beauty": "健康美容", "watches_gifts": "手表礼品", "bed_bath_table": "床品家纺",
    "sports_leisure": "运动休闲", "computers_accessories": "电脑配件", "furniture_decor": "家具装饰",
    "housewares": "家居用品", "cool_stuff": "酷玩综合", "auto": "汽车用品",
    "garden_tools": "花园工具", "toys": "玩具", "baby": "母婴",
    "perfumery": "香水美妆", "telephony": "手机通讯", "其他": "其他",
}
STATE_CN = {
    "SP": "圣保罗", "RJ": "里约热内卢", "MG": "米纳斯吉拉斯", "RS": "南里奥格兰德",
    "PR": "巴拉那", "SC": "圣卡塔琳娜", "BA": "巴伊亚", "DF": "联邦区",
    "ES": "圣埃斯皮里图", "GO": "戈亚斯", "PE": "伯南布哥", "CE": "塞阿拉",
    "PA": "帕拉", "MT": "马托格罗索", "MS": "南马托格罗索",
}
FEATURE_CN = {
    "customer_state": "客户州", "seller_state": "卖家州", "same_state": "是否同州",
    "main_category": "品类", "price": "价格", "freight_value": "运费",
    "estimated_days": "承诺时长", "purchase_month": "下单月份",
    "seller_hist_late_rate": "卖家历史迟到率", "seller_hist_orders": "卖家历史单量",
    "product_weight_g": "商品重量", "product_photos_qty": "商品图片数", "installments": "分期数",
}


def _pct(value, digits=2):
    return "—" if value is None else f"{float(value) * 100:.{digits}f}%"


def _detail(label, value):
    return {"label": label, "value": str(value)}


def _record(record_id, kind, record_type, title, subtitle, tab, details, note, extra=""):
    record_id = record_id.replace(" ", "_")
    url = f"{BASE_URL}?focus={quote(record_id, safe='')}&tab={quote(tab, safe='')}"
    search = " ".join([
        "ShopOps", kind, record_type, title, subtitle, note, extra,
        *[f"{item['label']} {item['value']}" for item in details],
    ])
    return {
        "id": record_id, "project": "shopops", "projectName": "ShopOps",
        "kind": kind, "type": record_type, "title": title, "subtitle": subtitle,
        "tab": tab, "url": url, "details": details, "note": note, "search": search, "ctx": {},
    }


def build_records(docs_data_dir: Path):
    sellers = json.loads((docs_data_dir / "sellers.json").read_text(encoding="utf-8"))["sellers"]
    structure = json.loads((docs_data_dir / "structure.json").read_text(encoding="utf-8"))
    risk = json.loads((docs_data_dir / "risk.json").read_text(encoding="utf-8"))
    records = []
    for seller in sellers:
        aliases = f"卖家 {seller['seller_state']} {seller['quadrant']} seller"
        if "重点治理" in seller["quadrant"]:
            aliases += " 重点治理 高规模 高迟到"
        records.append(_record(
            f"shopops:seller:{seller['seller_id']}", "卖家", "履约卖家", seller["seller_id"][:12],
            f"{seller['seller_state']} · {seller['orders']} 单 · 迟到率 {_pct(seller['late_rate'])} · {seller['quadrant']}",
            "structure",
            [
                _detail("完整 seller_id", seller["seller_id"]), _detail("卖家州", seller["seller_state"]),
                _detail("订单 / GMV", f"{seller['orders']} 单 · R$ {seller['gmv']:,.2f}"),
                _detail("迟到率", _pct(seller["late_rate"])), _detail("平均评分", f"{seller['avg_review']:.2f}"),
                _detail("平均签收", f"{seller['avg_delivery_days']:.1f} 天"), _detail("象限", seller["quadrant"]),
            ],
            "卖家范围为 ≥20 单活跃卖家；象限用于排查优先级，不代表自动惩罚或因果结论。", aliases,
        ))
    for category in structure["categories"]:
        name = category["main_category"]
        cn = CATEGORY_CN.get(name, name)
        records.append(_record(
            f"shopops:category:{name}", "品类", "商品品类", f"{cn} / {name}",
            f"{category['orders']:,} 单 · GMV R$ {category['gmv'] / 1e6:.2f}M · 迟到率 {_pct(category['late_rate'])}",
            "structure",
            [
                _detail("订单", f"{category['orders']:,}"), _detail("GMV", f"R$ {category['gmv']:,.2f}"),
                _detail("迟到率", _pct(category["late_rate"])), _detail("平均评分", f"{category['avg_review']:.2f}"),
                _detail("低评分率", _pct(category["low_review_rate"])), _detail("平均运费", f"R$ {category['avg_freight']:.2f}"),
            ],
            "品类在经营结构中按订单量与 GMV 展示；Top 15 之外合并为“其他”。",
            f"电商 商品 品类 {cn} {name}",
        ))
    for state in structure["states"]:
        code = state["customer_state"]
        cn = STATE_CN.get(code, code)
        records.append(_record(
            f"shopops:state:{code}", "州", "客户州", f"{code} / {cn}",
            f"{state['orders']:,} 单 · 迟到率 {_pct(state['late_rate'])} · 平均签收 {state['avg_delivery_days']:.1f} 天",
            "structure",
            [
                _detail("客户州", f"{code} / {cn}"), _detail("订单", f"{state['orders']:,}"),
                _detail("GMV", f"R$ {state['gmv']:,.2f}"), _detail("迟到率", _pct(state["late_rate"])),
                _detail("平均评分", f"{state['avg_review']:.2f}"), _detail("平均运费", f"R$ {state['avg_freight']:.2f}"),
            ],
            "客户州展示需求集中与履约体验；相关不等于州本身造成迟到。",
            f"地区 州 {code} {cn} customer state",
        ))
    for item in risk["watchlist"]:
        records.append(_record(
            f"shopops:order:{item['order_id']}", "订单", "回溯风险订单", f"订单 {item['order_id'][:12]}",
            f"2018-08 · {item['customer_state']} → {item['seller_state']} · {item['category']} · 排序分 {item['risk']:.3f}",
            "risk",
            [
                _detail("完整 order_id", item["order_id"]), _detail("下单日期", item["purchase_date"]),
                _detail("客户州 / 卖家州", f"{item['customer_state']} → {item['seller_state']}"),
                _detail("品类", item["category"]), _detail("GMV / 承诺时长", f"R$ {item['gmv']:.2f} · {item['estimated_days']:.1f} 天"),
                _detail("0–1 原始排序分", f"{item['risk']:.4f}（未校准概率）"),
                _detail("实际迟到", "是" if item["actual_late"] else "否"),
            ],
            "这是 2018-08 回溯演示，排序分未校准；“实际迟到”只用于核对，运营时不可见。",
            f"人工有限先查哪些订单 人工有限 先查哪些订单 履约风险清单 风险 清单 订单 {item['order_id']} {item['customer_state']} {item['seller_state']} {item['category']}",
        ))
    records.append(_record(
        "shopops:model:late-risk", "策略", "履约风险模型", "迟到风险排序模型",
        "时间外测试 · AUC 0.643 · top-20% 捕获 34.45%", "risk",
        [
            _detail("AUC / PR-AUC", "0.643 / 0.099"), _detail("基线 AUC / PR-AUC", "0.553 / 0.075"),
            _detail("top-20% 捕获率", "34.45%"), _detail("top-20% 精确率 / lift", "10.37% / 1.72"),
            _detail("Brier / log loss", "0.06248 / 0.24259，差于基线"), _detail("用途", "人工排查优先级，不用于自动拒单"),
        ],
        "排序分不解释为个体迟到概率；模型概率误差并未优于简单基线。",
        "AUC PR-AUC 风险 模型 迟到 履约 LightGBM",
    ))
    for row in risk["topk"]:
        records.append(_record(
            f"shopops:topk:{round(float(row['k']) * 100)}", "策略", "容量策略",
            f"人工排查 top-{float(row['k']) * 100:.0f}%",
            f"覆盖 {_pct(row['capture_rate'])} 迟到单 · 精确率 {_pct(row['precision'])} · lift {row['lift']:.2f}",
            "risk",
            [
                _detail("排查订单", f"{row['selected']:,}"), _detail("捕获迟到单", f"{row['late_captured']:,} / {row['total_late']:,}"),
                _detail("捕获率", _pct(row["capture_rate"])), _detail("精确率", _pct(row["precision"])),
                _detail("lift", f"{row['lift']:.2f}"),
            ],
            "捕获率与精确率随容量 K 同步变化；误报是运营成本的一部分。",
            "人工有限先查哪些订单 人工有限 先查哪些订单 容量 排查 topk 风险 精度 召回 捕获",
        ))
    for item in risk["importance"]:
        name = item["feature"]
        records.append(_record(
            f"shopops:feature:{name}", "指标", "风险特征", f"{FEATURE_CN.get(name, name)} / {name}",
            f"LightGBM gain {item['gain']:.1f} · 占比 {_pct(item['gain_share'])}", "risk",
            [
                _detail("特征", name), _detail("中文口径", FEATURE_CN.get(name, name)),
                _detail("gain", f"{item['gain']:.2f}"), _detail("gain 占比", _pct(item["gain_share"])),
            ],
            "特征重要性说明模型在历史样本里如何使用信息，不是因果效应。",
            f"重要度 importance gain {name} {FEATURE_CN.get(name, '')}",
        ))
    topics = [
        ("structure", "经营结构：品类、州与卖家集中度", "GMV、订单、CR5/CR10 与卖家规模象限", "structure", "经营结构 品类 州 卖家 GMV 集中度 CR5 CR10", "经营结构用于发现集中度与履约风险分布，不等同于因果。"),
        ("users", "用户与复购：首购月队列与 RFM", "低复购市场的队列留存与客户价值分层", "users", "用户 复购 留存 队列 RFM 会员 客户", "Olist 复购率天然较低，不套用高留存结论。"),
        ("delivery", "履约与口碑：迟到关联", "控制地区、品类、价格、运费、承诺时效后的评分关联", "delivery", "履约 口碑 迟到 评分 1-2 星 回归 倾向分层", "这是条件关联，不是迟到导致低评分的因果估计。"),
        ("risk", "容量与行动：回溯风险清单", "有限人工下按排序分安排排查优先级", "risk", "风险 清单 容量 topK 人工 排查 行动", "只用于人工排查排序，不用于自动拒单。"),
        ("high-late-sellers", "高迟到卖家：重点治理清单", "≥20 单活跃卖家中，46 家“高规模 × 高迟到”占活跃卖家 GMV 15.0%", "structure", "高迟到卖家 重点治理卖家 履约问题 高规模 高迟到 治理清单", "卖家象限是基于历史订单的描述性分层，不能单独解释迟到原因。"),
    ]
    for key, title, subtitle, tab, aliases, note in topics:
        records.append(_record(
            f"shopops:topic:{key}", "主题", "分析专题", title, subtitle, tab,
            [_detail("入口", title), _detail("所属项目", "ShopOps")], note, aliases,
        ))
    return records


def write_search_index(docs_data_dir: Path):
    records = sorted(build_records(docs_data_dir), key=lambda item: (item["kind"], item["title"].lower()))
    target = docs_data_dir / "search-index.json"
    target.write_text(json.dumps({
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "total": len(records),
        "records": records,
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
