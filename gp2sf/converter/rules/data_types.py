"""
Data Type Conversion Rules - Greenplum to Snowflake type mappings
"""
from typing import Dict, Optional, Tuple
import re


DATA_TYPE_MAPPING = {
    'smallint': 'SMALLINT',
    'int2': 'SMALLINT',
    'integer': 'INTEGER',
    'int': 'INTEGER',
    'int4': 'INTEGER',
    'bigint': 'BIGINT',
    'int8': 'BIGINT',
    'decimal': 'NUMBER',
    'numeric': 'NUMBER',
    'real': 'FLOAT',
    'float4': 'FLOAT',
    'double precision': 'FLOAT',
    'float8': 'FLOAT',
    'float': 'FLOAT',
    'smallserial': 'SMALLINT IDENTITY',
    'serial': 'INTEGER IDENTITY',
    'serial2': 'SMALLINT IDENTITY',
    'serial4': 'INTEGER IDENTITY',
    'serial8': 'BIGINT IDENTITY',
    'bigserial': 'BIGINT IDENTITY',
    'money': 'NUMBER(19,4)',
    'character varying': 'VARCHAR',
    'varchar': 'VARCHAR',
    'character': 'CHAR',
    'char': 'CHAR',
    'bpchar': 'CHAR',
    'text': 'VARCHAR(16777216)',
    'bytea': 'BINARY',
    'timestamp without time zone': 'TIMESTAMP_NTZ',
    'timestamp': 'TIMESTAMP_NTZ',
    'timestamp with time zone': 'TIMESTAMP_TZ',
    'timestamptz': 'TIMESTAMP_TZ',
    'date': 'DATE',
    'time without time zone': 'TIME',
    'time': 'TIME',
    'time with time zone': 'TIME',
    'timetz': 'TIME',
    'interval': 'VARCHAR(100)',
    'boolean': 'BOOLEAN',
    'bool': 'BOOLEAN',
    'enum': 'VARCHAR(255)',
    'point': 'OBJECT',
    'line': 'OBJECT',
    'lseg': 'OBJECT',
    'box': 'OBJECT',
    'path': 'OBJECT',
    'polygon': 'OBJECT',
    'circle': 'OBJECT',
    'inet': 'VARCHAR(45)',
    'cidr': 'VARCHAR(45)',
    'macaddr': 'VARCHAR(17)',
    'macaddr8': 'VARCHAR(23)',
    'bit': 'VARCHAR',
    'bit varying': 'VARCHAR',
    'varbit': 'VARCHAR',
    'tsvector': 'VARCHAR(16777216)',
    'tsquery': 'VARCHAR(16777216)',
    'uuid': 'VARCHAR(36)',
    'xml': 'VARIANT',
    'json': 'VARIANT',
    'jsonb': 'VARIANT',
    'int4range': 'VARIANT',
    'int8range': 'VARIANT',
    'numrange': 'VARIANT',
    'tsrange': 'VARIANT',
    'tstzrange': 'VARIANT',
    'daterange': 'VARIANT',
    'oid': 'INTEGER',
    'regproc': 'VARCHAR(255)',
    'regprocedure': 'VARCHAR(255)',
    'regoper': 'VARCHAR(255)',
    'regoperator': 'VARCHAR(255)',
    'regclass': 'VARCHAR(255)',
    'regtype': 'VARCHAR(255)',
    'regrole': 'VARCHAR(255)',
    'regnamespace': 'VARCHAR(255)',
    'regconfig': 'VARCHAR(255)',
    'regdictionary': 'VARCHAR(255)',
    'pg_lsn': 'VARCHAR(255)',
}

ARRAY_TYPE_PATTERN = re.compile(r'^(.+?)(\[\])+$')
NUMERIC_PATTERN = re.compile(r'^(numeric|decimal)\s*\(\s*(\d+)\s*(?:,\s*(\d+))?\s*\)$', re.I)
VARCHAR_PATTERN = re.compile(r'^(varchar|character varying)\s*\(\s*(\d+)\s*\)$', re.I)
CHAR_PATTERN = re.compile(r'^(char|character)\s*\(\s*(\d+)\s*\)$', re.I)


def convert_data_type(gp_type: str) -> str:
    gp_type = gp_type.strip().lower()
    
    array_match = ARRAY_TYPE_PATTERN.match(gp_type)
    if array_match:
        base_type = array_match.group(1)
        snowflake_base = convert_data_type(base_type)
        return 'ARRAY'
    
    numeric_match = NUMERIC_PATTERN.match(gp_type)
    if numeric_match:
        precision = numeric_match.group(2)
        scale = numeric_match.group(3) or '0'
        return f'NUMBER({precision},{scale})'
    
    varchar_match = VARCHAR_PATTERN.match(gp_type)
    if varchar_match:
        length = int(varchar_match.group(2))
        max_len = min(length, 16777216)
        return f'VARCHAR({max_len})'
    
    char_match = CHAR_PATTERN.match(gp_type)
    if char_match:
        length = char_match.group(2)
        return f'CHAR({length})'
    
    if gp_type in DATA_TYPE_MAPPING:
        return DATA_TYPE_MAPPING[gp_type]
    
    if gp_type.startswith('timestamp'):
        if 'with time zone' in gp_type:
            return 'TIMESTAMP_TZ'
        return 'TIMESTAMP_NTZ'
    
    if gp_type.startswith('time'):
        return 'TIME'
    
    return 'VARIANT'


def get_type_compatibility(gp_type: str) -> Dict:
    snowflake_type = convert_data_type(gp_type)
    gp_type_lower = gp_type.lower()
    
    issues = []
    notes = []
    
    if 'interval' in gp_type_lower:
        issues.append("INTERVAL type not natively supported - requires manual conversion logic")
        notes.append("Consider using TIMESTAMPDIFF() or date arithmetic")
    
    if 'money' in gp_type_lower:
        notes.append("MONEY type converted to NUMBER(19,4) - verify precision requirements")
    
    if 'serial' in gp_type_lower:
        notes.append("SERIAL converted to IDENTITY - verify auto-increment behavior")
    
    if gp_type_lower in ('tsvector', 'tsquery'):
        issues.append("Full-text search types not supported - manual refactoring required")
        notes.append("Consider Snowflake Cortex Search for text search functionality")
    
    if gp_type_lower in ('point', 'line', 'lseg', 'box', 'path', 'polygon', 'circle'):
        issues.append("Geometric types not natively supported - stored as OBJECT")
        notes.append("Consider GEOGRAPHY type for geospatial data")
    
    if gp_type_lower in ('inet', 'cidr', 'macaddr', 'macaddr8'):
        notes.append("Network types converted to VARCHAR - no validation enforcement")
    
    if 'json' in gp_type_lower:
        notes.append("JSON/JSONB converted to VARIANT - query syntax may differ")
    
    if 'text' in gp_type_lower:
        notes.append("TEXT converted to VARCHAR(16777216) - max Snowflake VARCHAR size")
    
    if ARRAY_TYPE_PATTERN.match(gp_type.lower()):
        notes.append("Array type converted to ARRAY - verify element type handling")
    
    return {
        'source_type': gp_type,
        'target_type': snowflake_type,
        'compatible': len(issues) == 0,
        'issues': issues,
        'notes': notes,
        'complexity': 'HIGH' if issues else ('MEDIUM' if notes else 'LOW')
    }


def generate_cast_expression(column: str, gp_type: str) -> Optional[str]:
    gp_type_lower = gp_type.lower()
    
    if 'interval' in gp_type_lower:
        return f"-- {column}: INTERVAL requires manual conversion"
    
    if gp_type_lower == 'money':
        return f"CAST({column} AS NUMBER(19,4))"
    
    if gp_type_lower in ('inet', 'cidr'):
        return f"CAST({column} AS VARCHAR(45))"
    
    if gp_type_lower == 'uuid':
        return f"CAST({column} AS VARCHAR(36))"
    
    return None


def get_all_type_mappings() -> Dict[str, str]:
    return DATA_TYPE_MAPPING.copy()
