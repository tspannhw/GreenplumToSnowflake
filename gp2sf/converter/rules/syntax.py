"""
Syntax Conversion Rules - Greenplum to Snowflake SQL syntax transformations
"""
from typing import Dict, List, Tuple
import re


SYNTAX_PATTERNS = [
    {
        'name': 'boolean_literals',
        'pattern': r"\b(true|false)\b",
        'replacement': lambda m: m.group(1).upper(),
        'note': 'Boolean literals uppercase'
    },
    {
        'name': 'serial_to_identity',
        'pattern': r'\b(SMALL)?SERIAL\b',
        'replacement': lambda m: f"{'SMALLINT' if m.group(1) else 'INTEGER'} IDENTITY",
        'note': 'SERIAL converted to IDENTITY'
    },
    {
        'name': 'bigserial_to_identity',
        'pattern': r'\bBIGSERIAL\b',
        'replacement': 'BIGINT IDENTITY',
        'note': 'BIGSERIAL converted to BIGINT IDENTITY'
    },
    {
        'name': 'double_colon_cast',
        'pattern': r'(\w+)::(\w+(?:\([^)]*\))?)',
        'replacement': lambda m: f"CAST({m.group(1)} AS {m.group(2)})",
        'note': ':: cast syntax converted to CAST()'
    },
    {
        'name': 'ilike_to_ilike',
        'pattern': r'\bILIKE\b',
        'replacement': 'ILIKE',
        'note': 'ILIKE supported in Snowflake'
    },
    {
        'name': 'similar_to',
        'pattern': r'\bSIMILAR\s+TO\b',
        'replacement': 'RLIKE',
        'note': 'SIMILAR TO converted to RLIKE'
    },
    {
        'name': 'distinct_on',
        'pattern': r'SELECT\s+DISTINCT\s+ON\s*\(([^)]+)\)',
        'replacement': lambda m: f"SELECT /* DISTINCT ON requires QUALIFY with ROW_NUMBER() */",
        'note': 'DISTINCT ON requires manual conversion to QUALIFY'
    },
    {
        'name': 'returning_clause',
        'pattern': r'\bRETURNING\s+\*',
        'replacement': '/* RETURNING not supported - use separate SELECT */',
        'note': 'RETURNING clause not supported'
    },
    {
        'name': 'returning_columns',
        'pattern': r'\bRETURNING\s+(\w+(?:\s*,\s*\w+)*)',
        'replacement': lambda m: f"/* RETURNING {m.group(1)} not supported - use separate SELECT */",
        'note': 'RETURNING clause not supported'
    },
    {
        'name': 'array_constructor',
        'pattern': r"ARRAY\s*\[([^\]]*)\]",
        'replacement': lambda m: f"ARRAY_CONSTRUCT({m.group(1)})",
        'note': 'ARRAY[] converted to ARRAY_CONSTRUCT()'
    },
    {
        'name': 'array_any',
        'pattern': r"=\s*ANY\s*\(([^)]+)\)",
        'replacement': lambda m: f"IN ({m.group(1)})",
        'note': '= ANY() converted to IN'
    },
    {
        'name': 'array_all',
        'pattern': r"<>\s*ALL\s*\(([^)]+)\)",
        'replacement': lambda m: f"NOT IN ({m.group(1)})",
        'note': '<> ALL() converted to NOT IN'
    },
    {
        'name': 'limit_all',
        'pattern': r'\bLIMIT\s+ALL\b',
        'replacement': '',
        'note': 'LIMIT ALL removed (no limit)'
    },
    {
        'name': 'offset_without_limit',
        'pattern': r'(?<!LIMIT\s+\d+\s+)OFFSET\s+(\d+)',
        'replacement': lambda m: f"LIMIT 999999999999 OFFSET {m.group(1)}",
        'note': 'OFFSET requires LIMIT in Snowflake'
    },
    {
        'name': 'json_arrow_operator',
        'pattern': r"(\w+)->>'([^']+)'",
        'replacement': lambda m: f"{m.group(1)}::{m.group(2)}::VARCHAR",
        'note': 'JSON ->> converted to ::key::VARCHAR'
    },
    {
        'name': 'json_arrow_object',
        'pattern': r"(\w+)->(\d+)",
        'replacement': lambda m: f"{m.group(1)}[{m.group(2)}]",
        'note': 'JSON -> index converted to [] notation'
    },
    {
        'name': 'json_hash_path',
        'pattern': r"(\w+)#>'([^']+)'",
        'replacement': lambda m: f"GET_PATH({m.group(1)}, '{m.group(2)}')",
        'note': 'JSON #> converted to GET_PATH'
    },
    {
        'name': 'concatenation_operator',
        'pattern': r'\|\|',
        'replacement': '||',
        'note': 'String concatenation supported'
    },
    {
        'name': 'at_time_zone',
        'pattern': r"AT\s+TIME\s+ZONE\s+'([^']+)'",
        'replacement': lambda m: f"CONVERT_TIMEZONE('{m.group(1)}', {{column}})",
        'note': 'AT TIME ZONE converted to CONVERT_TIMEZONE'
    },
    {
        'name': 'interval_literal',
        'pattern': r"INTERVAL\s+'([^']+)'",
        'replacement': lambda m: f"/* INTERVAL '{m.group(1)}' - use DATEADD() */",
        'note': 'INTERVAL literals require DATEADD conversion'
    },
    {
        'name': 'lock_table',
        'pattern': r'\bLOCK\s+TABLE\b[^;]*;?',
        'replacement': '/* LOCK TABLE not supported in Snowflake */',
        'note': 'LOCK TABLE not supported'
    },
    {
        'name': 'vacuum',
        'pattern': r'\bVACUUM\b[^;]*;?',
        'replacement': '/* VACUUM not needed in Snowflake - automatic optimization */',
        'note': 'VACUUM automatic in Snowflake'
    },
    {
        'name': 'analyze',
        'pattern': r'\bANALYZE\b[^;]*;?',
        'replacement': '/* ANALYZE not needed in Snowflake - automatic statistics */',
        'note': 'ANALYZE automatic in Snowflake'
    },
    {
        'name': 'cluster',
        'pattern': r'\bCLUSTER\b[^;]*;?',
        'replacement': '/* CLUSTER not supported - use clustering keys instead */',
        'note': 'Use clustering keys for physical ordering'
    },
    {
        'name': 'reindex',
        'pattern': r'\bREINDEX\b[^;]*;?',
        'replacement': '/* REINDEX not supported - Snowflake manages indexes automatically */',
        'note': 'Indexing automatic in Snowflake'
    },
    {
        'name': 'on_conflict_do_update',
        'pattern': r'ON\s+CONFLICT\s*\([^)]+\)\s*DO\s+UPDATE',
        'replacement': '/* ON CONFLICT requires MERGE statement */',
        'note': 'Use MERGE for upsert operations'
    },
    {
        'name': 'on_conflict_do_nothing',
        'pattern': r'ON\s+CONFLICT\s*(?:\([^)]+\))?\s*DO\s+NOTHING',
        'replacement': '/* ON CONFLICT DO NOTHING - use INSERT IGNORE or MERGE */',
        'note': 'Use conditional INSERT or MERGE'
    },
    {
        'name': 'for_update',
        'pattern': r'\bFOR\s+UPDATE\b(?:\s+OF\s+\w+)?(?:\s+NOWAIT)?(?:\s+SKIP\s+LOCKED)?',
        'replacement': '/* FOR UPDATE not supported - Snowflake uses MVCC */',
        'note': 'Row-level locking not needed in Snowflake'
    },
    {
        'name': 'for_share',
        'pattern': r'\bFOR\s+SHARE\b',
        'replacement': '/* FOR SHARE not supported - Snowflake uses MVCC */',
        'note': 'Row-level locking not needed in Snowflake'
    },
    {
        'name': 'lateral_join',
        'pattern': r'\bLATERAL\b',
        'replacement': 'LATERAL',
        'note': 'LATERAL supported in Snowflake'
    },
    {
        'name': 'tablesample',
        'pattern': r'TABLESAMPLE\s+(\w+)\s*\(\s*(\d+)\s*\)',
        'replacement': lambda m: f"SAMPLE ({m.group(2)})",
        'note': 'TABLESAMPLE converted to SAMPLE'
    },
    {
        'name': 'fetch_first',
        'pattern': r'FETCH\s+FIRST\s+(\d+)\s+ROWS?\s+ONLY',
        'replacement': lambda m: f"LIMIT {m.group(1)}",
        'note': 'FETCH FIRST converted to LIMIT'
    },
    {
        'name': 'within_group',
        'pattern': r'WITHIN\s+GROUP\s*\(',
        'replacement': 'WITHIN GROUP (',
        'note': 'WITHIN GROUP supported'
    },
    {
        'name': 'filter_clause',
        'pattern': r'\bFILTER\s*\(\s*WHERE\s+([^)]+)\s*\)',
        'replacement': lambda m: f"/* FILTER clause - use CASE: SUM(CASE WHEN {m.group(1)} THEN ... END) */",
        'note': 'FILTER clause requires CASE conversion'
    },
    {
        'name': 'grouping_sets',
        'pattern': r'\bGROUPING\s+SETS\b',
        'replacement': 'GROUPING SETS',
        'note': 'GROUPING SETS supported'
    },
    {
        'name': 'rollup',
        'pattern': r'\bROLLUP\b',
        'replacement': 'ROLLUP',
        'note': 'ROLLUP supported'
    },
    {
        'name': 'cube',
        'pattern': r'\bCUBE\b',
        'replacement': 'CUBE',
        'note': 'CUBE supported'
    },
]

DDL_PATTERNS = [
    {
        'name': 'distributed_by',
        'pattern': r'\bDISTRIBUTED\s+BY\s*\([^)]+\)',
        'replacement': '/* DISTRIBUTED BY - use CLUSTER BY for similar optimization */',
        'note': 'Distribution managed automatically; use clustering for optimization'
    },
    {
        'name': 'distributed_randomly',
        'pattern': r'\bDISTRIBUTED\s+RANDOMLY\b',
        'replacement': '/* DISTRIBUTED RANDOMLY - automatic in Snowflake */',
        'note': 'Distribution automatic in Snowflake'
    },
    {
        'name': 'distributed_replicated',
        'pattern': r'\bDISTRIBUTED\s+REPLICATED\b',
        'replacement': '/* DISTRIBUTED REPLICATED - not needed in Snowflake */',
        'note': 'Replication managed automatically'
    },
    {
        'name': 'partition_by_range',
        'pattern': r'PARTITION\s+BY\s+RANGE\s*\([^)]+\)',
        'replacement': '/* PARTITION BY RANGE - use automatic clustering */',
        'note': 'Partitioning automatic; use CLUSTER BY for optimization'
    },
    {
        'name': 'partition_by_list',
        'pattern': r'PARTITION\s+BY\s+LIST\s*\([^)]+\)',
        'replacement': '/* PARTITION BY LIST - use automatic clustering */',
        'note': 'Partitioning automatic; use CLUSTER BY for optimization'
    },
    {
        'name': 'with_oids',
        'pattern': r'\bWITH\s+OIDS\b',
        'replacement': '/* WITH OIDS not supported */',
        'note': 'OIDs not supported in Snowflake'
    },
    {
        'name': 'without_oids',
        'pattern': r'\bWITHOUT\s+OIDS\b',
        'replacement': '',
        'note': 'WITHOUT OIDS removed (default)'
    },
    {
        'name': 'inherits',
        'pattern': r'\bINHERITS\s*\([^)]+\)',
        'replacement': '/* INHERITS not supported - use views or clone */',
        'note': 'Table inheritance not supported'
    },
    {
        'name': 'tablespace',
        'pattern': r'\bTABLESPACE\s+\w+',
        'replacement': '/* TABLESPACE managed automatically */',
        'note': 'Tablespaces managed by Snowflake'
    },
    {
        'name': 'storage_parameters',
        'pattern': r'\bWITH\s*\(\s*(?:appendonly|orientation|compresstype|compresslevel|blocksize|checksum|fillfactor|autovacuum)[^)]*\)',
        'replacement': '/* Storage parameters managed automatically */',
        'note': 'Storage optimization automatic in Snowflake'
    },
    {
        'name': 'unlogged_table',
        'pattern': r'\bUNLOGGED\b',
        'replacement': '/* UNLOGGED - use TRANSIENT table for similar behavior */',
        'note': 'Consider TRANSIENT tables for temporary data'
    },
    {
        'name': 'temp_on_commit',
        'pattern': r'ON\s+COMMIT\s+(PRESERVE\s+ROWS|DELETE\s+ROWS|DROP)',
        'replacement': lambda m: '/* ON COMMIT behavior managed by temp table type */',
        'note': 'Use appropriate temporary table type'
    },
    {
        'name': 'create_index',
        'pattern': r'CREATE\s+(UNIQUE\s+)?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)\s+ON\s+(\w+(?:\.\w+)?)\s*\([^)]+\)',
        'replacement': lambda m: f"/* INDEX {m.group(2)} on {m.group(3)} - use CLUSTER BY instead */",
        'note': 'Indexes not needed; use clustering keys'
    },
    {
        'name': 'create_trigger',
        'pattern': r'CREATE\s+(?:OR\s+REPLACE\s+)?TRIGGER\s+\w+',
        'replacement': '/* TRIGGER - use Snowflake Streams and Tasks instead */',
        'note': 'Triggers not supported; use Streams and Tasks'
    },
    {
        'name': 'create_rule',
        'pattern': r'CREATE\s+(?:OR\s+REPLACE\s+)?RULE\s+\w+',
        'replacement': '/* RULE not supported - refactor to application logic */',
        'note': 'Rules not supported in Snowflake'
    },
    {
        'name': 'create_extension',
        'pattern': r'CREATE\s+EXTENSION\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)',
        'replacement': lambda m: f"/* EXTENSION {m.group(1)} - check Snowflake native functions */",
        'note': 'Extensions not supported; check for native alternatives'
    },
    {
        'name': 'external_table_gpfdist',
        'pattern': r"LOCATION\s*\(\s*'gpfdist://[^']+'\s*\)",
        'replacement': '/* GPFDIST not supported - use Snowflake stages */',
        'note': 'Use Snowflake external stages for data loading'
    },
    {
        'name': 'external_table_s3',
        'pattern': r"LOCATION\s*\(\s*'s3://[^']+'\s*\)",
        'replacement': '/* S3 location - use Snowflake external stage */',
        'note': 'Use CREATE STAGE for S3 integration'
    },
]

PLPGSQL_PATTERNS = [
    {
        'name': 'declare_block',
        'pattern': r'\bDECLARE\b',
        'replacement': 'DECLARE',
        'note': 'DECLARE supported in Snowflake Scripting'
    },
    {
        'name': 'begin_end',
        'pattern': r'\bBEGIN\b(.*?)\bEND\b',
        'replacement': 'BEGIN\\1END',
        'note': 'BEGIN/END blocks supported'
    },
    {
        'name': 'exception_handling',
        'pattern': r'\bEXCEPTION\s+WHEN\s+(\w+)\s+THEN\b',
        'replacement': 'EXCEPTION WHEN \\1 THEN',
        'note': 'Exception handling supported with different syntax'
    },
    {
        'name': 'raise_notice',
        'pattern': r"RAISE\s+NOTICE\s+'([^']*)'",
        'replacement': lambda m: f"SYSTEM$LOG('INFO', '{m.group(1)}')",
        'note': 'RAISE NOTICE converted to SYSTEM$LOG'
    },
    {
        'name': 'raise_exception',
        'pattern': r"RAISE\s+EXCEPTION\s+'([^']*)'",
        'replacement': lambda m: f"RAISE '{m.group(1)}'",
        'note': 'RAISE EXCEPTION syntax simplified'
    },
    {
        'name': 'perform',
        'pattern': r'\bPERFORM\s+',
        'replacement': 'EXECUTE IMMEDIATE ',
        'note': 'PERFORM converted to EXECUTE IMMEDIATE'
    },
    {
        'name': 'record_type',
        'pattern': r'\b(\w+)\s+RECORD\b',
        'replacement': '\\1 OBJECT',
        'note': 'RECORD type converted to OBJECT'
    },
    {
        'name': 'rowtype',
        'pattern': r'(\w+)%ROWTYPE',
        'replacement': 'OBJECT',
        'note': '%ROWTYPE converted to OBJECT'
    },
    {
        'name': 'type_attribute',
        'pattern': r'(\w+)\.(\w+)%TYPE',
        'replacement': '/* %TYPE not supported - specify explicit type */',
        'note': '%TYPE requires explicit type declaration'
    },
    {
        'name': 'found',
        'pattern': r'\bFOUND\b',
        'replacement': 'SQLROWCOUNT > 0',
        'note': 'FOUND converted to SQLROWCOUNT check'
    },
    {
        'name': 'row_count',
        'pattern': r'\bROW_COUNT\b',
        'replacement': 'SQLROWCOUNT',
        'note': 'ROW_COUNT converted to SQLROWCOUNT'
    },
    {
        'name': 'for_record_loop',
        'pattern': r'FOR\s+(\w+)\s+IN\s+(SELECT[^L]+)\s+LOOP',
        'replacement': lambda m: f"FOR {m.group(1)} IN ({m.group(2).strip()}) DO",
        'note': 'FOR IN SELECT LOOP converted to FOR IN DO'
    },
    {
        'name': 'return_next',
        'pattern': r'\bRETURN\s+NEXT\b',
        'replacement': '/* RETURN NEXT not supported - use PIPE or TABLE() */',
        'note': 'Table functions require different approach'
    },
    {
        'name': 'return_query',
        'pattern': r'\bRETURN\s+QUERY\b',
        'replacement': 'RETURN TABLE(',
        'note': 'RETURN QUERY converted to RETURN TABLE'
    },
    {
        'name': 'execute_using',
        'pattern': r'EXECUTE\s+(.*?)\s+USING\s+',
        'replacement': 'EXECUTE IMMEDIATE \\1 USING ',
        'note': 'EXECUTE USING supported with EXECUTE IMMEDIATE'
    },
    {
        'name': 'get_diagnostics',
        'pattern': r'GET\s+DIAGNOSTICS\s+(\w+)\s*=\s*ROW_COUNT',
        'replacement': 'LET \\1 := SQLROWCOUNT',
        'note': 'GET DIAGNOSTICS converted to LET := SQLROWCOUNT'
    },
]


def apply_syntax_transformations(sql: str, pattern_set: str = 'all') -> Tuple[str, List[Dict]]:
    result = sql
    applied_transformations = []
    
    patterns = []
    if pattern_set in ('all', 'dml'):
        patterns.extend(SYNTAX_PATTERNS)
    if pattern_set in ('all', 'ddl'):
        patterns.extend(DDL_PATTERNS)
    if pattern_set in ('all', 'plpgsql'):
        patterns.extend(PLPGSQL_PATTERNS)
    
    for pattern_info in patterns:
        pattern = pattern_info['pattern']
        replacement = pattern_info['replacement']
        
        if callable(replacement):
            def make_replacement(repl):
                return lambda m: repl(m)
            new_result = re.sub(pattern, make_replacement(replacement), result, flags=re.I | re.DOTALL)
        else:
            new_result = re.sub(pattern, replacement, result, flags=re.I | re.DOTALL)
        
        if new_result != result:
            applied_transformations.append({
                'pattern_name': pattern_info['name'],
                'note': pattern_info['note']
            })
            result = new_result
    
    return result, applied_transformations


def get_all_patterns() -> Dict[str, List[Dict]]:
    return {
        'syntax': SYNTAX_PATTERNS,
        'ddl': DDL_PATTERNS,
        'plpgsql': PLPGSQL_PATTERNS
    }
