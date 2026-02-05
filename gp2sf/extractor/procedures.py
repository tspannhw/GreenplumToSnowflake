"""
Procedure Extractor - Specialized extraction for Greenplum stored procedures
"""
from typing import List, Dict, Optional
from dataclasses import dataclass, field


@dataclass
class Parameter:
    name: str
    data_type: str
    mode: str = 'IN'
    default: Optional[str] = None


@dataclass
class ProcedureDefinition:
    schema: str
    name: str
    parameters: List[Parameter] = field(default_factory=list)
    body: str = ""
    language: str = "plpgsql"
    description: Optional[str] = None
    security_definer: bool = False


class ProcedureExtractor:
    """Extract detailed procedure information from Greenplum"""
    
    def __init__(self, connection):
        self._conn = connection
    
    def extract_procedure(self, schema: str, proc_name: str) -> ProcedureDefinition:
        proc_info = self._get_procedure_info(schema, proc_name)
        parameters = self._parse_parameters(proc_info.get('arguments', ''))
        
        return ProcedureDefinition(
            schema=schema,
            name=proc_name,
            parameters=parameters,
            body=proc_info.get('prosrc', ''),
            language=proc_info.get('language', 'plpgsql'),
            description=proc_info.get('description'),
            security_definer=proc_info.get('security_definer', False)
        )
    
    def _get_procedure_info(self, schema: str, proc_name: str) -> Dict:
        query = f"""
            SELECT 
                p.prosrc,
                l.lanname as language,
                pg_get_function_identity_arguments(p.oid) as arguments,
                p.prosecdef as security_definer,
                d.description
            FROM pg_proc p
            JOIN pg_namespace n ON n.oid = p.pronamespace
            JOIN pg_language l ON l.oid = p.prolang
            LEFT JOIN pg_description d ON d.objoid = p.oid
            WHERE n.nspname = '{schema}'
            AND p.proname = '{proc_name}'
            AND p.prokind = 'p';
        """
        
        with self._conn.cursor() as cur:
            cur.execute(query)
            row = cur.fetchone()
            if row:
                return {
                    'prosrc': row[0],
                    'language': row[1],
                    'arguments': row[2],
                    'security_definer': row[3],
                    'description': row[4]
                }
        return {}
    
    def _parse_parameters(self, arg_string: str) -> List[Parameter]:
        if not arg_string:
            return []
        
        parameters = []
        for arg in arg_string.split(','):
            arg = arg.strip()
            if not arg:
                continue
            
            parts = arg.split()
            mode = 'IN'
            
            if parts[0].upper() in ('IN', 'OUT', 'INOUT'):
                mode = parts[0].upper()
                parts = parts[1:]
            
            if len(parts) >= 2:
                name = parts[0]
                data_type = ' '.join(parts[1:])
            else:
                name = f"param_{len(parameters)}"
                data_type = parts[0] if parts else 'unknown'
            
            parameters.append(Parameter(
                name=name,
                data_type=data_type,
                mode=mode
            ))
        
        return parameters
    
    def extract_all_procedures(self, schema: Optional[str] = None) -> List[ProcedureDefinition]:
        query = """
            SELECT n.nspname, p.proname
            FROM pg_proc p
            JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE p.prokind = 'p'
            AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
        """
        
        if schema:
            query += f" AND n.nspname = '{schema}'"
        
        query += " ORDER BY n.nspname, p.proname;"
        
        with self._conn.cursor() as cur:
            cur.execute(query)
            procs = cur.fetchall()
        
        return [self.extract_procedure(p[0], p[1]) for p in procs]
