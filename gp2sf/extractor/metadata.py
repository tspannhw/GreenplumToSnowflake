"""
Greenplum Metadata Extractor - Extracts database objects from Greenplum
"""
import psycopg2
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
import json

@dataclass
class DatabaseObject:
    name: str
    schema: str
    object_type: str
    definition: str
    dependencies: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

@dataclass
class GreenplumDatabase:
    name: str
    schemas: List[str] = field(default_factory=list)
    tables: List[DatabaseObject] = field(default_factory=list)
    views: List[DatabaseObject] = field(default_factory=list)
    materialized_views: List[DatabaseObject] = field(default_factory=list)
    functions: List[DatabaseObject] = field(default_factory=list)
    procedures: List[DatabaseObject] = field(default_factory=list)
    triggers: List[DatabaseObject] = field(default_factory=list)
    indexes: List[DatabaseObject] = field(default_factory=list)
    sequences: List[DatabaseObject] = field(default_factory=list)
    types: List[DatabaseObject] = field(default_factory=list)
    external_tables: List[DatabaseObject] = field(default_factory=list)

class GreenplumExtractor:
    """Extract metadata and DDL from Greenplum database"""
    
    EXTRACTION_QUERIES = {
        'schemas': """
            SELECT schema_name 
            FROM information_schema.schemata 
            WHERE schema_name NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
            ORDER BY schema_name;
        """,
        'tables': """
            SELECT 
                t.schemaname as schema_name,
                t.tablename as table_name,
                d.description,
                pg_get_tabledef(c.oid) as table_def,
                CASE 
                    WHEN p.parrelid IS NOT NULL THEN 'partitioned'
                    WHEN e.fmttype IS NOT NULL THEN 'external'
                    ELSE 'regular'
                END as table_type
            FROM pg_tables t
            JOIN pg_class c ON c.relname = t.tablename
            JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = t.schemaname
            LEFT JOIN pg_description d ON d.objoid = c.oid AND d.objsubid = 0
            LEFT JOIN pg_partitions p ON p.parrelid = c.oid
            LEFT JOIN pg_exttable e ON e.reloid = c.oid
            WHERE t.schemaname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
            ORDER BY t.schemaname, t.tablename;
        """,
        'columns': """
            SELECT 
                c.table_schema,
                c.table_name,
                c.column_name,
                c.ordinal_position,
                c.column_default,
                c.is_nullable,
                c.data_type,
                c.character_maximum_length,
                c.numeric_precision,
                c.numeric_scale,
                c.udt_name
            FROM information_schema.columns c
            WHERE c.table_schema NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
            ORDER BY c.table_schema, c.table_name, c.ordinal_position;
        """,
        'views': """
            SELECT 
                n.nspname as schema_name,
                c.relname as view_name,
                pg_get_viewdef(c.oid, true) as view_definition,
                d.description
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            LEFT JOIN pg_description d ON d.objoid = c.oid AND d.objsubid = 0
            WHERE c.relkind = 'v'
            AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
            ORDER BY n.nspname, c.relname;
        """,
        'materialized_views': """
            SELECT 
                n.nspname as schema_name,
                c.relname as mv_name,
                pg_get_viewdef(c.oid, true) as mv_definition,
                d.description
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            LEFT JOIN pg_description d ON d.objoid = c.oid AND d.objsubid = 0
            WHERE c.relkind = 'm'
            AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
            ORDER BY n.nspname, c.relname;
        """,
        'functions': """
            SELECT 
                n.nspname as schema_name,
                p.proname as function_name,
                pg_get_function_identity_arguments(p.oid) as arguments,
                pg_get_functiondef(p.oid) as function_def,
                l.lanname as language,
                p.provolatile as volatility,
                p.proisstrict as is_strict,
                p.prosecdef as security_definer,
                t.typname as return_type,
                d.description
            FROM pg_proc p
            JOIN pg_namespace n ON n.oid = p.pronamespace
            JOIN pg_language l ON l.oid = p.prolang
            JOIN pg_type t ON t.oid = p.prorettype
            LEFT JOIN pg_description d ON d.objoid = p.oid
            WHERE n.nspname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
            AND p.prokind = 'f'
            ORDER BY n.nspname, p.proname;
        """,
        'procedures': """
            SELECT 
                n.nspname as schema_name,
                p.proname as procedure_name,
                pg_get_function_identity_arguments(p.oid) as arguments,
                pg_get_functiondef(p.oid) as procedure_def,
                l.lanname as language,
                d.description
            FROM pg_proc p
            JOIN pg_namespace n ON n.oid = p.pronamespace
            JOIN pg_language l ON l.oid = p.prolang
            LEFT JOIN pg_description d ON d.objoid = p.oid
            WHERE n.nspname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
            AND p.prokind = 'p'
            ORDER BY n.nspname, p.proname;
        """,
        'triggers': """
            SELECT 
                n.nspname as schema_name,
                t.tgname as trigger_name,
                c.relname as table_name,
                pg_get_triggerdef(t.oid, true) as trigger_def,
                CASE t.tgtype & 1 WHEN 1 THEN 'ROW' ELSE 'STATEMENT' END as trigger_level,
                CASE t.tgtype & 66
                    WHEN 2 THEN 'BEFORE'
                    WHEN 64 THEN 'INSTEAD OF'
                    ELSE 'AFTER'
                END as trigger_timing,
                array_to_string(array_agg(
                    CASE 
                        WHEN t.tgtype & 4 > 0 THEN 'INSERT'
                        WHEN t.tgtype & 8 > 0 THEN 'DELETE'
                        WHEN t.tgtype & 16 > 0 THEN 'UPDATE'
                        WHEN t.tgtype & 32 > 0 THEN 'TRUNCATE'
                    END
                ), ', ') as trigger_events
            FROM pg_trigger t
            JOIN pg_class c ON c.oid = t.tgrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE NOT t.tgisinternal
            AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
            GROUP BY n.nspname, t.tgname, c.relname, t.oid, t.tgtype
            ORDER BY n.nspname, c.relname, t.tgname;
        """,
        'indexes': """
            SELECT 
                schemaname as schema_name,
                tablename as table_name,
                indexname as index_name,
                indexdef as index_definition
            FROM pg_indexes
            WHERE schemaname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
            ORDER BY schemaname, tablename, indexname;
        """,
        'sequences': """
            SELECT 
                n.nspname as schema_name,
                c.relname as sequence_name,
                s.start_value,
                s.minimum_value,
                s.maximum_value,
                s.increment,
                s.cycle_option
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_sequences s ON s.schemaname = n.nspname AND s.sequencename = c.relname
            WHERE c.relkind = 'S'
            AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
            ORDER BY n.nspname, c.relname;
        """,
        'constraints': """
            SELECT 
                n.nspname as schema_name,
                c.relname as table_name,
                co.conname as constraint_name,
                co.contype as constraint_type,
                pg_get_constraintdef(co.oid, true) as constraint_def
            FROM pg_constraint co
            JOIN pg_class c ON c.oid = co.conrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
            ORDER BY n.nspname, c.relname, co.conname;
        """,
        'distribution': """
            SELECT 
                n.nspname as schema_name,
                c.relname as table_name,
                d.attrnums as distribution_columns,
                d.policytype as policy_type
            FROM gp_distribution_policy d
            JOIN pg_class c ON c.oid = d.localoid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
            ORDER BY n.nspname, c.relname;
        """,
        'external_tables': """
            SELECT 
                n.nspname as schema_name,
                c.relname as table_name,
                e.location as locations,
                e.fmttype as format_type,
                e.fmtopts as format_options,
                e.command as external_command,
                e.rejectlimit as reject_limit,
                e.encoding as encoding
            FROM pg_exttable e
            JOIN pg_class c ON c.oid = e.reloid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
            ORDER BY n.nspname, c.relname;
        """,
        'partitions': """
            SELECT 
                schemaname as schema_name,
                tablename as parent_table,
                partitionschemaname as partition_schema,
                partitiontablename as partition_name,
                partitiontype as partition_type,
                partitionrangestart as range_start,
                partitionrangeend as range_end,
                partitionlistvalues as list_values,
                partitionrank as partition_rank
            FROM pg_partitions
            WHERE schemaname NOT IN ('pg_catalog', 'information_schema', 'gp_toolkit')
            ORDER BY schemaname, tablename, partitionrank;
        """
    }

    def __init__(self, host: str, port: int = 5432, database: str = "postgres",
                 user: str = "gpadmin", password: str = ""):
        self.connection_params = {
            'host': host,
            'port': port,
            'database': database,
            'user': user,
            'password': password
        }
        self._conn = None

    def connect(self) -> bool:
        try:
            self._conn = psycopg2.connect(**self.connection_params)
            return True
        except psycopg2.Error as e:
            raise ConnectionError(f"Failed to connect to Greenplum: {e}")

    def disconnect(self):
        if self._conn:
            self._conn.close()
            self._conn = None

    def _execute_query(self, query: str) -> List[Dict]:
        if not self._conn:
            raise RuntimeError("Not connected to database")
        
        with self._conn.cursor() as cur:
            cur.execute(query)
            columns = [desc[0] for desc in cur.description]
            return [dict(zip(columns, row)) for row in cur.fetchall()]

    def extract_all(self) -> GreenplumDatabase:
        db = GreenplumDatabase(name=self.connection_params['database'])
        
        for extractor_name, query in self.EXTRACTION_QUERIES.items():
            try:
                results = self._execute_query(query)
                setattr(db, f"_{extractor_name}_raw", results)
            except psycopg2.Error as e:
                print(f"Warning: Failed to extract {extractor_name}: {e}")
        
        return db

    def extract_schemas(self) -> List[str]:
        results = self._execute_query(self.EXTRACTION_QUERIES['schemas'])
        return [r['schema_name'] for r in results]

    def extract_tables(self, schema: Optional[str] = None) -> List[DatabaseObject]:
        query = self.EXTRACTION_QUERIES['tables']
        if schema:
            query = query.replace(
                "ORDER BY t.schemaname",
                f"AND t.schemaname = '{schema}' ORDER BY t.schemaname"
            )
        
        results = self._execute_query(query)
        return [
            DatabaseObject(
                name=r['table_name'],
                schema=r['schema_name'],
                object_type=r.get('table_type', 'table'),
                definition=r.get('table_def', ''),
                metadata={
                    'description': r.get('description'),
                    'table_type': r.get('table_type')
                }
            ) for r in results
        ]

    def extract_views(self, schema: Optional[str] = None) -> List[DatabaseObject]:
        query = self.EXTRACTION_QUERIES['views']
        if schema:
            query = query.replace(
                "ORDER BY n.nspname",
                f"AND n.nspname = '{schema}' ORDER BY n.nspname"
            )
        
        results = self._execute_query(query)
        return [
            DatabaseObject(
                name=r['view_name'],
                schema=r['schema_name'],
                object_type='view',
                definition=r.get('view_definition', ''),
                metadata={'description': r.get('description')}
            ) for r in results
        ]

    def extract_functions(self, schema: Optional[str] = None) -> List[DatabaseObject]:
        query = self.EXTRACTION_QUERIES['functions']
        if schema:
            query = query.replace(
                "ORDER BY n.nspname",
                f"AND n.nspname = '{schema}' ORDER BY n.nspname"
            )
        
        results = self._execute_query(query)
        return [
            DatabaseObject(
                name=r['function_name'],
                schema=r['schema_name'],
                object_type='function',
                definition=r.get('function_def', ''),
                metadata={
                    'arguments': r.get('arguments'),
                    'language': r.get('language'),
                    'return_type': r.get('return_type'),
                    'volatility': r.get('volatility'),
                    'is_strict': r.get('is_strict'),
                    'security_definer': r.get('security_definer'),
                    'description': r.get('description')
                }
            ) for r in results
        ]

    def extract_procedures(self, schema: Optional[str] = None) -> List[DatabaseObject]:
        query = self.EXTRACTION_QUERIES['procedures']
        if schema:
            query = query.replace(
                "ORDER BY n.nspname",
                f"AND n.nspname = '{schema}' ORDER BY n.nspname"
            )
        
        results = self._execute_query(query)
        return [
            DatabaseObject(
                name=r['procedure_name'],
                schema=r['schema_name'],
                object_type='procedure',
                definition=r.get('procedure_def', ''),
                metadata={
                    'arguments': r.get('arguments'),
                    'language': r.get('language'),
                    'description': r.get('description')
                }
            ) for r in results
        ]

    def export_to_json(self, output_path: str):
        db = self.extract_all()
        with open(output_path, 'w') as f:
            json.dump(db.__dict__, f, indent=2, default=str)

    def export_ddl_files(self, output_dir: str):
        import os
        
        os.makedirs(output_dir, exist_ok=True)
        
        for table in self.extract_tables():
            filepath = os.path.join(output_dir, 'tables', f"{table.schema}.{table.name}.sql")
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            with open(filepath, 'w') as f:
                f.write(f"-- Table: {table.schema}.{table.name}\n")
                f.write(table.definition)
        
        for view in self.extract_views():
            filepath = os.path.join(output_dir, 'views', f"{view.schema}.{view.name}.sql")
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            with open(filepath, 'w') as f:
                f.write(f"-- View: {view.schema}.{view.name}\n")
                f.write(f"CREATE OR REPLACE VIEW {view.schema}.{view.name} AS\n")
                f.write(view.definition)
        
        for func in self.extract_functions():
            filepath = os.path.join(output_dir, 'functions', f"{func.schema}.{func.name}.sql")
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            with open(filepath, 'w') as f:
                f.write(f"-- Function: {func.schema}.{func.name}\n")
                f.write(func.definition)

        for proc in self.extract_procedures():
            filepath = os.path.join(output_dir, 'procedures', f"{proc.schema}.{proc.name}.sql")
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            with open(filepath, 'w') as f:
                f.write(f"-- Procedure: {proc.schema}.{proc.name}\n")
                f.write(proc.definition)
