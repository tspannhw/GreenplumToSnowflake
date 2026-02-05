# Greenplum to Snowflake Conversion Guide

## Overview

This document provides detailed guidance on converting Greenplum database objects to Snowflake equivalents using the GP2SF migration utility.

## Table of Contents

1. [Data Type Conversions](#data-type-conversions)
2. [DDL Conversions](#ddl-conversions)
3. [Function Conversions](#function-conversions)
4. [Procedure Conversions](#procedure-conversions)
5. [Trigger Replacements](#trigger-replacements)
6. [Query Syntax Changes](#query-syntax-changes)

---

## Data Type Conversions

### Numeric Types

| Greenplum | Snowflake | Notes |
|-----------|-----------|-------|
| `SMALLINT`, `INT2` | `SMALLINT` | Direct mapping |
| `INTEGER`, `INT`, `INT4` | `INTEGER` | Direct mapping |
| `BIGINT`, `INT8` | `BIGINT` | Direct mapping |
| `DECIMAL(p,s)`, `NUMERIC(p,s)` | `NUMBER(p,s)` | Same precision |
| `REAL`, `FLOAT4` | `FLOAT` | Single precision |
| `DOUBLE PRECISION`, `FLOAT8` | `FLOAT` | Double precision |
| `SERIAL` | `INTEGER IDENTITY` | Auto-increment |
| `BIGSERIAL` | `BIGINT IDENTITY` | Auto-increment |
| `MONEY` | `NUMBER(19,4)` | Currency type |

### String Types

| Greenplum | Snowflake | Notes |
|-----------|-----------|-------|
| `VARCHAR(n)` | `VARCHAR(n)` | Max 16777216 |
| `CHAR(n)` | `CHAR(n)` | Fixed length |
| `TEXT` | `VARCHAR(16777216)` | Max VARCHAR size |
| `BYTEA` | `BINARY` | Binary data |

### Date/Time Types

| Greenplum | Snowflake | Notes |
|-----------|-----------|-------|
| `DATE` | `DATE` | Direct mapping |
| `TIME` | `TIME` | Direct mapping |
| `TIMESTAMP` | `TIMESTAMP_NTZ` | Without timezone |
| `TIMESTAMPTZ` | `TIMESTAMP_TZ` | With timezone |
| `INTERVAL` | `VARCHAR(100)` | Requires manual handling |

### JSON and Complex Types

| Greenplum | Snowflake | Notes |
|-----------|-----------|-------|
| `JSON` | `VARIANT` | JSON storage |
| `JSONB` | `VARIANT` | Binary JSON |
| `ARRAY[]` | `ARRAY` | Native arrays |
| `UUID` | `VARCHAR(36)` | As string |
| `HSTORE` | `OBJECT` | Key-value store |

---

## DDL Conversions

### Table Creation

**Greenplum:**
```sql
CREATE TABLE sales (
    id SERIAL PRIMARY KEY,
    data JSONB,
    created_at TIMESTAMPTZ DEFAULT now()
) DISTRIBUTED BY (id)
WITH (appendonly=true, compresstype=zstd);
```

**Snowflake:**
```sql
CREATE TABLE sales (
    id INTEGER IDENTITY PRIMARY KEY,
    data VARIANT,
    created_at TIMESTAMP_TZ DEFAULT CURRENT_TIMESTAMP()
);
-- Optional: CLUSTER BY (id) for optimization
```

### Key Differences

1. **Distribution**: Remove `DISTRIBUTED BY` - Snowflake handles distribution automatically
2. **Storage Options**: Remove `WITH (appendonly, compresstype)` - Snowflake manages compression
3. **Partitioning**: Remove explicit partitions - Snowflake uses automatic micro-partitioning
4. **Clustering**: Use `CLUSTER BY` instead of `DISTRIBUTED BY` for query optimization

### External Tables

**Greenplum (gpfdist):**
```sql
CREATE EXTERNAL TABLE staging.data (
    id INTEGER,
    value TEXT
)
LOCATION ('gpfdist://server:8081/data.csv')
FORMAT 'CSV';
```

**Snowflake (Stage-based):**
```sql
-- Create stage
CREATE STAGE staging.my_stage
    URL = 's3://bucket/path/'
    CREDENTIALS = (AWS_KEY_ID='...' AWS_SECRET_KEY='...');

-- Create external table
CREATE EXTERNAL TABLE staging.data (
    id INTEGER AS (VALUE:c1::INTEGER),
    value VARCHAR AS (VALUE:c2::VARCHAR)
)
LOCATION = @staging.my_stage
FILE_FORMAT = (TYPE = CSV);
```

---

## Function Conversions

### Built-in Function Mappings

| Greenplum | Snowflake | Notes |
|-----------|-----------|-------|
| `now()` | `CURRENT_TIMESTAMP()` | Current time |
| `string_agg(col, sep)` | `LISTAGG(col, sep)` | String aggregation |
| `array_agg(col)` | `ARRAY_AGG(col)` | Array aggregation |
| `to_char(date, fmt)` | `TO_VARCHAR(date, fmt)` | Date formatting |
| `generate_series(a,b)` | `TABLE(GENERATOR(ROWCOUNT=>n))` | Series generation |
| `regexp_matches()` | `REGEXP_SUBSTR_ALL()` | Regex matching |

### User-Defined Functions

**Greenplum PL/pgSQL:**
```sql
CREATE FUNCTION calculate_tax(amount NUMERIC)
RETURNS NUMERIC AS $$
DECLARE
    tax_rate NUMERIC := 0.08;
BEGIN
    RETURN amount * tax_rate;
END;
$$ LANGUAGE plpgsql;
```

**Snowflake SQL:**
```sql
CREATE FUNCTION calculate_tax(amount NUMBER)
RETURNS NUMBER
LANGUAGE SQL
AS
$$
    SELECT amount * 0.08
$$;
```

**Snowflake with Procedural Logic:**
```sql
CREATE FUNCTION calculate_tax(amount NUMBER)
RETURNS NUMBER
LANGUAGE SQL
AS
$$
DECLARE
    tax_rate NUMBER := 0.08;
BEGIN
    RETURN amount * tax_rate;
END;
$$;
```

---

## Procedure Conversions

### Key Syntax Changes

| Greenplum | Snowflake |
|-----------|-----------|
| `RAISE NOTICE 'msg'` | `SYSTEM$LOG('INFO', 'msg')` |
| `RAISE EXCEPTION 'msg'` | `RAISE 'msg'` |
| `FOR rec IN SELECT ... LOOP` | `FOR rec IN (SELECT ...) DO` |
| `END LOOP` | `END FOR` |
| `FOUND` | `SQLROWCOUNT > 0` |
| `ROW_COUNT` | `SQLROWCOUNT` |
| `PERFORM query` | `EXECUTE IMMEDIATE 'query'` |
| `%ROWTYPE` | `OBJECT` |
| `RECORD` | `OBJECT` |

### Cursor Handling

**Greenplum:**
```sql
FOR order_rec IN SELECT * FROM orders WHERE status = 'pending' LOOP
    UPDATE orders SET status = 'processed' WHERE id = order_rec.id;
END LOOP;
```

**Snowflake:**
```sql
DECLARE
    c1 CURSOR FOR SELECT * FROM orders WHERE status = 'pending';
BEGIN
    FOR order_rec IN c1 DO
        UPDATE orders SET status = 'processed' WHERE id = order_rec.id;
    END FOR;
END;
```

---

## Trigger Replacements

Snowflake does not support traditional triggers. Use **Streams and Tasks** instead.

### Greenplum Trigger:
```sql
CREATE FUNCTION update_modified() RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tr_update
    BEFORE UPDATE ON my_table
    FOR EACH ROW EXECUTE FUNCTION update_modified();
```

### Snowflake Replacement:
```sql
-- 1. Create a stream to capture changes
CREATE STREAM my_table_stream ON TABLE my_table;

-- 2. Create a task to process changes
CREATE TASK process_updates
    WAREHOUSE = compute_wh
    SCHEDULE = '1 minute'
    WHEN SYSTEM$STREAM_HAS_DATA('my_table_stream')
AS
MERGE INTO my_table t
USING (
    SELECT id, CURRENT_TIMESTAMP() as new_ts
    FROM my_table_stream
    WHERE METADATA$ISUPDATE = TRUE
) s
ON t.id = s.id
WHEN MATCHED THEN UPDATE SET updated_at = s.new_ts;

-- 3. Enable the task
ALTER TASK process_updates RESUME;
```

---

## Query Syntax Changes

### Type Casting

**Greenplum:**
```sql
SELECT column::INTEGER, value::TEXT FROM table;
```

**Snowflake (both work):**
```sql
SELECT CAST(column AS INTEGER), CAST(value AS VARCHAR) FROM table;
-- or
SELECT column::INTEGER, value::VARCHAR FROM table;
```

### JSON Access

**Greenplum:**
```sql
SELECT data->>'key' AS value FROM table;
SELECT data->'nested'->>'field' AS field FROM table;
```

**Snowflake:**
```sql
SELECT data:key::VARCHAR AS value FROM table;
SELECT data:nested.field::VARCHAR AS field FROM table;
```

### DISTINCT ON

**Greenplum:**
```sql
SELECT DISTINCT ON (customer_id) *
FROM orders
ORDER BY customer_id, order_date DESC;
```

**Snowflake:**
```sql
SELECT * FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY order_date DESC) AS rn
    FROM orders
)
WHERE rn = 1;
-- or use QUALIFY
SELECT *
FROM orders
QUALIFY ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY order_date DESC) = 1;
```

### UPSERT (ON CONFLICT)

**Greenplum:**
```sql
INSERT INTO table (id, value)
VALUES (1, 'new')
ON CONFLICT (id) DO UPDATE SET value = EXCLUDED.value;
```

**Snowflake:**
```sql
MERGE INTO table t
USING (SELECT 1 AS id, 'new' AS value) s
ON t.id = s.id
WHEN MATCHED THEN UPDATE SET value = s.value
WHEN NOT MATCHED THEN INSERT (id, value) VALUES (s.id, s.value);
```

---

## Best Practices

### 1. Clustering Strategy
Replace distribution keys with clustering keys for query optimization:
```sql
ALTER TABLE orders CLUSTER BY (order_date, customer_id);
```

### 2. Use Search Optimization
For frequent point lookups:
```sql
ALTER TABLE customers ADD SEARCH OPTIMIZATION ON EQUALITY(email);
```

### 3. Leverage Dynamic Tables
Replace complex materialized view refresh logic:
```sql
CREATE DYNAMIC TABLE summary
    TARGET_LAG = '1 hour'
    WAREHOUSE = transform_wh
AS
SELECT ... FROM source_tables;
```

### 4. Use Snowpark for Complex UDFs
For Python/Java logic that's hard to convert:
```python
from snowflake.snowpark.functions import udf

@udf
def complex_calculation(x: float) -> float:
    # Python logic here
    return result
```

---

## Common Issues and Solutions

| Issue | Solution |
|-------|----------|
| `INTERVAL` arithmetic | Use `DATEADD()` and `DATEDIFF()` |
| Full-text search | Use Cortex Search service |
| Advisory locks | Remove - use application-level coordination |
| Table inheritance | Use views or table cloning |
| Custom aggregates | Rewrite as JavaScript or Python UDFs |
| Extensions (PostGIS, etc.) | Use native Snowflake functions or UDFs |

---

*For more information, refer to the [Snowflake Documentation](https://docs.snowflake.com/) and [SnowConvert](https://docs.snowflake.com/en/migrations/snowconvert-docs).*
