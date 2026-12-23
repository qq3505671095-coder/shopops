-- name: monthly_gmv_and_late_rate
SELECT month, orders, ROUND(gmv, 2) AS gmv, ROUND(aov, 2) AS aov, ROUND(late_rate, 4) AS late_rate, ROUND(avg_review, 3) AS avg_review
FROM mart_monthly_kpi
ORDER BY month;

-- name: top_categories_by_gmv
SELECT category, orders, ROUND(gmv, 2) AS gmv, ROUND(late_rate, 4) AS late_rate, ROUND(avg_review, 3) AS avg_review
FROM mart_category
ORDER BY gmv DESC
LIMIT 10;

-- name: seller_concentration_top10_share
WITH ranked AS (
  SELECT seller_id, gmv, ROW_NUMBER() OVER (ORDER BY gmv DESC) AS rn,
         SUM(gmv) OVER () AS total_gmv
  FROM mart_seller
)
SELECT ROUND(SUM(CASE WHEN rn <= 10 THEN gmv ELSE 0 END) / MAX(total_gmv), 4) AS top10_gmv_share,
       ROUND(SUM(CASE WHEN rn <= 1 THEN gmv ELSE 0 END) / MAX(total_gmv), 4) AS top1_gmv_share,
       COUNT(*) AS sellers
FROM ranked;

-- name: seller_quadrant_high_scale_high_late
WITH active AS (
  SELECT * FROM mart_seller WHERE orders >= 20
), q AS (
  SELECT *, NTILE(4) OVER (ORDER BY gmv DESC) AS gmv_q, NTILE(4) OVER (ORDER BY late_rate DESC) AS late_q
  FROM active
)
SELECT seller_id, seller_state, orders, ROUND(gmv, 2) AS gmv, ROUND(late_rate, 4) AS late_rate, ROUND(avg_review, 3) AS avg_review
FROM q
WHERE gmv_q = 1 AND late_q = 1
ORDER BY gmv DESC
LIMIT 15;

-- name: late_vs_on_time_review_gap
SELECT is_late, COUNT(*) AS orders, ROUND(AVG(review_score), 3) AS avg_review,
       ROUND(AVG(is_low_review), 4) AS low_review_rate, ROUND(AVG(delivery_days), 2) AS avg_delivery_days
FROM stg_orders
WHERE is_delivered = 1 AND review_score IS NOT NULL AND is_late IS NOT NULL
GROUP BY 1 ORDER BY 1;

-- name: late_rate_by_customer_state_top10
SELECT * FROM mart_state ORDER BY orders DESC LIMIT 10;

-- name: repeat_purchase_distribution
WITH c AS (
  SELECT customer_unique_id, COUNT(*) AS orders
  FROM stg_orders WHERE is_valid_gmv = 1 GROUP BY 1
)
SELECT orders, COUNT(*) AS customers FROM c GROUP BY 1 ORDER BY 1;

-- name: cohort_retention_offset1
WITH first_purchase AS (
  SELECT customer_unique_id, MIN(purchase_month) AS cohort_month
  FROM stg_orders WHERE is_valid_gmv = 1 GROUP BY 1
), orders AS (
  SELECT DISTINCT customer_unique_id, purchase_month FROM stg_orders WHERE is_valid_gmv = 1
)
SELECT f.cohort_month, COUNT(DISTINCT CASE WHEN o.purchase_month = strftime(strptime(f.cohort_month || '-01', '%Y-%m-%d') + INTERVAL 1 MONTH, '%Y-%m') THEN o.customer_unique_id END)::DOUBLE
       / COUNT(DISTINCT f.customer_unique_id) AS retention_m1,
       COUNT(DISTINCT f.customer_unique_id) AS cohort_size
FROM first_purchase f
JOIN orders o USING (customer_unique_id)
GROUP BY 1 ORDER BY 1;

-- name: top_customers_by_gmv
SELECT customer_unique_id, COUNT(*) AS orders, ROUND(SUM(gmv), 2) AS gmv
FROM stg_orders WHERE is_valid_gmv = 1
GROUP BY 1 ORDER BY gmv DESC LIMIT 10;

-- name: freight_share_by_category
SELECT main_category AS category, ROUND(SUM(total_freight) / NULLIF(SUM(gmv), 0), 4) AS freight_share, COUNT(*) AS orders
FROM stg_orders WHERE is_delivered = 1 AND main_category IS NOT NULL
GROUP BY 1 ORDER BY orders DESC LIMIT 10;

-- name: category_late_experience
SELECT category, orders, ROUND(late_rate, 4) AS late_rate, ROUND(avg_review, 3) AS avg_review, ROUND(low_review_rate, 4) AS low_review_rate
FROM mart_category ORDER BY late_rate DESC LIMIT 10;

-- name: late_rate_monthly_trend
SELECT month, orders, late_rate, avg_delivery_days FROM (
  SELECT purchase_month AS month, COUNT(*) AS orders, ROUND(AVG(is_late), 4) AS late_rate, ROUND(AVG(delivery_days), 2) AS avg_delivery_days
  FROM stg_orders WHERE is_delivered = 1 GROUP BY 1
) ORDER BY month;

-- name: estimated_vs_actual_delivery
SELECT ROUND(AVG(estimated_days), 2) AS avg_estimated_days, ROUND(AVG(delivery_days), 2) AS avg_actual_days,
       ROUND(AVG(delivery_days - estimated_days), 2) AS avg_buffer_days, COUNT(*) AS delivered_orders
FROM stg_orders WHERE is_delivered = 1;

-- name: payment_type_mix
SELECT primary_payment_type, COUNT(*) AS orders, ROUND(AVG(payment_total), 2) AS avg_payment, ROUND(AVG(max_installments), 2) AS avg_installments
FROM stg_orders GROUP BY 1 ORDER BY orders DESC;

-- name: seller_cumulative_gmv_share
WITH s AS (
  SELECT seller_id, gmv, SUM(gmv) OVER (ORDER BY gmv DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cum_gmv,
         SUM(gmv) OVER () AS total_gmv, ROW_NUMBER() OVER (ORDER BY gmv DESC) AS rn
  FROM mart_seller
)
SELECT rn, seller_id, ROUND(gmv, 2) AS gmv, ROUND(cum_gmv / total_gmv, 4) AS cumulative_share
FROM s WHERE rn <= 20 ORDER BY rn;

