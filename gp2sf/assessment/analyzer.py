"""
Assessment Analyzer - Analyze Greenplum database for migration complexity
"""
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
import re


class Complexity(Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ObjectCategory(Enum):
    TABLE = "table"
    VIEW = "view"
    MATERIALIZED_VIEW = "materialized_view"
    FUNCTION = "function"
    PROCEDURE = "procedure"
    TRIGGER = "trigger"
    INDEX = "index"
    SEQUENCE = "sequence"
    TYPE = "type"
    EXTENSION = "extension"
    EXTERNAL_TABLE = "external_table"


@dataclass
class ObjectAssessment:
    name: str
    schema: str
    category: ObjectCategory
    complexity: Complexity
    issues: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    estimated_effort_hours: float = 0.0
    auto_convertible: bool = True


@dataclass
class DatabaseAssessment:
    database_name: str
    total_objects: int = 0
    objects_by_category: Dict[str, int] = field(default_factory=dict)
    objects_by_complexity: Dict[str, int] = field(default_factory=dict)
    object_assessments: List[ObjectAssessment] = field(default_factory=list)
    unsupported_features: List[Dict] = field(default_factory=list)
    total_estimated_effort: float = 0.0
    overall_complexity: Complexity = Complexity.LOW
    summary: str = ""


class AssessmentAnalyzer:
    """Analyze Greenplum database for Snowflake migration"""
    
    EFFORT_ESTIMATES = {
        ObjectCategory.TABLE: {
            Complexity.LOW: 0.5,
            Complexity.MEDIUM: 2.0,
            Complexity.HIGH: 4.0,
            Complexity.CRITICAL: 8.0
        },
        ObjectCategory.VIEW: {
            Complexity.LOW: 0.25,
            Complexity.MEDIUM: 1.0,
            Complexity.HIGH: 2.0,
            Complexity.CRITICAL: 4.0
        },
        ObjectCategory.FUNCTION: {
            Complexity.LOW: 1.0,
            Complexity.MEDIUM: 4.0,
            Complexity.HIGH: 8.0,
            Complexity.CRITICAL: 16.0
        },
        ObjectCategory.PROCEDURE: {
            Complexity.LOW: 1.0,
            Complexity.MEDIUM: 4.0,
            Complexity.HIGH: 8.0,
            Complexity.CRITICAL: 16.0
        },
        ObjectCategory.TRIGGER: {
            Complexity.LOW: 2.0,
            Complexity.MEDIUM: 4.0,
            Complexity.HIGH: 8.0,
            Complexity.CRITICAL: 16.0
        },
        ObjectCategory.EXTERNAL_TABLE: {
            Complexity.LOW: 1.0,
            Complexity.MEDIUM: 2.0,
            Complexity.HIGH: 4.0,
            Complexity.CRITICAL: 8.0
        }
    }
    
    COMPLEXITY_PATTERNS = {
        'critical': [
            (r'\bCREATE\s+EXTENSION\b', 'PostgreSQL extension'),
            (r'\bCREATE\s+(?:OR\s+REPLACE\s+)?RULE\b', 'Database rule'),
            (r'\bCREATE\s+(?:OR\s+REPLACE\s+)?TRIGGER\b', 'Database trigger'),
            (r'\bINHERITS\s*\(', 'Table inheritance'),
            (r'\bCREATE\s+(?:OR\s+REPLACE\s+)?AGGREGATE\b', 'Custom aggregate'),
            (r'\bCREATE\s+(?:OR\s+REPLACE\s+)?OPERATOR\b', 'Custom operator'),
            (r'\bCREATE\s+(?:OR\s+REPLACE\s+)?CAST\b', 'Custom cast'),
        ],
        'high': [
            (r'\bPL/Python\b|\bplpython', 'PL/Python function'),
            (r'\bPL/Perl\b|\bplperl', 'PL/Perl function'),
            (r'\bPL/Java\b|\bpljava', 'PL/Java function'),
            (r'\bSECURITY\s+DEFINER\b', 'Security definer function'),
            (r'\bRETURNS\s+SETOF\b', 'Set-returning function'),
            (r'\bRETURN\s+NEXT\b', 'RETURN NEXT in function'),
            (r'\bCURSOR\b', 'Cursor usage'),
            (r'%ROWTYPE\b', '%ROWTYPE reference'),
            (r'\bEXECUTE\s+', 'Dynamic SQL'),
            (r'\bFOREIGN\s+DATA\s+WRAPPER\b', 'Foreign data wrapper'),
            (r'\bGPFDIST\b', 'Greenplum distribution protocol'),
            (r'PARTITION\s+BY\s+(?:RANGE|LIST)\s*\([^)]+\)\s*\(', 'Complex partitioning'),
        ],
        'medium': [
            (r'\bTO_TSVECTOR\b|\bTO_TSQUERY\b', 'Full-text search'),
            (r'\bINTERVAL\b', 'Interval data type'),
            (r'\bARRAY\s*\[', 'Array constructor'),
            (r'\bJSONB?\b', 'JSON data type'),
            (r'\bHSTORE\b', 'HStore data type'),
            (r'\bGEOMETRY\b|\bGEOGRAPHY\b|\bPOINT\b|\bLINE\b', 'Geometric types'),
            (r'\bRAISE\s+', 'RAISE statement'),
            (r'\bEXCEPTION\b', 'Exception handling'),
            (r'\bON\s+CONFLICT\b', 'UPSERT operation'),
            (r'\bDISTINCT\s+ON\b', 'DISTINCT ON clause'),
            (r'\bWITH\s+RECURSIVE\b', 'Recursive CTE'),
            (r'\bGROUPING\s+SETS\b|\bROLLUP\b|\bCUBE\b', 'Advanced grouping'),
            (r'\bWINDOW\s+\w+\s+AS\b', 'Named window'),
            (r'\bLATERAL\b', 'LATERAL join'),
        ],
        'low': [
            (r'\bSERIAL\b|\bBIGSERIAL\b', 'Serial type'),
            (r'\bTEXT\b', 'Text type'),
            (r'\bBOOLEAN\b', 'Boolean type'),
            (r'\bTIMESTAMPTZ\b', 'Timestamp with timezone'),
            (r'\bBYTEA\b', 'Binary data'),
            (r'\bNOW\(\)', 'NOW() function'),
            (r'\bCOALESCE\b', 'COALESCE function'),
            (r'::', 'Type cast operator'),
        ]
    }
    
    def __init__(self, options: Optional[Dict] = None):
        self.options = options or {}
        
    def assess_database(self, database_objects: Dict) -> DatabaseAssessment:
        assessment = DatabaseAssessment(
            database_name=database_objects.get('name', 'unknown')
        )
        
        for table in database_objects.get('tables', []):
            obj_assessment = self.assess_object(
                table.get('definition', ''),
                ObjectCategory.TABLE,
                table.get('name', ''),
                table.get('schema', 'public')
            )
            assessment.object_assessments.append(obj_assessment)
        
        for view in database_objects.get('views', []):
            obj_assessment = self.assess_object(
                view.get('definition', ''),
                ObjectCategory.VIEW,
                view.get('name', ''),
                view.get('schema', 'public')
            )
            assessment.object_assessments.append(obj_assessment)
        
        for func in database_objects.get('functions', []):
            obj_assessment = self.assess_object(
                func.get('definition', ''),
                ObjectCategory.FUNCTION,
                func.get('name', ''),
                func.get('schema', 'public')
            )
            assessment.object_assessments.append(obj_assessment)
        
        for proc in database_objects.get('procedures', []):
            obj_assessment = self.assess_object(
                proc.get('definition', ''),
                ObjectCategory.PROCEDURE,
                proc.get('name', ''),
                proc.get('schema', 'public')
            )
            assessment.object_assessments.append(obj_assessment)
        
        for trigger in database_objects.get('triggers', []):
            obj_assessment = self.assess_object(
                trigger.get('definition', ''),
                ObjectCategory.TRIGGER,
                trigger.get('name', ''),
                trigger.get('schema', 'public')
            )
            assessment.object_assessments.append(obj_assessment)
        
        self._calculate_summary(assessment)
        
        return assessment
    
    def assess_object(self, definition: str, category: ObjectCategory,
                     name: str, schema: str) -> ObjectAssessment:
        complexity = Complexity.LOW
        issues = []
        warnings = []
        recommendations = []
        auto_convertible = True
        
        for pattern, desc in self.COMPLEXITY_PATTERNS['critical']:
            if re.search(pattern, definition, re.I):
                complexity = Complexity.CRITICAL
                issues.append(f"Critical: {desc} detected - requires manual conversion")
                auto_convertible = False
        
        if complexity != Complexity.CRITICAL:
            for pattern, desc in self.COMPLEXITY_PATTERNS['high']:
                if re.search(pattern, definition, re.I):
                    complexity = max(complexity, Complexity.HIGH, key=lambda x: list(Complexity).index(x))
                    warnings.append(f"High complexity: {desc} may require manual adjustment")
        
        if complexity not in (Complexity.CRITICAL, Complexity.HIGH):
            for pattern, desc in self.COMPLEXITY_PATTERNS['medium']:
                if re.search(pattern, definition, re.I):
                    complexity = max(complexity, Complexity.MEDIUM, key=lambda x: list(Complexity).index(x))
                    warnings.append(f"Medium complexity: {desc} needs verification")
        
        recommendations.extend(self._generate_recommendations(definition, category))
        
        effort = self._estimate_effort(category, complexity)
        
        return ObjectAssessment(
            name=name,
            schema=schema,
            category=category,
            complexity=complexity,
            issues=issues,
            warnings=warnings,
            recommendations=recommendations,
            estimated_effort_hours=effort,
            auto_convertible=auto_convertible
        )
    
    def assess_sql_file(self, file_path: str) -> List[ObjectAssessment]:
        with open(file_path, 'r') as f:
            content = f.read()
        
        assessments = []
        
        statement_patterns = [
            (r'CREATE\s+(?:OR\s+REPLACE\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+\.)?(\w+)', ObjectCategory.TABLE),
            (r'CREATE\s+(?:OR\s+REPLACE\s+)?VIEW\s+(\w+\.)?(\w+)', ObjectCategory.VIEW),
            (r'CREATE\s+(?:OR\s+REPLACE\s+)?FUNCTION\s+(\w+\.)?(\w+)', ObjectCategory.FUNCTION),
            (r'CREATE\s+(?:OR\s+REPLACE\s+)?PROCEDURE\s+(\w+\.)?(\w+)', ObjectCategory.PROCEDURE),
            (r'CREATE\s+(?:OR\s+REPLACE\s+)?TRIGGER\s+(\w+)', ObjectCategory.TRIGGER),
        ]
        
        for pattern, category in statement_patterns:
            for match in re.finditer(pattern, content, re.I):
                if category == ObjectCategory.TRIGGER:
                    name = match.group(1)
                    schema = 'public'
                else:
                    schema = (match.group(1) or 'public.').rstrip('.')
                    name = match.group(2)
                
                start = match.start()
                end = self._find_statement_end(content, start)
                statement = content[start:end]
                
                assessment = self.assess_object(statement, category, name, schema)
                assessments.append(assessment)
        
        return assessments
    
    def _find_statement_end(self, content: str, start: int) -> int:
        depth = 0
        in_string = False
        in_dollar_quote = False
        i = start
        
        while i < len(content):
            char = content[i]
            
            if content[i:i+2] == '$$':
                in_dollar_quote = not in_dollar_quote
                i += 2
                continue
            
            if not in_dollar_quote:
                if char == "'" and (i == 0 or content[i-1] != '\\'):
                    in_string = not in_string
                
                if not in_string:
                    if char == '(':
                        depth += 1
                    elif char == ')':
                        depth -= 1
                    elif char == ';' and depth == 0:
                        return i + 1
            
            i += 1
        
        return len(content)
    
    def _generate_recommendations(self, definition: str, 
                                 category: ObjectCategory) -> List[str]:
        recommendations = []
        
        if re.search(r'\bINDEX\b', definition, re.I):
            recommendations.append("Consider CLUSTER BY for optimizing query patterns instead of indexes")
        
        if re.search(r'\bDISTRIBUTED\s+BY\b', definition, re.I):
            recommendations.append("Use CLUSTER BY to optimize for similar distribution patterns")
        
        if re.search(r'\bPARTITION\s+BY\b', definition, re.I):
            recommendations.append("Snowflake uses automatic micro-partitioning; consider clustering keys")
        
        if re.search(r'\bTRIGGER\b', definition, re.I):
            recommendations.append("Convert triggers to Snowflake Streams and Tasks")
        
        if re.search(r'\bEXTERNAL\s+TABLE\b', definition, re.I):
            recommendations.append("Create Snowflake external stage and external table")
        
        if re.search(r'\bGPFDIST\b', definition, re.I):
            recommendations.append("Replace gpfdist with Snowflake stages (S3, Azure, GCS)")
        
        if re.search(r'\bTO_TSVECTOR\b', definition, re.I):
            recommendations.append("Consider Snowflake Cortex Search for full-text search capabilities")
        
        if re.search(r'\bPL/Python\b', definition, re.I):
            recommendations.append("Rewrite PL/Python functions as Snowpark Python UDFs")
        
        return recommendations
    
    def _estimate_effort(self, category: ObjectCategory, 
                        complexity: Complexity) -> float:
        if category in self.EFFORT_ESTIMATES:
            return self.EFFORT_ESTIMATES[category].get(complexity, 1.0)
        return 1.0
    
    def _calculate_summary(self, assessment: DatabaseAssessment):
        assessment.total_objects = len(assessment.object_assessments)
        
        for obj in assessment.object_assessments:
            cat = obj.category.value
            assessment.objects_by_category[cat] = assessment.objects_by_category.get(cat, 0) + 1
            
            comp = obj.complexity.value
            assessment.objects_by_complexity[comp] = assessment.objects_by_complexity.get(comp, 0) + 1
            
            assessment.total_estimated_effort += obj.estimated_effort_hours
            
            if not obj.auto_convertible:
                assessment.unsupported_features.append({
                    'object': f"{obj.schema}.{obj.name}",
                    'category': obj.category.value,
                    'issues': obj.issues
                })
        
        critical = assessment.objects_by_complexity.get('CRITICAL', 0)
        high = assessment.objects_by_complexity.get('HIGH', 0)
        medium = assessment.objects_by_complexity.get('MEDIUM', 0)
        
        if critical > 0:
            assessment.overall_complexity = Complexity.CRITICAL
        elif high > assessment.total_objects * 0.2:
            assessment.overall_complexity = Complexity.HIGH
        elif medium > assessment.total_objects * 0.3:
            assessment.overall_complexity = Complexity.MEDIUM
        else:
            assessment.overall_complexity = Complexity.LOW
        
        assessment.summary = self._generate_summary_text(assessment)
    
    def _generate_summary_text(self, assessment: DatabaseAssessment) -> str:
        return f"""
Migration Assessment Summary for {assessment.database_name}
================================================================

Total Objects: {assessment.total_objects}
Overall Complexity: {assessment.overall_complexity.value}
Estimated Total Effort: {assessment.total_estimated_effort:.1f} hours

Objects by Category:
{self._format_dict(assessment.objects_by_category)}

Objects by Complexity:
{self._format_dict(assessment.objects_by_complexity)}

Objects Requiring Manual Conversion: {len(assessment.unsupported_features)}
"""
    
    def _format_dict(self, d: Dict) -> str:
        return '\n'.join(f"  - {k}: {v}" for k, v in sorted(d.items()))
