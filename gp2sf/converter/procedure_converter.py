"""
Procedure and Function Converter - Convert PL/pgSQL to Snowflake Scripting
"""
import re
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field

from .rules import convert_data_type, convert_function


@dataclass
class ProcedureConversionResult:
    original: str
    converted: str
    name: str
    schema: str
    object_type: str
    parameter_changes: List[Dict] = field(default_factory=list)
    body_changes: List[Dict] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    unsupported_features: List[str] = field(default_factory=list)


class ProcedureConverter:
    """Convert Greenplum stored procedures to Snowflake"""
    
    PLPGSQL_TO_SNOWFLAKE = [
        (r'\$\$', "$$"),
        (r'\bDECLARE\b', 'DECLARE'),
        (r'\bBEGIN\b', 'BEGIN'),
        (r'\bEND\b', 'END'),
        (r'\bIF\s+', 'IF '),
        (r'\bTHEN\b', 'THEN'),
        (r'\bELSIF\b', 'ELSEIF'),
        (r'\bELSE\b', 'ELSE'),
        (r'\bEND\s+IF\b', 'END IF'),
        (r'\bLOOP\b', 'LOOP'),
        (r'\bEND\s+LOOP\b', 'END LOOP'),
        (r'\bWHILE\s+', 'WHILE '),
        (r'\bFOR\s+', 'FOR '),
        (r'\bIN\s+', 'IN '),
        (r'\bRETURN\b', 'RETURN'),
        (r'\bEXIT\b', 'BREAK'),
        (r'\bCONTINUE\b', 'CONTINUE'),
        (r'\bEXCEPTION\b', 'EXCEPTION'),
        (r'\bWHEN\s+', 'WHEN '),
        (r'\bRAISE\b', 'RAISE'),
    ]
    
    UNSUPPORTED_PLPGSQL = [
        (r'\bPERFORM\b', 'PERFORM statement - use EXECUTE IMMEDIATE'),
        (r'\bGET\s+DIAGNOSTICS\b', 'GET DIAGNOSTICS - use SQLROWCOUNT'),
        (r'\bGET\s+STACKED\s+DIAGNOSTICS\b', 'GET STACKED DIAGNOSTICS - use error handlers'),
        (r'%ROWTYPE\b', '%ROWTYPE - use explicit OBJECT or record type'),
        (r'%TYPE\b', '%TYPE - use explicit data type'),
        (r'\bRETURN\s+NEXT\b', 'RETURN NEXT - use table functions differently'),
        (r'\bRETURN\s+QUERY\b', 'RETURN QUERY - use RETURN TABLE()'),
        (r'\bFOR\s+\w+\s+IN\s+EXECUTE\b', 'FOR IN EXECUTE - restructure dynamic SQL'),
        (r'\bOPEN\s+\w+\s+FOR\s+EXECUTE\b', 'OPEN FOR EXECUTE - use RESULTSET'),
        (r'\bINTO\s+STRICT\b', 'INTO STRICT - handle manually'),
    ]
    
    def __init__(self, options: Optional[Dict] = None):
        self.options = options or {}
    
    def convert_procedure(self, ddl: str) -> ProcedureConversionResult:
        schema, name, obj_type = self._extract_proc_info(ddl)
        
        result = ddl
        warnings = []
        unsupported = []
        param_changes = []
        body_changes = []
        
        result, param_changes = self._convert_signature(result)
        
        for pattern, message in self.UNSUPPORTED_PLPGSQL:
            if re.search(pattern, result, re.I):
                unsupported.append(message)
        
        result, body_changes = self._convert_body(result)
        
        result = self._convert_exception_handling(result)
        
        result = self._convert_loops(result)
        
        result = self._convert_variable_declarations(result)
        
        return ProcedureConversionResult(
            original=ddl,
            converted=result,
            name=name,
            schema=schema,
            object_type=obj_type,
            parameter_changes=param_changes,
            body_changes=body_changes,
            warnings=warnings,
            unsupported_features=unsupported
        )
    
    def _extract_proc_info(self, ddl: str) -> Tuple[str, str, str]:
        func_match = re.search(
            r'CREATE\s+(?:OR\s+REPLACE\s+)?FUNCTION\s+(?:(\w+)\.)?(\w+)',
            ddl, re.I
        )
        if func_match:
            return func_match.group(1) or 'public', func_match.group(2), 'function'
        
        proc_match = re.search(
            r'CREATE\s+(?:OR\s+REPLACE\s+)?PROCEDURE\s+(?:(\w+)\.)?(\w+)',
            ddl, re.I
        )
        if proc_match:
            return proc_match.group(1) or 'public', proc_match.group(2), 'procedure'
        
        return 'public', 'unknown', 'unknown'
    
    def _convert_signature(self, ddl: str) -> Tuple[str, List[Dict]]:
        result = ddl
        param_changes = []
        
        result = re.sub(r'\bLANGUAGE\s+plpgsql\b', 'LANGUAGE SQL', result, flags=re.I)
        result = re.sub(r'\bLANGUAGE\s+sql\b', 'LANGUAGE SQL', result, flags=re.I)
        
        result = re.sub(r'\bSECURITY\s+DEFINER\b', 'EXECUTE AS OWNER', result, flags=re.I)
        result = re.sub(r'\bSECURITY\s+INVOKER\b', 'EXECUTE AS CALLER', result, flags=re.I)
        
        result = re.sub(r'\bVOLATILE\b', '', result, flags=re.I)
        result = re.sub(r'\bSTABLE\b', '', result, flags=re.I)
        result = re.sub(r'\bIMMUTABLE\b', '', result, flags=re.I)
        
        result = re.sub(r'\bSTRICT\b', '', result, flags=re.I)
        result = re.sub(r'\bLEAKPROOF\b', '', result, flags=re.I)
        result = re.sub(r'\bPARALLEL\s+(?:SAFE|UNSAFE|RESTRICTED)\b', '', result, flags=re.I)
        
        result = re.sub(r'\bCOST\s+\d+\b', '', result, flags=re.I)
        result = re.sub(r'\bROWS\s+\d+\b', '', result, flags=re.I)
        
        result = re.sub(r'\bRETURNS\s+SETOF\s+(\w+)\b', r'RETURNS TABLE (\1)', result, flags=re.I)
        
        result = re.sub(r'\bRETURNS\s+(\w+)\s+AS\b', r'RETURNS \1 AS', result, flags=re.I)
        
        type_mappings = [
            (r'\bTEXT\b', 'VARCHAR'),
            (r'\bINTEGER\b', 'INTEGER'),
            (r'\bBIGINT\b', 'BIGINT'),
            (r'\bBOOLEAN\b', 'BOOLEAN'),
            (r'\bTIMESTAMPTZ\b', 'TIMESTAMP_TZ'),
            (r'\bTIMESTAMP\b', 'TIMESTAMP_NTZ'),
            (r'\bJSONB?\b', 'VARIANT'),
        ]
        
        for old_type, new_type in type_mappings:
            if re.search(old_type, result, re.I):
                result = re.sub(old_type, new_type, result, flags=re.I)
                param_changes.append({
                    'type': 'parameter_type',
                    'original': old_type.replace(r'\b', ''),
                    'converted': new_type
                })
        
        return result, param_changes
    
    def _convert_body(self, ddl: str) -> Tuple[str, List[Dict]]:
        result = ddl
        body_changes = []
        
        result = re.sub(r"RAISE\s+NOTICE\s+'([^']*)'(?:,\s*([^;]+))?;",
                       r"SYSTEM\$LOG('INFO', '\1');", result, flags=re.I)
        body_changes.append({'type': 'raise_notice', 'action': 'converted to SYSTEM$LOG'})
        
        result = re.sub(r"RAISE\s+EXCEPTION\s+'([^']*)'(?:,\s*([^;]+))?;",
                       r"RAISE '\1';", result, flags=re.I)
        
        result = re.sub(r'\bPERFORM\s+([^;]+);',
                       r'EXECUTE IMMEDIATE \'\1\';', result, flags=re.I)
        
        result = re.sub(r'\bFOUND\b', 'SQLROWCOUNT > 0', result, flags=re.I)
        result = re.sub(r'\bNOT\s+FOUND\b', 'SQLROWCOUNT = 0', result, flags=re.I)
        
        result = re.sub(r'\bROW_COUNT\b', 'SQLROWCOUNT', result, flags=re.I)
        
        result = re.sub(r"(\w+)::(\w+)", r"CAST(\1 AS \2)", result)
        
        result = re.sub(r'\bCOALESCE\s*\(([^,]+),\s*NULL\)', r'\1', result, flags=re.I)
        
        return result, body_changes
    
    def _convert_exception_handling(self, ddl: str) -> str:
        result = ddl
        
        exception_mappings = {
            'NO_DATA_FOUND': 'STATEMENT_ERROR',
            'TOO_MANY_ROWS': 'STATEMENT_ERROR',
            'UNIQUE_VIOLATION': 'STATEMENT_ERROR',
            'FOREIGN_KEY_VIOLATION': 'STATEMENT_ERROR',
            'NOT_NULL_VIOLATION': 'STATEMENT_ERROR',
            'CHECK_VIOLATION': 'STATEMENT_ERROR',
            'QUERY_CANCELED': 'USER_ERROR',
            'DIVISION_BY_ZERO': 'EXPRESSION_ERROR',
            'NUMERIC_VALUE_OUT_OF_RANGE': 'EXPRESSION_ERROR',
            'OTHERS': 'OTHER',
        }
        
        for pg_exc, sf_exc in exception_mappings.items():
            result = re.sub(rf'\bWHEN\s+{pg_exc}\b', f'WHEN {sf_exc}', result, flags=re.I)
        
        return result
    
    def _convert_loops(self, ddl: str) -> str:
        result = ddl
        
        result = re.sub(
            r'FOR\s+(\w+)\s+IN\s+(SELECT\s+[^L]+)\s+LOOP',
            r'FOR \1 IN (\2) DO',
            result, flags=re.I | re.DOTALL
        )
        
        result = re.sub(
            r'FOR\s+(\w+)\s+IN\s+(\d+)\s*\.\.\s*(\d+)\s+LOOP',
            r'FOR \1 IN \2 TO \3 DO',
            result, flags=re.I
        )
        
        result = re.sub(r'\bEND\s+LOOP\b', 'END FOR', result, flags=re.I)
        
        result = re.sub(r'\bEXIT\s+WHEN\b', 'IF', result, flags=re.I)
        
        return result
    
    def _convert_variable_declarations(self, ddl: str) -> str:
        result = ddl
        
        result = re.sub(r'(\w+)\s+(\w+)%ROWTYPE', r'\1 OBJECT', result, flags=re.I)
        
        result = re.sub(r'(\w+)\s+\w+\.\w+%TYPE', r'\1 /* specify type */', result, flags=re.I)
        
        result = re.sub(r'(\w+)\s+RECORD\b', r'\1 OBJECT', result, flags=re.I)
        
        result = re.sub(r':=', ' := ', result)
        result = re.sub(r'\s+:=\s+', ' := ', result)
        
        return result
    
    def convert_function(self, ddl: str) -> ProcedureConversionResult:
        return self.convert_procedure(ddl)


class FunctionConverter(ProcedureConverter):
    """Convert Greenplum UDFs to Snowflake UDFs"""
    
    def convert_scalar_function(self, ddl: str) -> ProcedureConversionResult:
        return self.convert_procedure(ddl)
    
    def convert_table_function(self, ddl: str) -> ProcedureConversionResult:
        result = self.convert_procedure(ddl)
        
        result.converted = re.sub(
            r'\bRETURNS\s+SETOF\s+(\w+)\b',
            r'RETURNS TABLE (/* define columns */)',
            result.converted, flags=re.I
        )
        
        result.converted = re.sub(
            r'\bRETURNS\s+TABLE\s*\(([^)]+)\)\b',
            r'RETURNS TABLE (\1)',
            result.converted, flags=re.I
        )
        
        result.warnings.append("Table function may require restructuring for Snowflake")
        
        return result
    
    def convert_aggregate_function(self, ddl: str) -> ProcedureConversionResult:
        result = ProcedureConversionResult(
            original=ddl,
            converted=f"/* Custom aggregate function - requires UDF rewrite */\n{ddl}",
            name='aggregate',
            schema='public',
            object_type='aggregate',
            warnings=["Custom aggregates require JavaScript or Python UDF implementation"]
        )
        return result
