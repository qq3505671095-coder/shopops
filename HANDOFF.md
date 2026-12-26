# ShopOps 项目交接

更新时间：2026-12-25（北京时间）

## 当前状态

- 在线工具：https://qq3505671095-coder.github.io/shopops/ （`main` / `docs`）
- 仓库：https://github.com/qq3505671095-coder/shopops
- 本地：`D:\codex\shopops`
- 定位：有限人工容量下的 Olist 履约风险排查台。先回答“这段时间先查哪些订单”，再提供订单、卖家和月度复盘证据。
- 数据：Olist 巴西电商公开数据（Hugging Face 镜像 `thxlxooo/olist-brazil-ecommerce-data`，revision `df10f41e7654c9dbfb5372b27c09e46b385af061`），CC BY-NC-SA 4.0；原始 CSV 不入库。

## 当前工具形态

- **排查台**：默认打开待查队列；支持时间窗口、人工容量、客户州、品类、卖家、文本搜索、排查状态筛选和“显示回放结果”。
- **订单详情**：时间线、商品明细、主卖家和所有明细卖家入口、下单时点/训练期特征背景、本地排查记录。
- **卖家档案**：按已签收订单明细归属统计；同一订单多个卖家分别计入；可下钻到该卖家的待查订单。
- **复盘**：按月模型健康（AUC / 基线 / top-20% 捕获 / 精确率 / Lift）、经营背景、迟到与评价关联、低复购。
- **方法与数据**：口径、数据质量、来源许可与复现说明。
- **本地排查状态**：待核查 / 已联系卖家 / 无需处理与备注保存在 `localStorage["shopops.triage.v1"]`；CSV 导出可包含当前状态，不写回 Olist。

## 工作台数据契约

- `docs/data/workbench-meta.json`：窗口、模型健康、卖家阈值/象限、驱动口径、数据质量。
- `docs/data/workbench-index.json`：32,150 笔时间外订单 × 14 字段；`late` 与 `risk` 可用于回放评估。
- `docs/data/workbench-sellers.json`：时间外窗口内 2,075 个卖家；所有卖家合计 `testOrders = 32,731` 个卖家-订单对，另有 581 个多卖家额外归属对。
- `docs/data/workbench/details/YYYY-MM-DD.json`：151 个按天分片，最大约 293 KB；打开订单时只加载当天分片。
- **卖家口径**：按已签收订单明细归属（Seller Order Pair），覆盖全部 2,970 个卖家；≥20 对的 804 家活跃卖家中，重点治理 48、标杆 153、观察 154、其他 449；高规模高迟到 GMV 占比 15.04%。旧 `seller_stats.csv` 的主卖家口径（795/46）仍用于历史分析报告，不能和卖家页混用。
- **模型健康**：全窗口 AUC 0.6431、top-20% 捕获 34.45%、精确率 10.37%、Lift 1.72；2018-08 AUC 0.5001、基线 0.5439、top-20% 捕获 13.79%、精确率 7.17%、Lift 0.69。默认健康条提示，筛选 8 月时明确提示不建议直接使用队列。
- **概率误差**：Brier 0.06248 / log loss 0.24259 差于基线 0.05813 / 0.23435；排序分只用于排序，不是校准个体概率。
- 时间外窗口：2018-04-01 至 2018-08-29；队列 32,150 单，其中实际迟到 1,936 单（6.02%）。

## 常用命令

```powershell
cd D:\codex\shopops
py -3 -m shopops download
py -3 -m shopops build
py -3 -m shopops analyze
py -3 -m shopops sql
py -3 -m shopops report
py -3 -m shopops test
```

- `py -3 -m shopops report` 会生成报告、README、旧聚合 JSON 和 `docs/data/workbench-*`。
- `shopops/workbench.py` 在本地有 `orders_master.parquet`、`order_items_enriched.parquet`、`risk_test_predictions.csv` 时重建工作台数据；在 CI 缺少这些被忽略的处理表时会保留已提交的 `workbench-meta.json` 与分片数据。

## 已知坑

- `analyze` 约 50–60 秒；`workbench.py` 本地重建约 70 秒；`build` 需要 raw CSV。
- 详情分片按购买日期写，不要再恢复为单月大文件；重跑 `workbench.py` 会清空旧 `details/*.json`。
- `docs/index.html` 当前只加载 `assets/ops.css` 与 `assets/ops.js`；旧的 `app.js`、`style.css`、`brief.css`、`workbench.css`、`workbench.js`、`search-index.json`、`shopops/search_index.py`、`DECISION_BRIEF.md` 已删除，不要重新引入。
- 公开页面不链接作品集入口或其他项目；旧 `?focus=&tab=` 命令面板链接不再使用。
- 卖家页口径与历史主卖家报告不同：卖家页按已签收明细归属，历史报告按主卖家；修改阈值或象限时两处要分开说明。
- 模型排名优于基线不等于概率校准更好；页面不要显示成个体迟到概率。
- 自查命令：`py -3 -m shopops test`；本地页面可用 `py -3 -m http.server 8820 --bind 127.0.0.1`（在 `docs` 目录）验证。
- 2026-12-26 新增：`shopops/diagnostics.py` 生成 `docs/data/risk_diagnostics.json`（2018-08 漂移归因：`estimated_days` 从 24.68 天骤降至 15.19 天，SMD −1.113 / PSI 1.447；月度滚动 L2 Logistic AUC 0.6989 / 8 月 0.6060，但 Brier/LL 仍差于基线，未过双门槛，故保留现行默认 `lgb_static_raw`）。排查台新增本地排查 JSON 导出/导入与复盘快照 JSON 导出；`verify.yml` 已加生成物 drift 校验。
