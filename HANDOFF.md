# ShopOps 项目交接

更新时间：2026-12-23（北京时间）

## 当前状态

- 在线看板：https://qq3505671095-coder.github.io/shopops/ （`main` / `docs`）
- 仓库：https://github.com/qq3505671095-coder/shopops
- 本地：`D:\codex\shopops`
- 数据：Olist 巴西电商公开数据（Hugging Face 镜像 `thxlxooo/olist-brazil-ecommerce-data`，revision `df10f41e7654c9dbfb5372b27c09e46b385af061`），CC BY-NC-SA 4.0；原始 CSV 在 `data/raw/`（gitignore），`orders_master.parquet` 等由 `build` 生成（gitignore）。

## 关键结果与口径

- 99,441 笔订单、112,650 条明细、96,096 位唯一客户、3,086 位主卖家；有效 GMV R$15.74M、AOV R$160.23、迟到率 8.11%、平均评分 4.156、复购率 3.12%。
- 有效 GMV = 状态非 canceled/unavailable 的订单商品价格 + 运费；迟到 = 实际签收晚于承诺送达；同一订单多条评价取最新一条（98,673 个订单）。
- 迟到效应：描述差 −1.73 分；OLS 控制州/品类/价格/运费/时效/件数/分期/月份后 −1.69 分（95% CI [−1.73, −1.65]），1–2 星概率 +44.1pp；倾向得分 10 层：−1.65 分 / +42.7pp。是条件关联，不是因果结论。
- 风险模型：LightGBM 仅用下单时点特征 + 时间展开的卖家历史迟到率（训练 <2018-04-01，测试之后）：AUC 0.6431、PR-AUC 0.0986（基线 0.5529 / 0.0749）；top-10% 捕获 20.2%（lift 2.02）、top-20% 捕获 34.45%（lift 1.72）。原始概率保留（等渗校准曾在时间外测试变差，已回退，不要重新加）。
- 卖家治理：≥20 单的 795 家活跃卖家中，46 家“高规模 × 高迟到”占活跃卖家 GMV 15.0%。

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

## 已知坑

- `analyze` 约 50–60 秒（OLS/PSM + LightGBM）；`build` 需要 raw CSV；CI 只跑聚合数据测试（缺 parquet 时自动跳过依赖 parquet 的测试）。
- `docs/data/sellers.json` 包含全部活跃卖家（供散点图）；改阈值/象限需同时改 `config.json` 与 `analyze.py` 文案。
- 看板由 `report.py` 生成 `docs/data/*.json`；图表是原生 JS，无构建步骤。
- 数据结束于 2018 年，回溯风险清单是 2018-08 的演示，不代表当下业务。
- 公开叙事以“有限人工先查谁”为主，不再使用“迟到值多少钱”或“能拦住迟到”；报告同时展示 top-K 精确率（top-20% 为 10.37%）和误报代价。
- 首页决策问题为“有限人工，应该先查哪些履约订单？”；总迟到率 8.11%（7,826/96,470）与关联分析样本迟到占比 7.99%（7,661/95,824）已在页面、README 和简报中分开。
- 模型排名优于基线不等于概率误差更小：Brier 0.06248 / log loss 0.24259 差于基线 0.05813 / 0.23435。页面显示 0–1 未校准排序分，不显示成 56.8% 一类个体概率。
- 关联回归控制项包含客户州、卖家州与“是否同州”；文档不再漏写 same_state。
- 公开术语见 `GLOSSARY.md`，保留原始 LightGBM 分数的原因见 `docs/adr/0001-keep-uncalibrated-risk-probabilities.md`；简历与面试材料放在本地被忽略的 `CAREER_PREP.md`，不进入公开 README。
- `py -3 -m shopops all` 现包含 `download`（有缓存则跳过）；`py -3 -m shopops test` 已修复 unittest discover 入口。
- 2026-12-23 工作区视觉/交互：保留 `#overview` 经营总览为默认首屏，桌面改为应用顶栏 + 侧边 Explorer + 分析上下文，移动端改为横向视图导航；加入 KPI 条、`Ctrl/Cmd+K` 快速跳转和独立 `workbench.css` / `workbench.js`。数据 JSON、统计口径、旧 URL 与字段不变；`brief.css` 保留但不再加载。
- 2026-12-23 数据搜索：`shopops/search_index.py` 在 `report` 时从本项目 `docs/data/*.json` 重建索引（870 条）；主界面常驻数据探索区，顶栏与 `Ctrl/Cmd+K` 聚焦该区域，可搜卖家 ID、`housewares`、“高迟到卖家”“人工有限先查哪些订单”并进入对应视图。公开界面不链接其他项目、作品集入口或 `DECISION_BRIEF.md`。
- 2026-12-24 独立化收尾：顶栏移除 `Project / ShopOps` 外壳；项目作为独立数据产品维护，不设作品集总入口或跨项目链接。

