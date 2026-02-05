-- Example Greenplum DDL for Testing Conversion
-- This file demonstrates various Greenplum-specific features

-- 1. Simple table with distribution
CREATE TABLE public.customers (
    customer_id SERIAL PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    full_name TEXT,
    metadata JSONB,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
) DISTRIBUTED BY (customer_id);

-- 2. Table with partitioning and storage options
CREATE TABLE public.orders (
    order_id BIGSERIAL,
    customer_id INTEGER REFERENCES customers(customer_id),
    order_date DATE NOT NULL,
    total_amount NUMERIC(12,2),
    status VARCHAR(20) DEFAULT 'pending',
    items JSONB,
    notes TEXT
)
WITH (appendonly=true, compresstype=zstd, compresslevel=3)
DISTRIBUTED BY (order_id)
PARTITION BY RANGE (order_date) (
    START ('2023-01-01') END ('2025-01-01') EVERY (INTERVAL '1 month')
);

-- 3. External table with gpfdist
CREATE EXTERNAL TABLE staging.import_data (
    id INTEGER,
    data TEXT,
    load_date DATE
)
LOCATION ('gpfdist://etl-server:8081/data/*.csv')
FORMAT 'CSV' (HEADER DELIMITER ',')
ENCODING 'UTF8';

-- 4. View with complex query
CREATE OR REPLACE VIEW analytics.customer_orders AS
SELECT 
    c.customer_id,
    c.full_name,
    c.email,
    COUNT(o.order_id) AS total_orders,
    SUM(o.total_amount) AS lifetime_value,
    MAX(o.order_date) AS last_order_date,
    COALESCE(c.metadata->>'tier', 'standard')::VARCHAR AS customer_tier
FROM public.customers c
LEFT JOIN public.orders o ON c.customer_id = o.customer_id
GROUP BY c.customer_id, c.full_name, c.email, c.metadata
HAVING COUNT(o.order_id) > 0;

-- 5. Materialized view
CREATE MATERIALIZED VIEW analytics.monthly_sales AS
SELECT 
    DATE_TRUNC('month', order_date) AS month,
    COUNT(*) AS order_count,
    SUM(total_amount) AS revenue,
    AVG(total_amount) AS avg_order_value
FROM public.orders
WHERE status = 'completed'
GROUP BY DATE_TRUNC('month', order_date)
WITH DATA
DISTRIBUTED BY (month);

-- 6. Function with PL/pgSQL
CREATE OR REPLACE FUNCTION public.calculate_discount(
    p_customer_id INTEGER,
    p_amount NUMERIC
) RETURNS NUMERIC AS $$
DECLARE
    v_tier TEXT;
    v_discount NUMERIC := 0;
BEGIN
    -- Get customer tier from metadata
    SELECT metadata->>'tier' INTO v_tier
    FROM customers
    WHERE customer_id = p_customer_id;
    
    -- Calculate discount based on tier
    CASE v_tier
        WHEN 'gold' THEN v_discount := p_amount * 0.15;
        WHEN 'silver' THEN v_discount := p_amount * 0.10;
        WHEN 'bronze' THEN v_discount := p_amount * 0.05;
        ELSE v_discount := 0;
    END CASE;
    
    RAISE NOTICE 'Customer % (tier: %) gets discount: %', p_customer_id, v_tier, v_discount;
    
    RETURN v_discount;
EXCEPTION
    WHEN OTHERS THEN
        RAISE NOTICE 'Error calculating discount: %', SQLERRM;
        RETURN 0;
END;
$$ LANGUAGE plpgsql VOLATILE;

-- 7. Procedure for data processing
CREATE OR REPLACE PROCEDURE public.process_daily_orders()
LANGUAGE plpgsql
AS $$
DECLARE
    v_order RECORD;
    v_processed INTEGER := 0;
BEGIN
    -- Process pending orders
    FOR v_order IN 
        SELECT order_id, customer_id, total_amount
        FROM orders
        WHERE status = 'pending'
        AND order_date = CURRENT_DATE - INTERVAL '1 day'
    LOOP
        -- Update order status
        UPDATE orders 
        SET status = 'processing',
            updated_at = now()
        WHERE order_id = v_order.order_id;
        
        v_processed := v_processed + 1;
    END LOOP;
    
    RAISE NOTICE 'Processed % orders', v_processed;
END;
$$;

-- 8. Trigger function and trigger
CREATE OR REPLACE FUNCTION public.update_timestamp()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tr_customers_update
    BEFORE UPDATE ON public.customers
    FOR EACH ROW
    EXECUTE FUNCTION public.update_timestamp();

-- 9. Complex query with CTEs and window functions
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

-- 10. Index (will be removed in conversion)
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_orders_date ON orders(order_date);
CREATE UNIQUE INDEX idx_customers_email ON customers(email);
