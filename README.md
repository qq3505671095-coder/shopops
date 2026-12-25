# ShopOps · 履约风险排查台

> 给定人工容量，从 Olist 2018-04 至 2018-08 的时间外订单里排出优先核查队列，支持订单与卖家下钻、本地排查记录和 CSV 导出。

- 在线工具：https://qq3505671095-coder.github.io/shopops/
- 代码仓库：https://github.com/qq3505671095-coder/shopops

## 工具做什么

- **排查台**：选择时间窗口、客户州、品类、卖家和人工容量，按 0–1 排序分截取待查队列；每行可打开订单时间线、商品明细、卖家历史和风险特征提示。
- **卖家**：按已签收订单明细归属查看卖家规模、窗口迟到率、历史评分、月度变化和该卖家的待查订单；同一订单有多个卖家时会分别计入。
- **复盘**：按月看模型 AUC、基线、top-20% 捕获率与精确率，并保留经营、履约关联和低复购背景。
- **本地排查**：待核查 / 已联系卖家 / 无需处理与备注只保存在当前浏览器；可导出当前队列 CSV。

## 现在打开能看到什么

- 时间外窗口 **2018-04-01 至 2018-08-29**，共 **32,150** 笔有风险排序分的订单。
- 全窗口 AUC **0.643**，top-20% 捕获 **34.4%** 的迟到单；但 2018-08 AUC 为 **0.500**，低于卖家历史基线 0.544，Lift 为 0.69。
- 排序分来自下单时点特征与按时间展开的卖家历史迟到率；实际签收、评价等事后字段不进入模型，只用于回放核对。
- 数据窗口内共有 2,075 个卖家、73 个品类和 27 个州；按已签收订单明细归属，活跃卖家 804 家。

## 人工容量与效果

| 排查容量 | 排查单数 | 捕获迟到单 | 捕获占全部迟到单 | 精确率 | Lift |
|---:|---:|---:|---:|---:|---:|
| top 1% | 322 | 45 | 2.32% | 13.98% | 2.32 |
| top 5% | 1,608 | 212 | 10.95% | 13.18% | 2.19 |
| top 10% | 3,215 | 391 | 20.20% | 12.16% | 2.02 |
| top 20% | 6,430 | 667 | 34.45% | 10.37% | 1.72 |

排序分只决定人工先查谁，不解释为个体迟到概率；误报、人工成本和单次可预防损失决定是否值得扩大排查。

## 数据口径与边界

- **迟到**：已签收订单的实际签收时间晚于承诺送达时间；全量迟到率 8.11%（7,826 / 96,470）。
- **GMV**：状态不为 canceled / unavailable 的订单商品价格与运费之和，R$ 15.74M。
- **评价关联**：控制客户州、卖家州、是否同州、品类、价格、运费、承诺时长、件数、分期和月份后，迟到与评分 -1.69 分相关（95% CI [-1.73, -1.65]），与 1–2 星概率 +44.1pp 相关；这是条件关联，不是因果效应。
- **概率校准**：模型 Brier 0.06248、log loss 0.24259 差于基线的 0.05813、0.23435；页面显示 0–1 未校准排序分，不是校准个体概率，不能解释为个体迟到概率。
- **卖家归属**：卖家档案按已签收订单明细归属统计，同一订单有多个卖家时会分别计入，不能直接相加为平台 GMV；象限沿用全部历史已签收订单的规模与迟到率 P75，仅作排查线索。
- **复购**：复购客户 2,997 / 96,096（3.12%）；低复购是数据事实。
- 这是历史回放，不是实时业务系统；本地排查状态不代表真实干预效果。

## 快速复现

```powershell
py -3 -m pip install -r requirements.txt
py -3 -m shopops all
```

`all` 依次执行 download → build → analyze → sql → report → test。工作台数据由 `shopops/workbench.py` 生成，页面只读取 `docs/data/` 下的静态 JSON，订单详情按购买日期分片。原始 CSV 由固定 revision 下载，不提交到仓库。

## 文档

- [GLOSSARY.md](GLOSSARY.md)：订单、迟到、人工容量、排序分与排查状态等术语。
- [docs/adr/0001-keep-uncalibrated-risk-probabilities.md](docs/adr/0001-keep-uncalibrated-risk-probabilities.md)：为何保留原始排序分。
- [docs/adr/0002-order-first-workbench-and-seller-pair-scope.md](docs/adr/0002-order-first-workbench-and-seller-pair-scope.md)：订单优先工作台与卖家明细归属口径。
- [reports/analysis_report.md](reports/analysis_report.md)：完整中文分析报告、SQL 与数据质量结果。

![ShopOps 履约排查台截图](docs/screenshot.png)

## 目录

```text
shopops/
├─ config.json
├─ shopops/                 # download → prepare → analyze → report
├─ sql/                     # staging → marts → 15 条业务查询
├─ data/processed/          # 聚合与校验产物；Parquet 主表由 build 生成，不入库
├─ docs/                    # GitHub Pages 静态工作台
├─ reports/                 # 中文分析报告 + SQL 校验结果
├─ tests/                   # 单元测试 + 数据不变量
└─ GLOSSARY.md
```

## 数据与许可

- 数据：Olist Brazilian E-Commerce Public Dataset，经 Hugging Face 镜像固定 revision：`df10f41e7654c9dbfb5372b27c09e46b385af061`。
- 许可：CC BY-NC-SA 4.0；原始 CSV 不入库，仅作非商业研究与方法展示。
- 交易货币：巴西雷亚尔（R$）。

---
作者：林存哲 · 上海对外经贸大学 · 2026
