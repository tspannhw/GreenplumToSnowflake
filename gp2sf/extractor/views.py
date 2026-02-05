"""
View Extractor - Specialized extraction for Greenplum views
"""
from typing import List, Dict, Optional
from dataclasses import dataclass, field


@dataclass
class ViewDefinition:
    schema: str
    name: str
    definition: str
    is_materialized: bool = False
    columns: List[str] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    description: Optional[str] = None


class ViewExtractor:
    """Extract detailed view information from Greenplum"""
    
    def __init__(self, connection):
        self._conn = connection
    
    def extract_view(self, schema: str, view_name: str) -> ViewDefinition:
        view_info = self._get_view_info(schema, view_name)
        columns = self._get_view_columns(schema, view_name)
        dependencies = self._get_view_dependencies(schema, view_name)
        
        return ViewDefinition(
            schema=schema,
            name=view_name,
            definition=view_info.get('definition', ''),
            is_materialized=view_info.get('is_materialized', False),
            columns=columns,
            dependencies=dependencies,
            description=view_info.get('description')
        )
    
    def _get_view_info(self, schema: str, view_name: str) -> Dict:
        query = f"""
            SELECT 
                c.relkind,
                pg_get_viewdef(c.oid, true) as definition,
                d.description
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            LEFT JOIN pg_description d ON d.objoid = c.oid AND d.objsubid = 0
            WHERE n.nspname = '{schema}'
            AND c.relname = '{view_name}'
            AND c.relkind IN ('v', 'm');
        """
        
        with self._conn.cursor() as cur:
            cur.execute(query)
            row = cur.fetchone()
            if row:
                return {
                    'is_materialized': row[0] == 'm',
                    'definition': row[1],
                    'description': row[2]
                }
        return {}
    
    def _get_view_columns(self, schema: str, view_name: str) -> List[str]:
        query = f"""
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = '{schema}'
            AND table_name = '{view_name}'
            ORDER BY ordinal_position;
        """
        
        with self._conn.cursor() as cur:
            cur.execute(query)
            return [row[0] for row in cur.fetchall()]
    
    def _get_view_dependencies(self, schema: str, view_name: str) -> List[str]:
        query = f"""
            SELECT DISTINCT 
                dep_ns.nspname || '.' || dep_cl.relname as dependent_object
            FROM pg_depend d
            JOIN pg_class cl ON cl.oid = d.refobjid
            JOIN pg_namespace ns ON ns.oid = cl.relnamespace
            JOIN pg_class dep_cl ON dep_cl.oid = d.objid
            JOIN pg_namespace dep_ns ON dep_ns.oid = dep_cl.relnamespace
            WHERE ns.nspname = '{schema}'
            AND cl.relname = '{view_name}'
            AND d.deptype = 'n'
            AND dep_cl.relkind IN ('r', 'v', 'm');
        """
        
        try:
            with self._conn.cursor() as cur:
                cur.execute(query)
                return [row[0] for row in cur.fetchall()]
        except Exception:
            return []
    
    def extract_all_views(self, schema: Optional[str] = None) -> List[ViewDefinition]:
        query = """
            SELECT n.nspname, c.relname
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.relkind = 'v'
            AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
        """
        
        if schema:
            query += f" AND n.nspname = '{schema}'"
        
        query += " ORDER BY n.nspname, c.relname;"
        
        with self._conn.cursor() as cur:
            cur.execute(query)
            views = cur.fetchall()
        
        return [self.extract_view(v[0], v[1]) for v in views]
    
    def extract_all_materialized_views(self, schema: Optional[str] = None) -> List[ViewDefinition]:
        query = """
            SELECT n.nspname, c.relname
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.relkind = 'm'
            AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
        """
        
        if schema:
            query += f" AND n.nspname = '{schema}'"
        
        query += " ORDER BY n.nspname, c.relname;"
        
        with self._conn.cursor() as cur:
            cur.execute(query)
            views = cur.fetchall()
        
        return [self.extract_view(v[0], v[1]) for v in views]
