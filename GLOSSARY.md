# ShopOps

ShopOps 是有限人工容量下的电商履约风险排查台。它把时间外订单按迟到风险排序，支持订单与卖家下钻、本地排查记录和队列导出；它不自动拒单、不处罚卖家，也不把观察性关联写成因果结论。

## 订单与经营口径

**Order**：
一条以 `order_id` 标识的购买记录，包含一个或多个 **Order Item**。
_Avoid_: Transaction, deal

**Order Item**：
**Order** 中的一行商品明细，包含商品价格、运费、卖家和商品属性。
_Avoid_: Package, shipment line

**Seller Order Pair**：
一个 **Order** 与其中一个 **Order Item** 所属卖家的组合；同一订单有多个卖家时分别计入。
_Avoid_: Order as seller count, platform seller GMV

**Main Seller**：
订单级分析中用于代表该订单的主卖家字段；旧的主卖家象限报告使用它，不等同于 **Seller Order Pair**。
_Avoid_: All sellers in order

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
在卖家档案中，累计至少 20 个已签收 **Seller Order Pair** 的卖家。旧的主卖家分析使用另一套分母，不能与卖家档案直接混用。
_Avoid_: All sellers, shortlisted seller

**High-scale High-late Seller**：
同时位于 **Active Seller** 的 GMV 上四分位与迟到率上四分位的卖家。
_Avoid_: Bad seller, fraudulent seller

## 风险排序与人工容量

**Late-risk Score**：
模型在下单时点对一个 **Order** 给出的 0–1 未校准输出，只用于排序而不是自动判定或个体概率解释。
_Avoid_: Late probability as a guarantee, default risk

**Review Queue**：
在时间外窗口中按 **Late-risk Score** 从高到低排序，并按 **Review Capacity** 截取的前若干订单。
_Avoid_: Real-time queue, automatic rejection list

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

**Triage Status**：
运营人员在当前浏览器本地记录的排查状态：待核查、已联系卖家、无需处理；它不写回 Olist，也不代表真实干预效果。
_Avoid_: Intervention outcome, production workflow status
