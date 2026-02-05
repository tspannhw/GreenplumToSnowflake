"""
SQL Conversion Engine - Core conversion logic for Greenplum to Snowflake
"""
import re
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
import sqlparse
from sqlparse import tokens as T

from .rules import (
    convert_data_type, 
    apply_syntax_transformations,
    convert_function,
    get_type_compatibility,
    get_function_compatibility
)


@dataclass
class ConversionResult:
    original: str
    converted: str
    success: bool
    issues: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    transformations: List[Dict] = field(default_factory=list)
    complexity: str = "LOW"


@dataclass
class ConversionStats:
    total_statements: int = 0
    successful: int = 0
    with_warnings: int = 0
    failed: int = 0
    manual_review: int = 0


class ConversionEngine:
    """Main conversion engine for Greenplum to Snowflake SQL"""
    
    def __init__(self, options: Optional[Dict] = None):
        self.options = options or {}
        self.stats = ConversionStats()
        
    def convert(self, sql: str) -> ConversionResult:
        self.stats.total_statements += 1
        
        issues = []
        warnings = []
        transformations = []
        
        try:
            statements = sqlparse.split(sql)
            converted_statements = []
            
            for stmt in statements:
                if not stmt.strip():
                    continue
                    
                converted, trans, warns = self._convert_statement(stmt)
                converted_statements.append(converted)
                transformations.extend(trans)
                warnings.extend(warns)
            
            converted_sql = '\n'.join(converted_statements)
            
            complexity = self._assess_complexity(transformations, warnings)
            
            if not issues:
                self.stats.successful += 1
                if warnings:
                    self.stats.with_warnings += 1
                    
            return ConversionResult(
                original=sql,
                converted=converted_sql,
                success=len(issues) == 0,
                issues=issues,
                warnings=warnings,
                transformations=transformations,
                complexity=complexity
            )
            
        except Exception as e:
            self.stats.failed += 1
            return ConversionResult(
                original=sql,
                converted=sql,
                success=False,
                issues=[f"Conversion error: {str(e)}"],
                complexity="HIGH"
            )
    
    def _convert_statement(self, sql: str) -> Tuple[str, List[Dict], List[str]]:
        transformations = []
        warnings = []
        
        parsed = sqlparse.parse(sql)[0]
        stmt_type = parsed.get_type()
        
        result = sql
        
        result, syntax_trans = apply_syntax_transformations(result, 'all')
        transformations.extend(syntax_trans)
        
        result, type_trans, type_warns = self._convert_data_types(result)
        transformations.extend(type_trans)
        warnings.extend(type_warns)
        
        result, func_trans, func_warns = self._convert_functions(result)
        transformations.extend(func_trans)
        warnings.extend(func_warns)
        
        if stmt_type == 'CREATE':
            result, ddl_warns = self._convert_ddl_specific(result, parsed)
            warnings.extend(ddl_warns)
        
        return result, transformations, warnings
    
    def _convert_data_types(self, sql: str) -> Tuple[str, List[Dict], List[str]]:
        transformations = []
        warnings = []
        
        type_patterns = [
            (r'\b(SERIAL)\b', 'INTEGER IDENTITY'),
            (r'\b(BIGSERIAL)\b', 'BIGINT IDENTITY'),
            (r'\b(SMALLSERIAL)\b', 'SMALLINT IDENTITY'),
            (r'\b(TEXT)\b', 'VARCHAR(16777216)'),
            (r'\b(BYTEA)\b', 'BINARY'),
            (r'\bTIMESTAMP\s+WITH\s+TIME\s+ZONE\b', 'TIMESTAMP_TZ'),
            (r'\bTIMESTAMP\s+WITHOUT\s+TIME\s+ZONE\b', 'TIMESTAMP_NTZ'),
            (r'\bTIMESTAMPTZ\b', 'TIMESTAMP_TZ'),
            (r'\b(JSON|JSONB)\b', 'VARIANT'),
            (r'\b(UUID)\b', 'VARCHAR(36)'),
            (r'\bINTERVAL\b', 'VARCHAR(100)'),
        ]
        
        result = sql
        for pattern, replacement in type_patterns:
            if re.search(pattern, result, re.I):
                result = re.sub(pattern, replacement, result, flags=re.I)
                transformations.append({
                    'type': 'data_type',
                    'pattern': pattern,
                    'replacement': replacement
                })
        
        interval_match = re.search(r'\bINTERVAL\b', sql, re.I)
        if interval_match:
            warnings.append("INTERVAL type requires manual conversion of arithmetic operations")
        
        return result, transformations, warnings
    
    def _convert_functions(self, sql: str) -> Tuple[str, List[Dict], List[str]]:
        transformations = []
        warnings = []
        
        func_pattern = r'\b(\w+)\s*\('
        
        result = sql
        for match in re.finditer(func_pattern, sql):
            func_name = match.group(1).lower()
            compat = get_function_compatibility(func_name)
            
            if compat['supported'] is False:
                warnings.append(f"Unsupported function: {func_name} - {compat['notes'][0] if compat['notes'] else 'manual conversion required'}")
            elif compat['snowflake_equivalent'] and compat['snowflake_equivalent'] != func_name.upper():
                old_func = match.group(1)
                new_func = compat['snowflake_equivalent'].split('(')[0]
                result = re.sub(rf'\b{re.escape(old_func)}\s*\(', f'{new_func}(', result, flags=re.I)
                transformations.append({
                    'type': 'function',
                    'original': old_func,
                    'converted': new_func
                })
        
        return result, transformations, warnings
    
    def _convert_ddl_specific(self, sql: str, parsed) -> Tuple[str, List[str]]:
        warnings = []
        result = sql
        
        if re.search(r'CREATE\s+(OR\s+REPLACE\s+)?TRIGGER', sql, re.I):
            warnings.append("TRIGGER not supported - use Snowflake Streams and Tasks")
            result = f"/* {result}\n-- TRIGGER requires conversion to Streams and Tasks */\n"
        
        if re.search(r'CREATE\s+(UNIQUE\s+)?INDEX', sql, re.I):
            warnings.append("INDEX not needed in Snowflake - automatic micro-partitioning")
            index_name = re.search(r'INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)', sql, re.I)
            result = f"/* INDEX {index_name.group(1) if index_name else ''} - not needed in Snowflake */\n"
        
        if re.search(r'DISTRIBUTED\s+BY', sql, re.I):
            result = re.sub(r'\s*DISTRIBUTED\s+BY\s*\([^)]+\)', '', result, flags=re.I)
            warnings.append("DISTRIBUTED BY removed - consider CLUSTER BY for optimization")
        
        if re.search(r'WITH\s*\(\s*(appendonly|orientation|compresstype)', sql, re.I):
            result = re.sub(r'\s*WITH\s*\([^)]+\)', '', result, flags=re.I)
            warnings.append("Storage options removed - Snowflake manages optimization automatically")
        
        return result, warnings
    
    def _assess_complexity(self, transformations: List[Dict], 
                          warnings: List[str]) -> str:
        if not transformations and not warnings:
            return "LOW"
        
        high_complexity_indicators = [
            'TRIGGER', 'RULE', 'EXTENSION', 'UNSUPPORTED',
            'manual conversion', 'not supported'
        ]
        
        for warning in warnings:
            for indicator in high_complexity_indicators:
                if indicator.lower() in warning.lower():
                    return "HIGH"
        
        if len(transformations) > 10 or len(warnings) > 5:
            return "MEDIUM"
        
        return "LOW"
    
    def convert_file(self, input_path: str, output_path: str) -> ConversionStats:
        with open(input_path, 'r') as f:
            sql_content = f.read()
        
        result = self.convert(sql_content)
        
        with open(output_path, 'w') as f:
            f.write(f"-- Converted from Greenplum to Snowflake\n")
            f.write(f"-- Conversion complexity: {result.complexity}\n")
            if result.warnings:
                f.write(f"-- Warnings:\n")
                for w in result.warnings:
                    f.write(f"--   {w}\n")
            f.write(f"\n{result.converted}\n")
        
        return self.stats
    
    def convert_directory(self, input_dir: str, output_dir: str,
                         file_pattern: str = "*.sql") -> ConversionStats:
        import os
        import glob
        
        os.makedirs(output_dir, exist_ok=True)
        
        sql_files = glob.glob(os.path.join(input_dir, "**", file_pattern), 
                             recursive=True)
        
        for sql_file in sql_files:
            rel_path = os.path.relpath(sql_file, input_dir)
            output_file = os.path.join(output_dir, rel_path)
            
            os.makedirs(os.path.dirname(output_file), exist_ok=True)
            
            self.convert_file(sql_file, output_file)
        
        return self.stats
    
    def get_stats(self) -> ConversionStats:
        return self.stats
    
    def reset_stats(self):
        self.stats = ConversionStats()
