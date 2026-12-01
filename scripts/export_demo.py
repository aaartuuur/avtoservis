"""Create PostgreSQL INSERTs from the same synthetic dataset used by the API."""
import json
import sys
from pathlib import Path
from sqlalchemy import create_engine, insert, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'backend'))
from app.main import Base, seed, Car, Service

engine = create_engine('sqlite://')
Base.metadata.create_all(engine)
seed(engine)
statements = ['-- Synthetic demo only. Apply schema_postgresql.sql to an EMPTY database first.', 'BEGIN;']
with engine.connect() as c:
    for table in Base.metadata.sorted_tables:
        for row in c.execute(select(table)).mappings():
            statement = insert(table).values(**row).compile(
                dialect=postgresql.dialect(), compile_kwargs={'literal_binds': True})
            statements.append(str(statement) + ';')
        if 'id' in table.c and table.c.id.type.python_type is int:
            statements.append(f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), COALESCE(MAX(id), 1), COUNT(*) > 0) FROM {table.name};")
statements.append('COMMIT;')
(root / 'docs/demo_seed_postgresql.sql').write_text('\n'.join(statements), encoding='utf-8')
folder = root / 'stubs'
folder.mkdir(exist_ok=True)
with Session(engine) as s:
    cars = {r.vin: {'model': r.model, 'year': 2020 + r.id % 6} for r in s.scalars(select(Car))}
    services = [{'id': r.id, 'name': r.name, 'price_from': float(r.price_from)} for r in s.scalars(select(Service))]
(folder / 'vin.json').write_text(json.dumps(cars, ensure_ascii=False, indent=2), encoding='utf-8')
(folder / 'price_list.json').write_text(json.dumps(services, ensure_ascii=False, indent=2), encoding='utf-8')
(folder / 'parts.json').write_text(json.dumps([{'id': 'DEMO-PART-01', 'name': 'Шаровая опора (демо)', 'price': 2600}], ensure_ascii=False, indent=2), encoding='utf-8')
print('Exported demo SQL, VIN, prices and parts stubs')
