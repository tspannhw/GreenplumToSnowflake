"""
Function Extractor - Specialized extraction for Greenplum functions/UDFs
"""
from typing import List, Dict, Optional
from dataclasses import dataclass, field


@dataclass
class FunctionParameter:
    name: str
    data_type: str
    mode: str = 'IN'
    default: Optional[str] = None


@dataclass
class FunctionDefinition:
    schema: str
    name: str
    parameters: List[FunctionParameter] = field(default_factory=list)
    return_type: str = "void"
    body: str = ""
    language: str = "plpgsql"
    volatility: str = "VOLATILE"
    is_strict: bool = False
    security_definer: bool = False
    description: Optional[str] = None
    is_aggregate: bool = False
    is_window: bool = False


class FunctionExtractor:
    """Extract detailed function information from Greenplum"""
    
    VOLATILITY_MAP = {
        'i': 'IMMUTABLE',
        's': 'STABLE',
        'v': 'VOLATILE'
    }
    
    def __init__(self, connection):
        self._conn = connection
    
    def extract_function(self, schema: str, func_name: str, 
                         arguments: Optional[str] = None) -> FunctionDefinition:
        func_info = self._get_function_info(schema, func_name, arguments)
        parameters = self._parse_parameters(func_info.get('arguments', ''))
        
        return FunctionDefinition(
            schema=schema,
            name=func_name,
            parameters=parameters,
            return_type=func_info.get('return_type', 'void'),
            body=func_info.get('prosrc', ''),
            language=func_info.get('language', 'plpgsql'),
            volatility=self.VOLATILITY_MAP.get(func_info.get('volatility', 'v'), 'VOLATILE'),
            is_strict=func_info.get('is_strict', False),
            security_definer=func_info.get('security_definer', False),
            description=func_info.get('description'),
            is_aggregate=func_info.get('is_aggregate', False),
            is_window=func_info.get('is_window', False)
        )
    
    def _get_function_info(self, schema: str, func_name: str, 
                           arguments: Optional[str] = None) -> Dict:
        query = f"""
            SELECT 
                p.prosrc,
                l.lanname as language,
                pg_get_function_identity_arguments(p.oid) as arguments,
                t.typname as return_type,
                p.provolatile as volatility,
                p.proisstrict as is_strict,
                p.prosecdef as security_definer,
                p.proisagg as is_aggregate,
                p.proiswindow as is_window,
                d.description
            FROM pg_proc p
            JOIN pg_namespace n ON n.oid = p.pronamespace
            JOIN pg_language l ON l.oid = p.prolang
            JOIN pg_type t ON t.oid = p.prorettype
            LEFT JOIN pg_description d ON d.objoid = p.oid
            WHERE n.nspname = '{schema}'
            AND p.proname = '{func_name}'
            AND p.prokind = 'f'
        """
        
        if arguments:
            query += f" AND pg_get_function_identity_arguments(p.oid) = '{arguments}'"
        
        query += " LIMIT 1;"
        
        with self._conn.cursor() as cur:
            cur.execute(query)
            row = cur.fetchone()
            if row:
                return {
                    'prosrc': row[0],
                    'language': row[1],
                    'arguments': row[2],
                    'return_type': row[3],
                    'volatility': row[4],
                    'is_strict': row[5],
                    'security_definer': row[6],
                    'is_aggregate': row[7],
                    'is_window': row[8],
                    'description': row[9]
                }
        return {}
    
    def _parse_parameters(self, arg_string: str) -> List[FunctionParameter]:
        if not arg_string:
            return []
        
        parameters = []
        for arg in arg_string.split(','):
            arg = arg.strip()
            if not arg:
                continue
            
            parts = arg.split()
            mode = 'IN'
            default = None
            
            if parts[0].upper() in ('IN', 'OUT', 'INOUT', 'VARIADIC'):
                mode = parts[0].upper()
                parts = parts[1:]
            
            if 'DEFAULT' in ' '.join(parts).upper():
                default_idx = None
                for i, p in enumerate(parts):
                    if p.upper() == 'DEFAULT' or p == '=':
                        default_idx = i
                        break
                if default_idx:
                    default = ' '.join(parts[default_idx + 1:])
                    parts = parts[:default_idx]
            
            if len(parts) >= 2:
                name = parts[0]
                data_type = ' '.join(parts[1:])
            else:
                name = f"param_{len(parameters)}"
                data_type = parts[0] if parts else 'unknown'
            
            parameters.append(FunctionParameter(
                name=name,
                data_type=data_type,
                mode=mode,
                default=default
            ))
        
        return parameters
    
    def extract_all_functions(self, schema: Optional[str] = None, 
                              include_aggregates: bool = False,
                              include_window: bool = False) -> List[FunctionDefinition]:
        query = """
            SELECT DISTINCT n.nspname, p.proname, 
                   pg_get_function_identity_arguments(p.oid) as args
            FROM pg_proc p
            JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE p.prokind = 'f'
            AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
        """
        
        if not include_aggregates:
            query += " AND p.proisagg = false"
        
        if not include_window:
            query += " AND p.proiswindow = false"
        
        if schema:
            query += f" AND n.nspname = '{schema}'"
        
        query += " ORDER BY n.nspname, p.proname;"
        
        with self._conn.cursor() as cur:
            cur.execute(query)
            funcs = cur.fetchall()
        
        return [self.extract_function(f[0], f[1], f[2]) for f in funcs]
    
    def extract_aggregate_functions(self, schema: Optional[str] = None) -> List[FunctionDefinition]:
        query = """
            SELECT n.nspname, p.proname, pg_get_function_identity_arguments(p.oid)
            FROM pg_proc p
            JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE p.proisagg = true
            AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
        """
        
        if schema:
            query += f" AND n.nspname = '{schema}'"
        
        query += " ORDER BY n.nspname, p.proname;"
        
        with self._conn.cursor() as cur:
            cur.execute(query)
            funcs = cur.fetchall()
        
        results = []
        for f in funcs:
            func_def = self.extract_function(f[0], f[1], f[2])
            func_def.is_aggregate = True
            results.append(func_def)
        
        return results
