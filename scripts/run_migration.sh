#!/bin/bash
# GP2SF Migration Script - Example usage

echo "========================================"
echo "Greenplum to Snowflake Migration Utility"
echo "========================================"

# Configuration
GP_HOST="greenplum.example.com"
GP_PORT="5432"
GP_DATABASE="production_db"
GP_USER="gpadmin"

OUTPUT_DIR="./migration_output"
ASSESSMENT_FILE="${OUTPUT_DIR}/assessment_report.md"
CONVERTED_DIR="${OUTPUT_DIR}/converted_ddl"
PLAN_FILE="${OUTPUT_DIR}/migration_plan.md"

# Create output directory
mkdir -p "${OUTPUT_DIR}"
mkdir -p "${CONVERTED_DIR}"

echo ""
echo "Step 1: Running Assessment..."
echo "-----------------------------"

python -m gp2sf assess \
    --host "${GP_HOST}" \
    --port "${GP_PORT}" \
    --database "${GP_DATABASE}" \
    --user "${GP_USER}" \
    --output "${ASSESSMENT_FILE}" \
    --format markdown

if [ $? -eq 0 ]; then
    echo "✓ Assessment complete: ${ASSESSMENT_FILE}"
else
    echo "✗ Assessment failed"
    exit 1
fi

echo ""
echo "Step 2: Converting DDL Files..."
echo "-------------------------------"

# Convert all SQL files in source directory
if [ -d "./greenplum_ddl" ]; then
    python -m gp2sf convert \
        --input ./greenplum_ddl \
        --output "${CONVERTED_DIR}" \
        --recursive

    if [ $? -eq 0 ]; then
        echo "✓ DDL conversion complete: ${CONVERTED_DIR}"
    else
        echo "✗ Conversion failed"
        exit 1
    fi
else
    echo "⚠ No greenplum_ddl directory found, skipping conversion"
fi

echo ""
echo "Step 3: Generating Migration Plan..."
echo "------------------------------------"

# Generate migration plan from assessment
python -m gp2sf plan \
    --assessment "${OUTPUT_DIR}/assessment_report.json" \
    --output "${PLAN_FILE}"

if [ $? -eq 0 ]; then
    echo "✓ Migration plan generated: ${PLAN_FILE}"
else
    echo "⚠ Plan generation skipped (requires JSON assessment)"
fi

echo ""
echo "========================================"
echo "Migration Preparation Complete!"
echo "========================================"
echo ""
echo "Output files:"
echo "  - Assessment Report: ${ASSESSMENT_FILE}"
echo "  - Converted DDL: ${CONVERTED_DIR}/"
echo "  - Migration Plan: ${PLAN_FILE}"
echo ""
echo "Next steps:"
echo "  1. Review the assessment report for critical issues"
echo "  2. Test converted DDL in Snowflake development environment"
echo "  3. Plan data migration using Snowflake stages and COPY INTO"
echo ""
