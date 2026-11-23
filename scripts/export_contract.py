"""Export/check the implemented environment API. Future product APIs are not invented."""
import json
import sys
from pathlib import Path
import yaml
from sqlalchemy.schema import CreateTable
from sqlalchemy.dialects import postgresql

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'backend'))
from app.main import create_app, Base

schema = create_app('sqlite://').openapi()
contract = root / 'docs/openapi.yaml'
if '--check' in sys.argv:
    assert yaml.safe_load(contract.read_text(encoding='utf-8')) == schema, 'OpenAPI differs from implementation'
    print('OpenAPI matches implementation')
else:
    contract.write_text(yaml.safe_dump(schema, allow_unicode=True, sort_keys=False), encoding='utf-8')
    ddl = '\n\n'.join(str(CreateTable(t).compile(dialect=postgresql.dialect())) + ';'
                       for t in Base.metadata.sorted_tables)
    (root / 'docs/schema_postgresql.sql').write_text(ddl, encoding='utf-8')
    print('Exported OpenAPI and PostgreSQL schema')
