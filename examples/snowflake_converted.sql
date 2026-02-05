-- Converted from Greenplum to Snowflake
-- Original file: greenplum_sample.sql
-- Conversion complexity: MEDIUM

-- 1. Simple table (DISTRIBUTED BY removed)
CREATE TABLE public.customers (
    customer_id INTEGER IDENTITY PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    full_name VARCHAR(16777216),
    metadata VARIANT,
    created_at TIMESTAMP_TZ DEFAULT CURRENT_TIMESTAMP(),
    updated_at TIMESTAMP_TZ DEFAULT CURRENT_TIMESTAMP()
);
-- Consider: CLUSTER BY (customer_id) for query optimization

-- 2. Table (partitioning and storage options removed - automatic in Snowflake)
CREATE TABLE public.orders (
    order_id BIGINT IDENTITY,
    customer_id INTEGER REFERENCES customers(customer_id),
    order_date DATE NOT NULL,
    total_amount NUMBER(12,2),
    status VARCHAR(20) DEFAULT 'pending',
    items VARIANT,
    notes VARCHAR(16777216)
);
-- Consider: CLUSTER BY (order_date, order_id) for time-series optimization

-- 3. External table (converted to Snowflake stage pattern)
-- First create an external stage:
/*
CREATE OR REPLACE STAGE staging.import_stage
  URL = 's3://your-bucket/data/'
  CREDENTIALS = (AWS_KEY_ID='...' AWS_SECRET_KEY='...')
  FILE_FORMAT = (TYPE = 'CSV' SKIP_HEADER = 1 FIELD_DELIMITER = ',');
*/

CREATE OR REPLACE EXTERNAL TABLE staging.import_data (
    id INTEGER AS (VALUE:c1::INTEGER),
    data VARCHAR AS (VALUE:c2::VARCHAR),
    load_date DATE AS (VALUE:c3::DATE)
)
WITH LOCATION = @staging.import_stage
FILE_FORMAT = (TYPE = 'CSV')
PATTERN = '.*[.]csv';

-- 4. View with converted syntax
CREATE OR REPLACE VIEW analytics.customer_orders AS
SELECT 
    c.customer_id,
    c.full_name,
    c.email,
    COUNT(o.order_id) AS total_orders,
    SUM(o.total_amount) AS lifetime_value,
    MAX(o.order_date) AS last_order_date,
    COALESCE(c.metadata::tier::VARCHAR, 'standard') AS customer_tier
FROM public.customers c
LEFT JOIN public.orders o ON c.customer_id = o.customer_id
GROUP BY c.customer_id, c.full_name, c.email, c.metadata
HAVING COUNT(o.order_id) > 0;

-- 5. Dynamic table (replacing materialized view)
CREATE OR REPLACE DYNAMIC TABLE analytics.monthly_sales
TARGET_LAG = '1 hour'
WAREHOUSE = TRANSFORM_WH
AS
SELECT 
    DATE_TRUNC('month', order_date) AS month,
    COUNT(*) AS order_count,
    SUM(total_amount) AS revenue,
    AVG(total_amount) AS avg_order_value
FROM public.orders
WHERE status = 'completed'
GROUP BY DATE_TRUNC('month', order_date);

-- 6. Function converted to Snowflake Scripting
CREATE OR REPLACE FUNCTION public.calculate_discount(
    p_customer_id INTEGER,
    p_amount NUMBER(12,2)
)
RETURNS NUMBER(12,2)
LANGUAGE SQL
AS
$$
DECLARE
    v_tier VARCHAR;
    v_discount NUMBER(12,2) := 0;
BEGIN
    -- Get customer tier from metadata
    SELECT metadata:tier::VARCHAR INTO v_tier
    FROM customers
    WHERE customer_id = p_customer_id;
    
    -- Calculate discount based on tier
    CASE v_tier
        WHEN 'gold' THEN v_discount := p_amount * 0.15;
        WHEN 'silver' THEN v_discount := p_amount * 0.10;
        WHEN 'bronze' THEN v_discount := p_amount * 0.05;
        ELSE v_discount := 0;
    END CASE;
    
    -- SYSTEM$LOG('INFO', 'Customer ' || p_customer_id || ' (tier: ' || v_tier || ') gets discount: ' || v_discount);
    
    RETURN v_discount;
EXCEPTION
    WHEN OTHER THEN
        RETURN 0;
END;
$$;

-- 7. Procedure converted to Snowflake Scripting
CREATE OR REPLACE PROCEDURE public.process_daily_orders()
RETURNS VARCHAR
LANGUAGE SQL
EXECUTE AS CALLER
AS
$$
DECLARE
    v_processed INTEGER := 0;
    c1 CURSOR FOR
        SELECT order_id, customer_id, total_amount
        FROM orders
        WHERE status = 'pending'
        AND order_date = DATEADD('day', -1, CURRENT_DATE());
BEGIN
    -- Process pending orders using cursor
    FOR record IN c1 DO
        -- Update order status
        UPDATE orders 
        SET status = 'processing',
            updated_at = CURRENT_TIMESTAMP()
        WHERE order_id = record.order_id;
        
        v_processed := v_processed + 1;
    END FOR;
    
    RETURN 'Processed ' || v_processed || ' orders';
END;
$$;

-- 8. Trigger replacement using Stream and Task
-- Stream to capture changes
CREATE OR REPLACE STREAM public.customers_stream ON TABLE public.customers;

-- Task to process updates (replaces trigger functionality)
CREATE OR REPLACE TASK public.update_customer_timestamps
    WAREHOUSE = PROCESS_WH
    SCHEDULE = '1 minute'
    WHEN SYSTEM$STREAM_HAS_DATA('public.customers_stream')
AS
MERGE INTO public.customers t
USING (
    SELECT 
        customer_id,
        CURRENT_TIMESTAMP() as new_updated_at
    FROM public.customers_stream
    WHERE METADATA$ACTION = 'INSERT'
    OR METADATA$ISUPDATE = TRUE
) s
ON t.customer_id = s.customer_id
WHEN MATCHED THEN UPDATE SET updated_at = s.new_updated_at;

-- Enable the task
-- ALTER TASK public.update_customer_timestamps RESUME;

-- 9. Complex query (syntax compatible with Snowflake)
WITH daily_sales AS (
    SELECT 
        order_date,
        customer_id,
        total_amount,
        ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY order_date DESC) as rn,
        SUM(total_amount) OVER (PARTITION BY customer_id ORDER BY order_date 
                                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) as running_total
    FROM orders
    WHERE status = 'completed'
),
customer_stats AS (
    SELECT 
        customer_id,
        COUNT(*) AS order_count,
        AVG(total_amount) AS avg_amount
    FROM daily_sales
    GROUP BY customer_id
)
SELECT 
    c.customer_id,
    c.full_name,
    cs.order_count,
    cs.avg_amount,
    ds.running_total AS latest_running_total
FROM customers c
JOIN customer_stats cs ON c.customer_id = cs.customer_id
JOIN daily_sales ds ON c.customer_id = ds.customer_id AND ds.rn = 1
WHERE cs.order_count >= 5;

-- 10. Indexes removed (not needed in Snowflake)
-- Snowflake uses automatic micro-partitioning
-- For query optimization, use CLUSTER BY on frequently filtered columns:
-- ALTER TABLE orders CLUSTER BY (customer_id, order_date);
-- ALTER TABLE customers CLUSTER BY (customer_id);
