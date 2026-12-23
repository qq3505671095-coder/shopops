# ShopOps · 电商履约与订单风险分析

> 用 9.9 万笔公开订单，评估“有限人工先查谁”的效果、误差与边界。

- 在线案例：https://qq3505671095-coder.github.io/shopops/
- 一页结论：[DECISION_BRIEF.md](DECISION_BRIEF.md)
- 代码仓库：https://github.com/qq3505671095-coder/shopops

## 是什么

基于 Olist 巴西电商公开数据（99,441 笔订单、112,650 条明细、2016–2018），从订单明细重建经营指标，用回归与倾向得分分层检查迟到和评价的条件关联，再训练只使用下单时点信息的 LightGBM 风险排序模型，回答有限人工容量下应该先检查哪些订单。

## 不是什么

- 不是企业真实运营项目，没有组织采用、处理动作或干预后收益。
- 不是自动拒单、自动赔付或卖家处罚系统；模型只支持人工排查的优先级。
- 迟到与评价的估计不是因果效应，不能写成“迟到导致评分下降”。
- 不是可外推到中国电商的行业基准：数据来自 2016–2018 年巴西平台，且复购率天然很低。

## 决策与证据

- **决策问题**：给定人工容量，按 0–1 原始排序分决定先检查哪些订单是否比随机排查更有效？时间外测试集上，top-20% 排序分最高订单可以捕获 **34.45%** 的迟到单，相对整体迟到率 lift **1.72**。
- **误差代价**：top-20% 的精确率只有 **10.37%**；被列为高分段的订单中约 9/10 实际并未迟到。扩大人工投入必须以这个误报率、单次检查成本和可预防损失为依据。
- **排序能力**：LightGBM 时间外 AUC **0.643**、PR-AUC **0.099**，优于卖家历史迟到率基线（AUC 0.553、PR-AUC 0.075），但 Brier **0.06248**、log loss **0.24259** 差于基线的 0.05813、0.23435。模型的目标是有限容量下的排序，不是校准个体概率，只适合作人工分流。
- **样本口径**：总迟到率为 **8.11%**（7,826 / 96,470 已签收订单）；关联分析仅使用有评价且字段完整的 95,824 单，迟到 7,661 单（7.99%）。
- **体验关联**：控制客户州、卖家州、是否同州、品类、价格、运费、承诺时长、件数、分期和月份后，迟到对应评分 **-1.69 分**（95% CI [-1.73, -1.65]）、1–2 星概率 **+44.1pp**；倾向得分分层方向一致。这是条件关联，不是因果结论。

### 人工容量与效果

| 排查容量 | 排查单数 | 捕获迟到单 | 捕获占全部迟到单 | 精确率 | Lift |
|---:|---:|---:|---:|---:|---:|
| top 1% | 322 | 45 | 2.32% | 13.98% | 2.32 |
| top 5% | 1,608 | 212 | 10.95% | 13.18% | 2.19 |
| top 10% | 3,215 | 391 | 20.20% | 12.16% | 2.02 |
| top 20% | 6,430 | 667 | 34.45% | 10.37% | 1.72 |

### 经营背景

- 有效 GMV **R$ 15.74M**、客单价 R$ 160、已签收 96,470 单、迟到率 **8.11%**、平均评分 **4.16**；复购率仅 **3.12%**。
- 46 家“高规模 × 高迟到”活跃卖家贡献活跃卖家 GMV 的 15.0%，是卖家治理线索，不是订单级风险的替代品。

## 快速复现

```powershell
py -3 -m pip install -r requirements.txt
py -3 -m shopops all
```

`all` 依次执行 download → build → analyze → sql → report → test。也可以单独运行其中任一命令。原始 CSV 由固定 revision 下载，不提交到仓库。

## 看板与文档

- [在线案例](https://qq3505671095-coder.github.io/shopops/)：六个页面，覆盖经营结构、复购、履约关联、风险容量与口径。
- [DECISION_BRIEF.md](DECISION_BRIEF.md)：面向决策的一页结论与边界。
- [GLOSSARY.md](GLOSSARY.md)：有效 GMV、迟到、人工容量、top-K 精确率与捕获等术语。
- [docs/adr/0001-keep-uncalibrated-risk-probabilities.md](docs/adr/0001-keep-uncalibrated-risk-probabilities.md)：为何保留原始 LightGBM 分数。
- [reports/analysis_report.md](reports/analysis_report.md)：完整中文报告、SQL 与数据质量结果。

![ShopOps 看板截图](docs/screenshot.png)

## 目录

```text
shopops/
├─ config.json
├─ shopops/                 # download → prepare → analyze → report
├─ sql/                     # staging → marts → 15 条业务查询
├─ data/processed/          # 聚合与校验产物；Parquet 主表由 build 生成，不入库
├─ docs/                    # GitHub Pages 静态案例
├─ reports/                 # 中文分析报告 + SQL 校验结果
├─ tests/                   # 单元测试 + 数据不变量
└─ GLOSSARY.md / DECISION_BRIEF.md
```

## 数据与许可

- 数据：Olist Brazilian E-Commerce Public Dataset，经 Hugging Face 镜像固定 revision：`df10f41e7654c9dbfb5372b27c09e46b385af061`。
- 许可：CC BY-NC-SA 4.0；原始 CSV 不入库，仅作非商业研究与方法展示。
- 交易货币：巴西雷亚尔（R$）。

---
作者：林存哲 · 上海对外经贸大学 · 2026
