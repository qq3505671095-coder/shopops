# ShopOps

ShopOps 是一个面向电商履约与人工排查容量的公开数据案例。它用订单级结果评估风险排序能支持什么决定，以及哪些结论不能从观察性数据中推出。

## 订单与经营口径

**Order**：
一条以 `order_id` 标识的购买记录，包含一个或多个 **Order Item**。
_Avoid_: Transaction, deal

**Order Item**：
**Order** 中的一行商品明细，包含商品价格、运费、卖家和商品属性。
_Avoid_: Package, shipment line

**Valid GMV**：
所有状态不为 canceled 或 unavailable 的 **Order** 中，**Order Item** 价格与运费之和，以巴西雷亚尔计。
_Avoid_: Revenue, profit, platform take rate

**Customer**：
由 `customer_unique_id` 识别的跨订单购买者。Olist 的 `customer_id` 更接近单次 **Order** 的客户记录，不能单独用来计算复购。
_Avoid_: Buyer account, customer_id

**Repeat Customer**：
在观察窗口内完成至少两个有效 **Order** 的 **Customer**。
_Avoid_: Retained user, active buyer

## 履约与评价

**Delivered Order**：
状态为 delivered 且存在客户签收时间的 **Order**。
_Avoid_: Completed order, valid order

**Promised Date**：
订单预计送达日期，代表向客户承诺的履约时点。
_Avoid_: Expected delivery time, SLA when not explicitly contractual

**Late Delivery**：
一个 **Delivered Order** 的实际客户签收时间晚于其 **Promised Date**。
_Avoid_: Delay, bad delivery, logistics failure

**Conditional Association**：
在观测协变量给定后，两个结果之间仍存在的统计关系；它不保证随机干预下的因果效应。
_Avoid_: Impact, causal effect

**Low-review Outcome**：
最终评分为 1 或 2 星的评价结果。项目报告其概率，而不使用含义模糊的“评价风险”。
_Avoid_: Review risk, bad review score as a continuous measure

## 卖家治理

**Active Seller**：
在分析的已签收订单中累计至少 20 单的主卖家。
_Avoid_: All sellers, shortlisted seller

**High-scale High-late Seller**：
同时位于 **Active Seller** 的 GMV 上四分位与迟到率上四分位的卖家。
_Avoid_: Bad seller, fraudulent seller

## 风险排序与人工容量

**Late-risk Score**：
模型在下单时点对一个 **Order** 给出的 0–1 未校准输出，只用于排序而不是自动判定或个体概率解释。
_Avoid_: Late probability as a guarantee, default risk

**Review Capacity**：
运营人员在给定周期内实际能够人工检查的订单数量或比例。
_Avoid_: Budget, staffing level

**Top-K Review Policy**：
按 **Late-risk Score** 从高到低，只把前 K 比例的订单放入 **Review Capacity** 的策略。
_Avoid_: Target all high-risk users, automatic rejection

**Top-K Precision**：
在 **Top-K Review Policy** 选中的订单中，最终发生 **Late Delivery** 的比例。
_Avoid_: Hit rate, accuracy

**Top-K Capture**：
在 **Top-K Review Policy** 选中订单中发现的 **Late Delivery** 数量，占全部迟到 **Order** 的比例。
_Avoid_: Coverage when referring to precision, sensitivity without defining population

**Lift**：
**Top-K Precision** 相对于测试集整体迟到率的倍数。
_Avoid_: Uplift, incremental effect
