"""
CLI - Command Line Interface for Greenplum to Snowflake Migration Tool
"""
import click
import os
import sys
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.panel import Panel

from .extractor import GreenplumExtractor
from .converter import ConversionEngine, DDLConverter
from .assessment import AssessmentAnalyzer, AssessmentReporter


console = Console()


@click.group()
@click.version_option(version='1.0.0', prog_name='gp2sf')
def cli():
    """Greenplum to Snowflake Migration & Assessment Utility"""
    pass


@cli.command()
@click.option('--host', '-h', required=True, help='Greenplum host')
@click.option('--port', '-p', default=5432, help='Greenplum port')
@click.option('--database', '-d', required=True, help='Database name')
@click.option('--user', '-u', default='gpadmin', help='Username')
@click.option('--password', '-P', default='', help='Password')
@click.option('--output', '-o', required=True, help='Output report path')
@click.option('--format', '-f', default='markdown', 
              type=click.Choice(['markdown', 'json', 'html', 'csv']))
def assess(host, port, database, user, password, output, format):
    """Assess Greenplum database for migration complexity"""
    
    console.print(Panel.fit(
        f"[bold blue]Assessing Greenplum Database[/bold blue]\n"
        f"Host: {host}:{port}\n"
        f"Database: {database}",
        title="GP2SF Assessment"
    ))
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console
    ) as progress:
        task = progress.add_task("Connecting to Greenplum...", total=None)
        
        try:
            extractor = GreenplumExtractor(
                host=host,
                port=port,
                database=database,
                user=user,
                password=password
            )
            extractor.connect()
            progress.update(task, description="Connected!")
        except Exception as e:
            console.print(f"[red]Connection failed: {e}[/red]")
            sys.exit(1)
        
        progress.update(task, description="Extracting metadata...")
        
        try:
            tables = extractor.extract_tables()
            views = extractor.extract_views()
            functions = extractor.extract_functions()
            procedures = extractor.extract_procedures()
            
            db_objects = {
                'name': database,
                'tables': [{'name': t.name, 'schema': t.schema, 'definition': t.definition} 
                          for t in tables],
                'views': [{'name': v.name, 'schema': v.schema, 'definition': v.definition} 
                         for v in views],
                'functions': [{'name': f.name, 'schema': f.schema, 'definition': f.definition} 
                             for f in functions],
                'procedures': [{'name': p.name, 'schema': p.schema, 'definition': p.definition} 
                              for p in procedures],
            }
            
        except Exception as e:
            console.print(f"[red]Extraction failed: {e}[/red]")
            console.print("[yellow]Proceeding with sample assessment...[/yellow]")
            db_objects = {'name': database, 'tables': [], 'views': [], 
                         'functions': [], 'procedures': []}
        finally:
            extractor.disconnect()
        
        progress.update(task, description="Analyzing migration complexity...")
        
        analyzer = AssessmentAnalyzer()
        assessment = analyzer.assess_database(db_objects)
        
        progress.update(task, description="Generating report...")
        
        reporter = AssessmentReporter()
        
        if format == 'markdown':
            reporter.generate_markdown_report(assessment, output)
        elif format == 'json':
            reporter.generate_json_report(assessment, output)
        elif format == 'html':
            reporter.generate_html_report(assessment, output)
        elif format == 'csv':
            reporter.generate_csv_report(assessment, output)
        
        progress.update(task, description="Done!")
    
    table = Table(title="Assessment Summary")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")
    
    table.add_row("Total Objects", str(assessment.total_objects))
    table.add_row("Overall Complexity", assessment.overall_complexity.value)
    table.add_row("Estimated Effort", f"{assessment.total_estimated_effort:.1f} hours")
    table.add_row("Auto-Convertible", 
                  str(len([o for o in assessment.object_assessments if o.auto_convertible])))
    table.add_row("Report Output", output)
    
    console.print(table)
    console.print(f"\n[green]Assessment complete! Report saved to {output}[/green]")


@cli.command()
@click.option('--input', '-i', required=True, help='Input SQL file or directory')
@click.option('--output', '-o', required=True, help='Output file or directory')
@click.option('--recursive', '-r', is_flag=True, help='Process directories recursively')
def convert(input, output, recursive):
    """Convert Greenplum SQL to Snowflake"""
    
    console.print(Panel.fit(
        f"[bold blue]Converting SQL[/bold blue]\n"
        f"Input: {input}\n"
        f"Output: {output}",
        title="GP2SF Convert"
    ))
    
    engine = ConversionEngine()
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console
    ) as progress:
        
        if os.path.isfile(input):
            task = progress.add_task(f"Converting {os.path.basename(input)}...", total=None)
            
            with open(input, 'r') as f:
                sql_content = f.read()
            
            result = engine.convert(sql_content)
            
            os.makedirs(os.path.dirname(output) or '.', exist_ok=True)
            with open(output, 'w') as f:
                f.write(f"-- Converted from Greenplum to Snowflake\n")
                f.write(f"-- Complexity: {result.complexity}\n")
                if result.warnings:
                    f.write(f"-- Warnings: {len(result.warnings)}\n")
                    for w in result.warnings[:5]:
                        f.write(f"--   {w}\n")
                f.write(f"\n{result.converted}\n")
            
            progress.update(task, description="Done!")
            
        elif os.path.isdir(input):
            task = progress.add_task("Converting directory...", total=None)
            
            pattern = "**/*.sql" if recursive else "*.sql"
            engine.convert_directory(input, output, pattern)
            
            progress.update(task, description="Done!")
        else:
            console.print(f"[red]Error: {input} not found[/red]")
            sys.exit(1)
    
    stats = engine.get_stats()
    
    table = Table(title="Conversion Summary")
    table.add_column("Metric", style="cyan")
    table.add_column("Count", style="green")
    
    table.add_row("Total Statements", str(stats.total_statements))
    table.add_row("Successful", str(stats.successful))
    table.add_row("With Warnings", str(stats.with_warnings))
    table.add_row("Failed", str(stats.failed))
    
    console.print(table)
    console.print(f"\n[green]Conversion complete![/green]")


@cli.command()
@click.option('--input', '-i', required=True, help='Input SQL file')
@click.option('--type', '-t', default='all',
              type=click.Choice(['all', 'table', 'view', 'function', 'procedure']))
def analyze(input, type):
    """Analyze single SQL file for conversion issues"""
    
    console.print(f"[bold]Analyzing: {input}[/bold]\n")
    
    analyzer = AssessmentAnalyzer()
    assessments = analyzer.assess_sql_file(input)
    
    for obj in assessments:
        if type != 'all' and obj.category.value != type:
            continue
        
        console.print(Panel(
            f"[bold]{obj.schema}.{obj.name}[/bold]\n"
            f"Category: {obj.category.value}\n"
            f"Complexity: [{_complexity_color(obj.complexity.value)}]{obj.complexity.value}[/]\n"
            f"Estimated Effort: {obj.estimated_effort_hours:.1f} hours\n"
            f"Auto-Convertible: {'Yes' if obj.auto_convertible else 'No'}",
            title=obj.name
        ))
        
        if obj.issues:
            console.print("[red]Issues:[/red]")
            for issue in obj.issues:
                console.print(f"  • {issue}")
        
        if obj.warnings:
            console.print("[yellow]Warnings:[/yellow]")
            for warning in obj.warnings:
                console.print(f"  • {warning}")
        
        if obj.recommendations:
            console.print("[green]Recommendations:[/green]")
            for rec in obj.recommendations:
                console.print(f"  • {rec}")
        
        console.print()


@cli.command()
def mappings():
    """Show data type and function mappings"""
    
    from .converter.rules import get_all_type_mappings, get_all_function_mappings
    
    type_mappings = get_all_type_mappings()
    func_mappings = get_all_function_mappings()
    
    table = Table(title="Data Type Mappings")
    table.add_column("Greenplum Type", style="cyan")
    table.add_column("Snowflake Type", style="green")
    
    for gp_type, sf_type in sorted(type_mappings.items())[:30]:
        table.add_row(gp_type, sf_type)
    
    console.print(table)
    console.print(f"\n[dim]Showing 30 of {len(type_mappings)} type mappings[/dim]\n")
    
    func_table = Table(title="Function Mappings (Sample)")
    func_table.add_column("Greenplum Function", style="cyan")
    func_table.add_column("Snowflake Function", style="green")
    
    for gp_func, sf_func in sorted(func_mappings.items())[:30]:
        func_table.add_row(gp_func, sf_func)
    
    console.print(func_table)
    console.print(f"\n[dim]Showing 30 of {len(func_mappings)} function mappings[/dim]")


@cli.command()
@click.option('--assessment', '-a', required=True, help='Assessment report (JSON)')
@click.option('--output', '-o', required=True, help='Migration plan output')
def plan(assessment, output):
    """Generate migration execution plan from assessment"""
    
    import json
    
    with open(assessment, 'r') as f:
        report = json.load(f)
    
    plan_content = f"""# Migration Execution Plan

**Database:** {report['metadata']['database_name']}
**Generated:** {report['metadata']['generated_at']}

## Phase 1: Preparation (Week 1)

### Tasks
- [ ] Set up Snowflake account and resources
- [ ] Create target database and schemas
- [ ] Configure Snowflake stages for data loading
- [ ] Set up CI/CD pipeline for DDL deployment

## Phase 2: Schema Migration (Week 2-3)

### Tables ({report['summary']['objects_by_category'].get('table', 0)} objects)
- [ ] Convert table DDL using gp2sf convert
- [ ] Review and adjust clustering keys
- [ ] Deploy tables to Snowflake
- [ ] Validate table structures

### Views ({report['summary']['objects_by_category'].get('view', 0)} objects)
- [ ] Convert view definitions
- [ ] Test view queries
- [ ] Deploy views

## Phase 3: Code Objects (Week 4-5)

### Functions & Procedures ({report['summary']['objects_by_category'].get('function', 0) + report['summary']['objects_by_category'].get('procedure', 0)} objects)
- [ ] Convert PL/pgSQL to Snowflake Scripting
- [ ] Rewrite complex functions as Snowpark UDFs
- [ ] Test all converted code objects

### Manual Conversions ({report['summary']['manual_review_count']} objects)
Objects requiring manual intervention:
"""
    
    for feature in report.get('unsupported_features', []):
        plan_content += f"- [ ] {feature['object']} ({feature['category']})\n"
    
    plan_content += f"""

## Phase 4: Data Migration (Week 6-7)

- [ ] Export data from Greenplum
- [ ] Stage data in cloud storage (S3/Azure/GCS)
- [ ] Load data using COPY INTO or Snowpipe
- [ ] Validate row counts and data integrity

## Phase 5: Testing & Validation (Week 8)

- [ ] Run application test suite
- [ ] Performance testing
- [ ] User acceptance testing
- [ ] Security validation

## Phase 6: Cutover (Week 9)

- [ ] Final data sync
- [ ] Application cutover
- [ ] DNS/connection string updates
- [ ] Go-live validation

## Estimated Effort

| Phase | Hours |
|-------|-------|
| Preparation | 40 |
| Schema Migration | {report['summary']['total_estimated_effort_hours'] * 0.3:.0f} |
| Code Objects | {report['summary']['total_estimated_effort_hours'] * 0.4:.0f} |
| Data Migration | 40 |
| Testing | 40 |
| Cutover | 16 |
| **Total** | **{report['summary']['total_estimated_effort_hours'] + 136:.0f}** |

## Risk Mitigation

1. **Critical Objects**: {report['summary']['objects_by_complexity'].get('CRITICAL', 0)} objects need careful review
2. **Rollback Plan**: Keep Greenplum running in parallel for 2 weeks post-migration
3. **Data Validation**: Implement automated row count and checksum validation

---
*Generated by GP2SF Migration Planning Tool*
"""
    
    with open(output, 'w') as f:
        f.write(plan_content)
    
    console.print(f"[green]Migration plan saved to {output}[/green]")


def _complexity_color(complexity: str) -> str:
    colors = {
        'LOW': 'green',
        'MEDIUM': 'yellow',
        'HIGH': 'orange3',
        'CRITICAL': 'red'
    }
    return colors.get(complexity, 'white')


if __name__ == '__main__':
    cli()
