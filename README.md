# Greenplum to Snowflake Migration & Assessment Utility

A comprehensive tool for migrating Greenplum databases to Snowflake, including automated conversion of procedures, UDFs, SQL scripts, functions, triggers, tables, views, and indexes.

## Features

- **Assessment Reports**: Analyze Greenplum databases and generate migration complexity reports
- **Automated Conversion**: Convert DDL, DML, stored procedures, and functions
- **Compatibility Analysis**: Identify unsupported features and suggest alternatives
- **Architecture Diagrams**: Generate visual migration plans
- **Validation Scripts**: Verify converted code before deployment

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    Greenplum to Snowflake Converter                     │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐               │
│  │  Extractor   │───▶│  Converter   │───▶│  Validator   │               │
│  │   Module     │    │   Engine     │    │   Module     │               │
│  └──────────────┘    └──────────────┘    └──────────────┘               │
│         │                   │                   │                       │
│         ▼                   ▼                   ▼                       │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐               │
│  │  Greenplum   │    │   Mapping    │    │  Snowflake   │               │
│  │  Metadata    │    │   Rules      │    │   Output     │               │
│  └──────────────┘    └──────────────┘    └──────────────┘               │
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐    │
│  │                     Assessment Reporter                         │    │
│  │  • Complexity Scoring  • Risk Analysis  • Migration Timeline    │    │
│  └─────────────────────────────────────────────────────────────────┘    │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

## Installation

```bash
cd GreenplumToSnowflake
pip install -r requirements.txt
```

## Usage

### 1. Run Assessment
```bash
python -m gp2sf assess --host <greenplum_host> --database <db_name> --output assessment_report.md
```

### 2. Convert Database Objects
```bash
python -m gp2sf convert --input ./greenplum_ddl/ --output ./snowflake_ddl/
```

### 3. Generate Migration Plan
```bash
python -m gp2sf plan --assessment assessment_report.md --output migration_plan.md
```

## Project Structure

```
GreenplumToSnowflake/
├── gp2sf/
│   ├── __init__.py
│   ├── cli.py                    # Command-line interface
│   ├── extractor/                # Greenplum metadata extraction
│   │   ├── __init__.py
│   │   ├── metadata.py
│   │   ├── tables.py
│   │   ├── views.py
│   │   ├── procedures.py
│   │   └── functions.py
│   ├── converter/                # SQL conversion engine
│   │   ├── __init__.py
│   │   ├── engine.py
│   │   ├── ddl_converter.py
│   │   ├── dml_converter.py
│   │   ├── procedure_converter.py
│   │   ├── function_converter.py
│   │   └── rules/
│   │       ├── data_types.py
│   │       ├── functions.py
│   │       └── syntax.py
│   ├── assessment/               # Assessment and reporting
│   │   ├── __init__.py
│   │   ├── analyzer.py
│   │   ├── reporter.py
│   │   └── templates/
│   └── validator/                # Validation module
│       ├── __init__.py
│       └── syntax_validator.py
├── scripts/                      # Migration scripts
├── templates/                    # Report templates
├── tests/                        # Unit tests
├── docs/                         # Documentation
└── examples/                     # Example conversions
```

## Conversion Mapping Reference

| Greenplum | Snowflake | Notes |
|-----------|-----------|-------|
| SERIAL | IDENTITY | Auto-increment |
| BYTEA | BINARY | Binary data |
| TEXT | VARCHAR | Unlimited text |
| TIMESTAMP | TIMESTAMP_NTZ | Without timezone |
| TIMESTAMPTZ | TIMESTAMP_TZ | With timezone |
| ARRAY[] | ARRAY | Native arrays |
| JSON/JSONB | VARIANT | JSON storage |
| DISTRIBUTE BY | Clustering Keys | Distribution strategy |
| PARTITION BY | Automatic clustering | Partitioning |

## License

Apache 2.0
