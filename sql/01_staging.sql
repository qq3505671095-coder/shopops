-- Staging layer: raw processed tables as views over committed Parquet files.
CREATE OR REPLACE VIEW stg_orders AS
SELECT * FROM read_parquet('data/processed/orders_master.parquet');

CREATE OR REPLACE VIEW stg_items AS
SELECT * FROM read_parquet('data/processed/order_items_enriched.parquet');

