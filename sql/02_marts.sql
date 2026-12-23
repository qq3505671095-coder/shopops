-- Mart layer: reusable business-facing views.
CREATE OR REPLACE VIEW mart_monthly_kpi AS
SELECT
  purchase_month AS month,
  COUNT(*) AS orders,
  SUM(CASE WHEN is_valid_gmv = 1 THEN gmv ELSE 0 END) AS gmv,
  AVG(CASE WHEN is_valid_gmv = 1 THEN gmv END) AS aov,
  AVG(CASE WHEN is_delivered = 1 THEN is_late END) AS late_rate,
  AVG(CASE WHEN is_delivered = 1 AND review_score IS NOT NULL THEN review_score END) AS avg_review,
  AVG(CASE WHEN is_delivered = 1 AND review_score IS NOT NULL THEN is_low_review END) AS low_review_rate
FROM stg_orders
GROUP BY 1;

CREATE OR REPLACE VIEW mart_category AS
SELECT
  main_category AS category,
  COUNT(*) AS orders,
  SUM(gmv) AS gmv,
  AVG(is_late) AS late_rate,
  AVG(review_score) AS avg_review,
  AVG(is_low_review) AS low_review_rate,
  AVG(delivery_days) AS avg_delivery_days
FROM stg_orders
WHERE is_delivered = 1 AND main_category IS NOT NULL
GROUP BY 1;

CREATE OR REPLACE VIEW mart_seller AS
SELECT
  main_seller_id AS seller_id,
  main_seller_state AS seller_state,
  COUNT(*) AS orders,
  SUM(gmv) AS gmv,
  AVG(is_late) AS late_rate,
  AVG(review_score) AS avg_review,
  AVG(is_low_review) AS low_review_rate
FROM stg_orders
WHERE is_delivered = 1 AND main_seller_id IS NOT NULL
GROUP BY 1, 2;

CREATE OR REPLACE VIEW mart_state AS
SELECT
  customer_state AS state,
  COUNT(*) AS orders,
  SUM(gmv) AS gmv,
  AVG(is_late) AS late_rate,
  AVG(review_score) AS avg_review,
  AVG(is_low_review) AS low_review_rate,
  AVG(delivery_days) AS avg_delivery_days
FROM stg_orders
WHERE is_delivered = 1 AND customer_state IS NOT NULL
GROUP BY 1;

