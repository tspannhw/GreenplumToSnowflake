"""
Tests for Greenplum to Snowflake Conversion Engine
"""
import pytest
from gp2sf.converter import ConversionEngine, DDLConverter
from gp2sf.converter.rules import convert_data_type, convert_function, get_type_compatibility


class TestDataTypeConversion:
    
    def test_serial_to_identity(self):
        assert convert_data_type('serial') == 'INTEGER IDENTITY'
        assert convert_data_type('bigserial') == 'BIGINT IDENTITY'
        assert convert_data_type('smallserial') == 'SMALLINT IDENTITY'
    
    def test_text_to_varchar(self):
        assert convert_data_type('text') == 'VARCHAR(16777216)'
    
    def test_timestamp_types(self):
        assert convert_data_type('timestamptz') == 'TIMESTAMP_TZ'
        assert convert_data_type('timestamp with time zone') == 'TIMESTAMP_TZ'
        assert convert_data_type('timestamp without time zone') == 'TIMESTAMP_NTZ'
    
    def test_json_types(self):
        assert convert_data_type('json') == 'VARIANT'
        assert convert_data_type('jsonb') == 'VARIANT'
    
    def test_numeric_with_precision(self):
        assert convert_data_type('numeric(10,2)') == 'NUMBER(10,2)'
        assert convert_data_type('decimal(15,4)') == 'NUMBER(15,4)'
    
    def test_varchar_with_length(self):
        assert convert_data_type('varchar(255)') == 'VARCHAR(255)'
    
    def test_bytea_to_binary(self):
        assert convert_data_type('bytea') == 'BINARY'
    
    def test_interval_to_varchar(self):
        assert convert_data_type('interval') == 'VARCHAR(100)'
    
    def test_uuid_to_varchar(self):
        assert convert_data_type('uuid') == 'VARCHAR(36)'


class TestTypeCompatibility:
    
    def test_compatible_type(self):
        result = get_type_compatibility('integer')
        assert result['compatible'] is True
        assert result['complexity'] == 'LOW'
    
    def test_interval_has_issues(self):
        result = get_type_compatibility('interval')
        assert len(result['issues']) > 0
        assert result['complexity'] == 'HIGH'
    
    def test_json_has_notes(self):
        result = get_type_compatibility('jsonb')
        assert len(result['notes']) > 0


class TestConversionEngine:
    
    @pytest.fixture
    def engine(self):
        return ConversionEngine()
    
    def test_simple_table_conversion(self, engine):
        sql = "CREATE TABLE test (id SERIAL PRIMARY KEY, name TEXT);"
        result = engine.convert(sql)
        
        assert result.success
        assert 'INTEGER IDENTITY' in result.converted
        assert 'VARCHAR(16777216)' in result.converted
    
    def test_distributed_by_removal(self, engine):
        sql = "CREATE TABLE test (id INT) DISTRIBUTED BY (id);"
        result = engine.convert(sql)
        
        assert 'DISTRIBUTED BY' not in result.converted
    
    def test_now_function_conversion(self, engine):
        sql = "SELECT now() FROM dual;"
        result = engine.convert(sql)
        
        assert 'CURRENT_TIMESTAMP()' in result.converted
    
    def test_json_operator_conversion(self, engine):
        sql = "SELECT data->>'key' FROM table1;"
        result = engine.convert(sql)
        
        assert result.success
    
    def test_complexity_assessment(self, engine):
        simple_sql = "CREATE TABLE t (id INT);"
        complex_sql = "CREATE TRIGGER tr BEFORE UPDATE ON t FOR EACH ROW EXECUTE FUNCTION f();"
        
        simple_result = engine.convert(simple_sql)
        complex_result = engine.convert(complex_sql)
        
        assert simple_result.complexity == 'LOW'
        assert complex_result.complexity == 'HIGH'


class TestDDLConverter:
    
    @pytest.fixture
    def converter(self):
        return DDLConverter()
    
    def test_table_name_extraction(self, converter):
        ddl = "CREATE TABLE myschema.mytable (id INT);"
        result = converter.convert_create_table(ddl)
        
        assert result.schema == 'myschema'
        assert result.table_name == 'mytable'
    
    def test_default_schema(self, converter):
        ddl = "CREATE TABLE mytable (id INT);"
        result = converter.convert_create_table(ddl)
        
        assert result.schema == 'public'
    
    def test_storage_options_removal(self, converter):
        ddl = """CREATE TABLE t (id INT) 
                 WITH (appendonly=true, compresstype=zstd);"""
        result = converter.convert_create_table(ddl)
        
        assert 'appendonly' not in result.snowflake_ddl.lower()
        assert 'Storage options' in str(result.removed_clauses)
    
    def test_clustering_suggestion(self, converter):
        ddl = "CREATE TABLE t (id INT) DISTRIBUTED BY (id);"
        result = converter.convert_create_table(ddl)
        
        assert result.suggested_clustering is not None
        assert 'id' in result.suggested_clustering.lower()


class TestFunctionConversion:
    
    def test_now_function(self):
        converted, notes = convert_function('now()')
        assert 'CURRENT_TIMESTAMP()' in converted
    
    def test_string_agg_function(self):
        converted, notes = convert_function("string_agg(col, ',')")
        assert 'LISTAGG' in converted
    
    def test_to_char_function(self):
        converted, notes = convert_function("to_char(date, 'YYYY-MM-DD')")
        assert 'TO_VARCHAR' in converted
    
    def test_unsupported_function(self):
        converted, notes = convert_function('pg_sleep(1)')
        assert len(notes) > 0
        assert 'UNSUPPORTED' in notes[0]


class TestSyntaxConversion:
    
    @pytest.fixture
    def engine(self):
        return ConversionEngine()
    
    def test_type_cast_operator(self, engine):
        sql = "SELECT value::integer FROM t;"
        result = engine.convert(sql)
        
        assert 'CAST' in result.converted or '::' in result.converted
    
    def test_boolean_literals(self, engine):
        sql = "SELECT * FROM t WHERE active = true;"
        result = engine.convert(sql)
        
        assert result.success
    
    def test_array_constructor(self, engine):
        sql = "SELECT ARRAY[1, 2, 3];"
        result = engine.convert(sql)
        
        assert 'ARRAY_CONSTRUCT' in result.converted


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
