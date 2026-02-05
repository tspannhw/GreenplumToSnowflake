"""
Function Conversion Rules - Greenplum to Snowflake function mappings
"""
from typing import Dict, List, Optional, Tuple
import re


FUNCTION_MAPPING = {
    'now()': 'CURRENT_TIMESTAMP()',
    'current_date': 'CURRENT_DATE()',
    'current_time': 'CURRENT_TIME()',
    'current_timestamp': 'CURRENT_TIMESTAMP()',
    'localtime': 'CURRENT_TIME()',
    'localtimestamp': 'CURRENT_TIMESTAMP()',
    'timeofday()': 'TO_VARCHAR(CURRENT_TIMESTAMP())',
    'age': 'DATEDIFF',
    'date_part': 'DATE_PART',
    'date_trunc': 'DATE_TRUNC',
    'extract': 'EXTRACT',
    'to_char': 'TO_VARCHAR',
    'to_date': 'TO_DATE',
    'to_timestamp': 'TO_TIMESTAMP',
    'to_number': 'TO_NUMBER',
    'chr': 'CHR',
    'ascii': 'ASCII',
    'concat': 'CONCAT',
    'concat_ws': 'CONCAT_WS',
    'format': 'CONCAT',
    'initcap': 'INITCAP',
    'left': 'LEFT',
    'length': 'LENGTH',
    'char_length': 'LENGTH',
    'character_length': 'LENGTH',
    'lower': 'LOWER',
    'upper': 'UPPER',
    'lpad': 'LPAD',
    'rpad': 'RPAD',
    'ltrim': 'LTRIM',
    'rtrim': 'RTRIM',
    'trim': 'TRIM',
    'btrim': 'TRIM',
    'md5': 'MD5',
    'overlay': 'INSERT',
    'position': 'POSITION',
    'strpos': 'POSITION',
    'repeat': 'REPEAT',
    'replace': 'REPLACE',
    'reverse': 'REVERSE',
    'right': 'RIGHT',
    'split_part': 'SPLIT_PART',
    'starts_with': 'STARTSWITH',
    'substr': 'SUBSTR',
    'substring': 'SUBSTR',
    'translate': 'TRANSLATE',
    'regexp_match': 'REGEXP_SUBSTR',
    'regexp_matches': 'REGEXP_SUBSTR_ALL',
    'regexp_replace': 'REGEXP_REPLACE',
    'regexp_split_to_array': 'SPLIT',
    'regexp_split_to_table': 'SPLIT_TO_TABLE',
    'abs': 'ABS',
    'ceil': 'CEIL',
    'ceiling': 'CEIL',
    'degrees': 'DEGREES',
    'div': 'DIV0',
    'exp': 'EXP',
    'floor': 'FLOOR',
    'ln': 'LN',
    'log': 'LOG',
    'log10': 'LOG',
    'mod': 'MOD',
    'pi': 'PI',
    'power': 'POWER',
    'pow': 'POW',
    'radians': 'RADIANS',
    'random': 'RANDOM',
    'round': 'ROUND',
    'sign': 'SIGN',
    'sqrt': 'SQRT',
    'trunc': 'TRUNC',
    'truncate': 'TRUNCATE',
    'sin': 'SIN',
    'cos': 'COS',
    'tan': 'TAN',
    'asin': 'ASIN',
    'acos': 'ACOS',
    'atan': 'ATAN',
    'atan2': 'ATAN2',
    'sinh': 'SINH',
    'cosh': 'COSH',
    'tanh': 'TANH',
    'greatest': 'GREATEST',
    'least': 'LEAST',
    'coalesce': 'COALESCE',
    'nullif': 'NULLIF',
    'ifnull': 'IFNULL',
    'nvl': 'NVL',
    'nvl2': 'NVL2',
    'avg': 'AVG',
    'count': 'COUNT',
    'max': 'MAX',
    'min': 'MIN',
    'sum': 'SUM',
    'stddev': 'STDDEV',
    'stddev_pop': 'STDDEV_POP',
    'stddev_samp': 'STDDEV_SAMP',
    'variance': 'VARIANCE',
    'var_pop': 'VAR_POP',
    'var_samp': 'VAR_SAMP',
    'corr': 'CORR',
    'covar_pop': 'COVAR_POP',
    'covar_samp': 'COVAR_SAMP',
    'regr_avgx': 'REGR_AVGX',
    'regr_avgy': 'REGR_AVGY',
    'regr_count': 'REGR_COUNT',
    'regr_intercept': 'REGR_INTERCEPT',
    'regr_r2': 'REGR_R2',
    'regr_slope': 'REGR_SLOPE',
    'regr_sxx': 'REGR_SXX',
    'regr_sxy': 'REGR_SXY',
    'regr_syy': 'REGR_SYY',
    'bit_and': 'BITAND_AGG',
    'bit_or': 'BITOR_AGG',
    'bool_and': 'BOOLAND_AGG',
    'bool_or': 'BOOLOR_AGG',
    'every': 'BOOLAND_AGG',
    'string_agg': 'LISTAGG',
    'array_agg': 'ARRAY_AGG',
    'row_number': 'ROW_NUMBER',
    'rank': 'RANK',
    'dense_rank': 'DENSE_RANK',
    'percent_rank': 'PERCENT_RANK',
    'cume_dist': 'CUME_DIST',
    'ntile': 'NTILE',
    'lag': 'LAG',
    'lead': 'LEAD',
    'first_value': 'FIRST_VALUE',
    'last_value': 'LAST_VALUE',
    'nth_value': 'NTH_VALUE',
    'json_extract_path': 'GET_PATH',
    'json_extract_path_text': 'GET_PATH',
    'jsonb_extract_path': 'GET_PATH',
    'jsonb_extract_path_text': 'GET_PATH',
    'json_array_length': 'ARRAY_SIZE',
    'jsonb_array_length': 'ARRAY_SIZE',
    'json_typeof': 'TYPEOF',
    'jsonb_typeof': 'TYPEOF',
    'to_json': 'TO_VARIANT',
    'to_jsonb': 'TO_VARIANT',
    'json_build_object': 'OBJECT_CONSTRUCT',
    'jsonb_build_object': 'OBJECT_CONSTRUCT',
    'json_build_array': 'ARRAY_CONSTRUCT',
    'jsonb_build_array': 'ARRAY_CONSTRUCT',
    'array_length': 'ARRAY_SIZE',
    'array_lower': '1',
    'array_upper': 'ARRAY_SIZE',
    'array_dims': 'ARRAY_SIZE',
    'cardinality': 'ARRAY_SIZE',
    'unnest': 'FLATTEN',
    'current_user': 'CURRENT_USER()',
    'current_schema': 'CURRENT_SCHEMA()',
    'current_database': 'CURRENT_DATABASE()',
    'session_user': 'CURRENT_USER()',
    'user': 'CURRENT_USER()',
    'pg_backend_pid': '0',
    'version': "CURRENT_VERSION()",
    'generate_series': 'GENERATOR',
}

UNSUPPORTED_FUNCTIONS = {
    'pg_sleep': 'No equivalent - use external orchestration',
    'pg_advisory_lock': 'Advisory locks not supported in Snowflake',
    'pg_advisory_unlock': 'Advisory locks not supported in Snowflake',
    'pg_try_advisory_lock': 'Advisory locks not supported in Snowflake',
    'setval': 'Use ALTER SEQUENCE ... SET ... instead',
    'nextval': 'Use IDENTITY columns or sequences',
    'currval': 'Use IDENTITY columns or sequences',
    'lastval': 'Use IDENTITY columns or sequences',
    'lo_create': 'Large objects not supported',
    'lo_import': 'Large objects not supported',
    'lo_export': 'Large objects not supported',
    'lo_unlink': 'Large objects not supported',
    'txid_current': 'Transaction IDs not exposed',
    'txid_current_snapshot': 'Transaction IDs not exposed',
    'pg_cancel_backend': 'Use SYSTEM$CANCEL_QUERY()',
    'pg_terminate_backend': 'Use SYSTEM$CANCEL_QUERY()',
    'pg_stat_get_activity': 'Use INFORMATION_SCHEMA or ACCOUNT_USAGE views',
    'to_tsvector': 'Full-text search not natively supported - use Cortex Search',
    'to_tsquery': 'Full-text search not natively supported - use Cortex Search',
    'plainto_tsquery': 'Full-text search not natively supported - use Cortex Search',
    'ts_rank': 'Full-text search not natively supported - use Cortex Search',
    'ts_rank_cd': 'Full-text search not natively supported - use Cortex Search',
}

COMPLEX_CONVERSIONS = {
    'make_interval': {
        'pattern': r"make_interval\s*\(([^)]*)\)",
        'conversion': "DATEADD(/* convert interval args */)",
        'note': "Requires manual argument mapping"
    },
    'age': {
        'pattern': r"age\s*\(\s*([^,)]+)\s*(?:,\s*([^)]+))?\s*\)",
        'conversion': "DATEDIFF('day', {2}, {1})",
        'note': "AGE returns interval, DATEDIFF returns number"
    },
    'date_part': {
        'pattern': r"date_part\s*\(\s*'([^']+)'\s*,\s*([^)]+)\s*\)",
        'conversion': "DATE_PART('{1}', {2})",
        'note': "Direct mapping with argument order"
    },
    'format': {
        'pattern': r"format\s*\(\s*'([^']+)'(?:\s*,\s*([^)]+))?\s*\)",
        'conversion': "CONCAT(/* manual format conversion */)",
        'note': "FORMAT with placeholders requires manual conversion"
    },
    'string_agg': {
        'pattern': r"string_agg\s*\(\s*([^,]+)\s*,\s*'([^']+)'\s*(?:ORDER BY\s+([^)]+))?\s*\)",
        'conversion': "LISTAGG({1}, '{2}') WITHIN GROUP (ORDER BY {3})",
        'note': "Add WITHIN GROUP clause for ordering"
    },
    'array_to_string': {
        'pattern': r"array_to_string\s*\(\s*([^,]+)\s*,\s*'([^']+)'\s*\)",
        'conversion': "ARRAY_TO_STRING({1}, '{2}')",
        'note': "Direct mapping available"
    },
    'generate_series': {
        'pattern': r"generate_series\s*\(\s*([^,]+)\s*,\s*([^,)]+)(?:\s*,\s*([^)]+))?\s*\)",
        'conversion': "TABLE(GENERATOR(ROWCOUNT => ({2} - {1} + 1)))",
        'note': "Use GENERATOR with ROWCOUNT"
    }
}


def convert_function(func_call: str) -> Tuple[str, List[str]]:
    func_call = func_call.strip()
    func_name_match = re.match(r'^(\w+)\s*\(', func_call, re.I)
    
    if not func_name_match:
        return func_call, []
    
    func_name = func_name_match.group(1).lower()
    notes = []
    
    if func_name in UNSUPPORTED_FUNCTIONS:
        notes.append(f"UNSUPPORTED: {func_name} - {UNSUPPORTED_FUNCTIONS[func_name]}")
        return f"/* {func_call} -- {UNSUPPORTED_FUNCTIONS[func_name]} */", notes
    
    if func_name in COMPLEX_CONVERSIONS:
        conv = COMPLEX_CONVERSIONS[func_name]
        notes.append(f"COMPLEX: {conv['note']}")
        return f"/* {func_call} -- requires manual conversion */", notes
    
    if func_name in FUNCTION_MAPPING:
        snowflake_func = FUNCTION_MAPPING[func_name]
        converted = re.sub(
            rf'\b{re.escape(func_name)}\s*\(',
            f'{snowflake_func}(',
            func_call,
            flags=re.I
        )
        return converted, notes
    
    notes.append(f"UNKNOWN: {func_name} - verify Snowflake equivalent")
    return func_call, notes


def get_function_compatibility(func_name: str) -> Dict:
    func_name = func_name.lower()
    
    if func_name in FUNCTION_MAPPING:
        return {
            'supported': True,
            'snowflake_equivalent': FUNCTION_MAPPING[func_name],
            'complexity': 'LOW',
            'notes': []
        }
    
    if func_name in UNSUPPORTED_FUNCTIONS:
        return {
            'supported': False,
            'snowflake_equivalent': None,
            'complexity': 'HIGH',
            'notes': [UNSUPPORTED_FUNCTIONS[func_name]]
        }
    
    if func_name in COMPLEX_CONVERSIONS:
        return {
            'supported': True,
            'snowflake_equivalent': COMPLEX_CONVERSIONS[func_name]['conversion'],
            'complexity': 'MEDIUM',
            'notes': [COMPLEX_CONVERSIONS[func_name]['note']]
        }
    
    return {
        'supported': None,
        'snowflake_equivalent': None,
        'complexity': 'UNKNOWN',
        'notes': ['Function not found in mapping - manual review required']
    }


def get_all_function_mappings() -> Dict[str, str]:
    return FUNCTION_MAPPING.copy()


def get_all_unsupported_functions() -> Dict[str, str]:
    return UNSUPPORTED_FUNCTIONS.copy()
