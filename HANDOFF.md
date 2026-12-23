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
py -3 -m unittest discover -s tests -v
```

## 已知坑

- `analyze` 约 50–60 秒（OLS/PSM + LightGBM）；`build` 需要 raw CSV；CI 只跑聚合数据测试（缺 parquet 时自动跳过依赖 parquet 的测试）。
- `docs/data/sellers.json` 包含全部活跃卖家（供散点图）；改阈值/象限需同时改 `config.json` 与 `analyze.py` 文案。
- 看板由 `report.py` 生成 `docs/data/*.json`；图表是原生 JS，无构建步骤。
- 数据结束于 2018 年，回溯风险清单是 2018-08 的演示，不代表当下业务。

