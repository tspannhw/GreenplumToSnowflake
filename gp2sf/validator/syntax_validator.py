"""
Syntax Validator - Validate converted SQL for Snowflake compatibility
"""
import re
from typing import Dict, List, Tuple
from dataclasses import dataclass, field


@dataclass
class ValidationResult:
    is_valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)


class SyntaxValidator:
    """Validate SQL syntax for Snowflake compatibility"""
    
    SNOWFLAKE_RESERVED_WORDS = {
        'ACCOUNT', 'ALL', 'ALTER', 'AND', 'ANY', 'AS', 'BETWEEN', 'BY',
        'CASE', 'CAST', 'CHECK', 'COLUMN', 'CONNECT', 'CONNECTION',
        'CONSTRAINT', 'CREATE', 'CROSS', 'CURRENT', 'CURRENT_DATE',
        'CURRENT_TIME', 'CURRENT_TIMESTAMP', 'CURRENT_USER', 'DATABASE',
        'DELETE', 'DISTINCT', 'DROP', 'ELSE', 'EXISTS', 'FALSE',
        'FOLLOWING', 'FOR', 'FROM', 'FULL', 'GRANT', 'GROUP', 'GSCLUSTER',
        'HAVING', 'ILIKE', 'IN', 'INCREMENT', 'INNER', 'INSERT', 'INTERSECT',
        'INTO', 'IS', 'ISSUE', 'JOIN', 'LATERAL', 'LEFT', 'LIKE', 'LOCALTIME',
        'LOCALTIMESTAMP', 'MINUS', 'NATURAL', 'NOT', 'NULL', 'OF', 'ON',
        'OR', 'ORDER', 'ORGANIZATION', 'QUALIFY', 'REGEXP', 'REVOKE', 'RIGHT',
        'RLIKE', 'ROW', 'ROWS', 'SAMPLE', 'SCHEMA', 'SELECT', 'SET', 'SOME',
        'START', 'TABLE', 'TABLESAMPLE', 'THEN', 'TO', 'TRIGGER', 'TRUE',
        'TRY_CAST', 'UNION', 'UNIQUE', 'UPDATE', 'USING', 'VALUES', 'VIEW',
        'WHEN', 'WHENEVER', 'WHERE', 'WITH'
    }
    
    GREENPLUM_INCOMPATIBLE = [
        (r'\bDISTRIBUTED\s+BY\b', 'DISTRIBUTED BY clause not supported'),
        (r'\bDISTRIBUTED\s+RANDOMLY\b', 'DISTRIBUTED RANDOMLY clause not supported'),
        (r'\bINHERITS\s*\(', 'Table inheritance not supported'),
        (r'\bWITH\s+OIDS\b', 'OIDs not supported'),
        (r'\bCREATE\s+RULE\b', 'Rules not supported'),
        (r'\bCREATE\s+TRIGGER\b', 'Triggers not supported - use Streams and Tasks'),
        (r'\bPL/pgSQL\b', 'PL/pgSQL must be converted to Snowflake Scripting'),
        (r'\bGPFDIST\b', 'gpfdist protocol not supported'),
        (r'\bLISTEN\b', 'LISTEN/NOTIFY not supported'),
        (r'\bNOTIFY\b', 'LISTEN/NOTIFY not supported'),
        (r'\bVACUUM\b', 'VACUUM not needed in Snowflake'),
        (r'\bANALYZE\b', 'ANALYZE not needed in Snowflake'),
        (r'\bCLUSTER\s+\w+\s+USING\b', 'CLUSTER command not supported'),
        (r'\bCREATE\s+EXTENSION\b', 'Extensions not supported'),
        (r'\bFOR\s+UPDATE\b', 'Row-level locking not supported'),
        (r'\bRETURNING\s+', 'RETURNING clause not supported'),
        (r'%ROWTYPE\b', '%ROWTYPE not supported'),
        (r'%TYPE\b', '%TYPE not supported'),
    ]
    
    DEPRECATED_SYNTAX = [
        (r'::', 'Consider using CAST() instead of ::'),
        (r"'now'::timestamp", "Use CURRENT_TIMESTAMP() instead"),
        (r'\bINTERVAL\s+', 'INTERVAL may need conversion to DATEADD()'),
        (r'\bSERIAL\b', 'SERIAL should be INTEGER IDENTITY'),
        (r'\bBIGSERIAL\b', 'BIGSERIAL should be BIGINT IDENTITY'),
    ]
    
    def __init__(self):
        pass
    
    def validate(self, sql: str) -> ValidationResult:
        errors = []
        warnings = []
        suggestions = []
        
        for pattern, message in self.GREENPLUM_INCOMPATIBLE:
            if re.search(pattern, sql, re.I):
                errors.append(f"Incompatible: {message}")
        
        for pattern, message in self.DEPRECATED_SYNTAX:
            if re.search(pattern, sql, re.I):
                warnings.append(f"Deprecated: {message}")
        
        quoted_errors = self._check_identifier_quoting(sql)
        errors.extend(quoted_errors)
        
        reserved_warnings = self._check_reserved_words(sql)
        warnings.extend(reserved_warnings)
        
        suggestions.extend(self._generate_suggestions(sql))
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions
        )
    
    def _check_identifier_quoting(self, sql: str) -> List[str]:
        errors = []
        
        double_quoted = re.findall(r'"([^"]+)"', sql)
        for identifier in double_quoted:
            if ' ' in identifier or identifier != identifier.upper():
                pass
        
        return errors
    
    def _check_reserved_words(self, sql: str) -> List[str]:
        warnings = []
        
        identifiers = re.findall(r'\b([A-Za-z_][A-Za-z0-9_]*)\b', sql)
        
        for ident in identifiers:
            if ident.upper() in self.SNOWFLAKE_RESERVED_WORDS:
                context_patterns = [
                    rf'CREATE\s+.*{re.escape(ident)}\s',
                    rf'TABLE\s+.*{re.escape(ident)}\s',
                    rf'VIEW\s+.*{re.escape(ident)}\s',
                ]
                
                for pattern in context_patterns:
                    if re.search(pattern, sql, re.I):
                        warnings.append(
                            f"'{ident}' is a reserved word - consider quoting: \"{ident}\""
                        )
                        break
        
        return warnings
    
    def _generate_suggestions(self, sql: str) -> List[str]:
        suggestions = []
        
        if re.search(r'CREATE\s+TABLE', sql, re.I):
            if not re.search(r'CLUSTER\s+BY', sql, re.I):
                suggestions.append(
                    "Consider adding CLUSTER BY for query optimization"
                )
        
        if re.search(r'TIMESTAMP\b', sql, re.I):
            if not re.search(r'TIMESTAMP_', sql, re.I):
                suggestions.append(
                    "Specify TIMESTAMP_NTZ or TIMESTAMP_TZ explicitly"
                )
        
        if re.search(r'VARCHAR\s*\(\s*\d{5,}\s*\)', sql, re.I):
            suggestions.append(
                "Very large VARCHAR - consider if VARIANT would be more appropriate"
            )
        
        return suggestions
    
    def validate_file(self, file_path: str) -> ValidationResult:
        with open(file_path, 'r') as f:
            sql_content = f.read()
        
        return self.validate(sql_content)
    
    def validate_converted_ddl(self, original: str, converted: str) -> Dict:
        original_result = self.validate(original)
        converted_result = self.validate(converted)
        
        return {
            'original': {
                'errors': len(original_result.errors),
                'warnings': len(original_result.warnings)
            },
            'converted': {
                'is_valid': converted_result.is_valid,
                'errors': converted_result.errors,
                'warnings': converted_result.warnings,
                'suggestions': converted_result.suggestions
            },
            'improvement': {
                'errors_fixed': len(original_result.errors) - len(converted_result.errors),
                'remaining_issues': len(converted_result.errors) + len(converted_result.warnings)
            }
        }
