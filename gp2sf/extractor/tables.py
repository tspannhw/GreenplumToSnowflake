"""
Table Extractor - Specialized extraction for Greenplum tables
"""
from typing import Dict, List, Optional
from dataclasses import dataclass, field


@dataclass
class Column:
    name: str
    data_type: str
    nullable: bool = True
    default: Optional[str] = None
    max_length: Optional[int] = None
    precision: Optional[int] = None
    scale: Optional[int] = None
    is_primary_key: bool = False
    is_distribution_key: bool = False


@dataclass
class Constraint:
    name: str
    constraint_type: str
    definition: str
    columns: List[str] = field(default_factory=list)


@dataclass
class TableDefinition:
    schema: str
    name: str
    columns: List[Column] = field(default_factory=list)
    constraints: List[Constraint] = field(default_factory=list)
    distribution_type: str = "DISTRIBUTED RANDOMLY"
    distribution_columns: List[str] = field(default_factory=list)
    partition_by: Optional[str] = None
    storage_options: Dict = field(default_factory=dict)
    is_external: bool = False
    external_location: Optional[str] = None


class TableExtractor:
    """Extract detailed table information from Greenplum"""
    
    def __init__(self, connection):
        self._conn = connection
    
    def extract_table_definition(self, schema: str, table_name: str) -> TableDefinition:
        columns = self._extract_columns(schema, table_name)
        constraints = self._extract_constraints(schema, table_name)
        distribution = self._extract_distribution(schema, table_name)
        partitions = self._extract_partitions(schema, table_name)
        external_info = self._extract_external_info(schema, table_name)
        
        return TableDefinition(
            schema=schema,
            name=table_name,
            columns=columns,
            constraints=constraints,
            distribution_type=distribution.get('type', 'DISTRIBUTED RANDOMLY'),
            distribution_columns=distribution.get('columns', []),
            partition_by=partitions.get('partition_by'),
            is_external=external_info.get('is_external', False),
            external_location=external_info.get('location')
        )
    
    def _extract_columns(self, schema: str, table_name: str) -> List[Column]:
        query = f"""
            SELECT 
                a.attname as column_name,
                pg_catalog.format_type(a.atttypid, a.atttypmod) as data_type,
                NOT a.attnotnull as nullable,
                pg_get_expr(d.adbin, d.adrelid) as default_value,
                CASE WHEN pk.conkey @> ARRAY[a.attnum] THEN true ELSE false END as is_pk,
                CASE WHEN dist.attrnums @> ARRAY[a.attnum] THEN true ELSE false END as is_dist
            FROM pg_attribute a
            JOIN pg_class c ON c.oid = a.attrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
            LEFT JOIN pg_constraint pk ON pk.conrelid = c.oid AND pk.contype = 'p'
            LEFT JOIN gp_distribution_policy dist ON dist.localoid = c.oid
            WHERE n.nspname = '{schema}'
            AND c.relname = '{table_name}'
            AND a.attnum > 0
            AND NOT a.attisdropped
            ORDER BY a.attnum;
        """
        
        with self._conn.cursor() as cur:
            cur.execute(query)
            columns = [dict(zip([desc[0] for desc in cur.description], row)) 
                      for row in cur.fetchall()]
        
        return [
            Column(
                name=col['column_name'],
                data_type=col['data_type'],
                nullable=col['nullable'],
                default=col['default_value'],
                is_primary_key=col['is_pk'],
                is_distribution_key=col['is_dist']
            ) for col in columns
        ]
    
    def _extract_constraints(self, schema: str, table_name: str) -> List[Constraint]:
        query = f"""
            SELECT 
                co.conname as constraint_name,
                co.contype as constraint_type,
                pg_get_constraintdef(co.oid, true) as definition
            FROM pg_constraint co
            JOIN pg_class c ON c.oid = co.conrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = '{schema}'
            AND c.relname = '{table_name}';
        """
        
        with self._conn.cursor() as cur:
            cur.execute(query)
            constraints = [dict(zip([desc[0] for desc in cur.description], row)) 
                         for row in cur.fetchall()]
        
        constraint_type_map = {
            'p': 'PRIMARY KEY',
            'f': 'FOREIGN KEY',
            'u': 'UNIQUE',
            'c': 'CHECK',
            'x': 'EXCLUSION'
        }
        
        return [
            Constraint(
                name=c['constraint_name'],
                constraint_type=constraint_type_map.get(c['constraint_type'], c['constraint_type']),
                definition=c['definition']
            ) for c in constraints
        ]
    
    def _extract_distribution(self, schema: str, table_name: str) -> Dict:
        query = f"""
            SELECT 
                dp.policytype,
                array_agg(a.attname ORDER BY dp.attrnums) as dist_columns
            FROM gp_distribution_policy dp
            JOIN pg_class c ON c.oid = dp.localoid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            LEFT JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = ANY(dp.attrnums)
            WHERE n.nspname = '{schema}'
            AND c.relname = '{table_name}'
            GROUP BY dp.policytype, dp.localoid;
        """
        
        try:
            with self._conn.cursor() as cur:
                cur.execute(query)
                row = cur.fetchone()
                if row:
                    policy_type = row[0]
                    columns = row[1] if row[1] else []
                    
                    if policy_type == 'p':
                        return {'type': 'DISTRIBUTED BY', 'columns': columns}
                    elif policy_type == 'r':
                        return {'type': 'DISTRIBUTED REPLICATED', 'columns': []}
                    else:
                        return {'type': 'DISTRIBUTED RANDOMLY', 'columns': []}
        except Exception:
            pass
        
        return {'type': 'DISTRIBUTED RANDOMLY', 'columns': []}
    
    def _extract_partitions(self, schema: str, table_name: str) -> Dict:
        query = f"""
            SELECT 
                partitiontype,
                partitionboundary
            FROM pg_partitions
            WHERE schemaname = '{schema}'
            AND tablename = '{table_name}'
            LIMIT 1;
        """
        
        try:
            with self._conn.cursor() as cur:
                cur.execute(query)
                row = cur.fetchone()
                if row:
                    return {'partition_by': row[1]}
        except Exception:
            pass
        
        return {}
    
    def _extract_external_info(self, schema: str, table_name: str) -> Dict:
        query = f"""
            SELECT 
                e.location,
                e.fmttype,
                e.fmtopts
            FROM pg_exttable e
            JOIN pg_class c ON c.oid = e.reloid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = '{schema}'
            AND c.relname = '{table_name}';
        """
        
        try:
            with self._conn.cursor() as cur:
                cur.execute(query)
                row = cur.fetchone()
                if row:
                    return {
                        'is_external': True,
                        'location': row[0],
                        'format_type': row[1],
                        'format_options': row[2]
                    }
        except Exception:
            pass
        
        return {'is_external': False}
