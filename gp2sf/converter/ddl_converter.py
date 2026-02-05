"""
DDL Converter - Table and schema DDL conversion
"""
import re
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field

from .rules import convert_data_type, get_type_compatibility


@dataclass
class TableConversionResult:
    original_ddl: str
    snowflake_ddl: str
    schema: str
    table_name: str
    column_conversions: List[Dict] = field(default_factory=list)
    removed_clauses: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    suggested_clustering: Optional[str] = None


class DDLConverter:
    """Convert Greenplum DDL to Snowflake DDL"""
    
    REMOVED_CLAUSES = [
        (r'\s*DISTRIBUTED\s+BY\s*\([^)]+\)', 'DISTRIBUTED BY'),
        (r'\s*DISTRIBUTED\s+RANDOMLY\s*', 'DISTRIBUTED RANDOMLY'),
        (r'\s*DISTRIBUTED\s+REPLICATED\s*', 'DISTRIBUTED REPLICATED'),
        (r'\s*WITH\s*\(\s*(?:appendonly|orientation|compresstype|compresslevel|blocksize|checksum)[^)]*\)', 'Storage options'),
        (r'\s*TABLESPACE\s+\w+', 'TABLESPACE'),
        (r'\s*INHERITS\s*\([^)]+\)', 'INHERITS'),
        (r'\s*WITH\s+OIDS\b', 'WITH OIDS'),
        (r'\s*WITHOUT\s+OIDS\b', 'WITHOUT OIDS'),
        (r'\s*PARTITION\s+BY\s+(?:RANGE|LIST|HASH)\s*\([^)]+\)\s*\([^)]+\)', 'PARTITION definition'),
    ]
    
    def __init__(self, options: Optional[Dict] = None):
        self.options = options or {}
    
    def convert_create_table(self, ddl: str) -> TableConversionResult:
        schema, table_name = self._extract_table_name(ddl)
        
        result_ddl = ddl
        removed_clauses = []
        warnings = []
        column_conversions = []
        
        for pattern, clause_name in self.REMOVED_CLAUSES:
            if re.search(pattern, result_ddl, re.I | re.DOTALL):
                result_ddl = re.sub(pattern, '', result_ddl, flags=re.I | re.DOTALL)
                removed_clauses.append(clause_name)
        
        result_ddl, col_conv, col_warns = self._convert_column_definitions(result_ddl)
        column_conversions.extend(col_conv)
        warnings.extend(col_warns)
        
        result_ddl, constraint_warns = self._convert_constraints(result_ddl)
        warnings.extend(constraint_warns)
        
        if re.search(r'\bTEMPORARY\b|\bTEMP\b', result_ddl, re.I):
            result_ddl = re.sub(r'\bCREATE\s+(TEMPORARY|TEMP)\s+', 
                              'CREATE TEMPORARY ', result_ddl, flags=re.I)
        
        if re.search(r'\bUNLOGGED\b', result_ddl, re.I):
            result_ddl = re.sub(r'\bUNLOGGED\b', 'TRANSIENT', result_ddl, flags=re.I)
            warnings.append("UNLOGGED table converted to TRANSIENT")
        
        suggested_clustering = self._suggest_clustering(ddl, column_conversions)
        
        result_ddl = re.sub(r'\n\s*\n', '\n', result_ddl)
        result_ddl = re.sub(r',\s*\)', ')', result_ddl)
        
        return TableConversionResult(
            original_ddl=ddl,
            snowflake_ddl=result_ddl,
            schema=schema,
            table_name=table_name,
            column_conversions=column_conversions,
            removed_clauses=removed_clauses,
            warnings=warnings,
            suggested_clustering=suggested_clustering
        )
    
    def _extract_table_name(self, ddl: str) -> Tuple[str, str]:
        match = re.search(
            r'CREATE\s+(?:TEMP(?:ORARY)?\s+)?(?:UNLOGGED\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:(\w+)\.)?(\w+)',
            ddl, re.I
        )
        if match:
            schema = match.group(1) or 'public'
            table_name = match.group(2)
            return schema, table_name
        return 'public', 'unknown'
    
    def _convert_column_definitions(self, ddl: str) -> Tuple[str, List[Dict], List[str]]:
        conversions = []
        warnings = []
        result = ddl
        
        col_pattern = r'(\w+)\s+([A-Za-z_][A-Za-z0-9_\s\(\),]*?)(?=,|\)|\n|$)'
        
        type_patterns = [
            (r'\bSERIAL\b', 'INTEGER IDENTITY'),
            (r'\bBIGSERIAL\b', 'BIGINT IDENTITY'),
            (r'\bSMALLSERIAL\b', 'SMALLINT IDENTITY'),
            (r'\bTEXT\b', 'VARCHAR(16777216)'),
            (r'\bBYTEA\b', 'BINARY'),
            (r'\bTIMESTAMP\s+WITH\s+TIME\s+ZONE\b', 'TIMESTAMP_TZ'),
            (r'\bTIMESTAMP\s+WITHOUT\s+TIME\s+ZONE\b', 'TIMESTAMP_NTZ'),
            (r'\bTIMESTAMPTZ\b', 'TIMESTAMP_TZ'),
            (r'\b(JSON|JSONB)\b', 'VARIANT'),
            (r'\bUUID\b', 'VARCHAR(36)'),
            (r'\bINTERVAL\b', 'VARCHAR(100)'),
            (r'\bINET\b', 'VARCHAR(45)'),
            (r'\bCIDR\b', 'VARCHAR(45)'),
            (r'\bMACADDR\b', 'VARCHAR(17)'),
            (r'\bMONEY\b', 'NUMBER(19,4)'),
            (r'\bBOOLEAN\b', 'BOOLEAN'),
            (r'\bBOOL\b', 'BOOLEAN'),
        ]
        
        for old_type, new_type in type_patterns:
            if re.search(old_type, result, re.I):
                result = re.sub(old_type, new_type, result, flags=re.I)
                conversions.append({
                    'original_type': old_type.replace(r'\b', ''),
                    'snowflake_type': new_type
                })
                
                if 'INTERVAL' in old_type:
                    warnings.append("INTERVAL columns require manual conversion of date arithmetic")
                if 'MONEY' in old_type:
                    warnings.append("MONEY converted to NUMBER(19,4) - verify precision")
        
        result = re.sub(r"DEFAULT\s+'now\(\)'::timestamp", 
                       'DEFAULT CURRENT_TIMESTAMP()', result, flags=re.I)
        result = re.sub(r"DEFAULT\s+now\(\)", 
                       'DEFAULT CURRENT_TIMESTAMP()', result, flags=re.I)
        result = re.sub(r"DEFAULT\s+CURRENT_TIMESTAMP", 
                       'DEFAULT CURRENT_TIMESTAMP()', result, flags=re.I)
        
        result = re.sub(r"(\w+)::(\w+)", r"CAST(\1 AS \2)", result)
        
        return result, conversions, warnings
    
    def _convert_constraints(self, ddl: str) -> Tuple[str, List[str]]:
        warnings = []
        result = ddl
        
        if re.search(r'\bEXCLUDE\s+USING\b', result, re.I):
            warnings.append("EXCLUDE constraint not supported - requires application-level validation")
            result = re.sub(r',?\s*EXCLUDE\s+USING[^,)]+', '', result, flags=re.I)
        
        if re.search(r'DEFERRABLE|INITIALLY\s+(?:DEFERRED|IMMEDIATE)', result, re.I):
            warnings.append("Deferred constraints not supported - constraints enforced immediately")
            result = re.sub(r'\s*(?:NOT\s+)?DEFERRABLE', '', result, flags=re.I)
            result = re.sub(r'\s*INITIALLY\s+(?:DEFERRED|IMMEDIATE)', '', result, flags=re.I)
        
        return result, warnings
    
    def _suggest_clustering(self, ddl: str, column_conversions: List[Dict]) -> Optional[str]:
        dist_match = re.search(r'DISTRIBUTED\s+BY\s*\(([^)]+)\)', ddl, re.I)
        if dist_match:
            dist_cols = dist_match.group(1).strip()
            return f"CLUSTER BY ({dist_cols})"
        
        pk_match = re.search(r'PRIMARY\s+KEY\s*\(([^)]+)\)', ddl, re.I)
        if pk_match:
            pk_cols = pk_match.group(1).strip()
            return f"CLUSTER BY ({pk_cols})"
        
        return None
    
    def convert_create_view(self, ddl: str) -> str:
        result = ddl
        
        result = re.sub(r'\bCREATE\s+(?:OR\s+REPLACE\s+)?TEMP(?:ORARY)?\s+VIEW\b',
                       'CREATE OR REPLACE VIEW', result, flags=re.I)
        
        result = re.sub(r'\s*WITH\s+(?:CASCADED\s+)?(?:LOCAL\s+)?CHECK\s+OPTION',
                       '', result, flags=re.I)
        
        result = re.sub(r"(\w+)::(\w+)", r"CAST(\1 AS \2)", result)
        
        return result
    
    def convert_create_materialized_view(self, ddl: str) -> str:
        result = ddl
        
        result = re.sub(r'\s*WITH\s+(?:NO\s+)?DATA\s*', ' ', result, flags=re.I)
        
        result = re.sub(r'\s*USING\s+(?:INDEX\s+)?\w+', '', result, flags=re.I)
        
        result = re.sub(r'\s*TABLESPACE\s+\w+', '', result, flags=re.I)
        
        return result
    
    def convert_create_sequence(self, ddl: str) -> str:
        result = ddl
        
        result = re.sub(r'\bOWNED\s+BY\s+\w+\.\w+', '', result, flags=re.I)
        
        return result
    
    def convert_create_schema(self, ddl: str) -> str:
        result = ddl
        
        result = re.sub(r'\s*AUTHORIZATION\s+\w+', '', result, flags=re.I)
        
        return result
