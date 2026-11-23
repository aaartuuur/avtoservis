from fastapi.testclient import TestClient
from sqlalchemy import select, func, text
from sqlalchemy.orm import Session
from app.main import create_app, seed, Base, User, Order, Defect, EstimateItem, Message, StatusEvent


def test_seed_is_idempotent_and_has_required_demo_coverage(tmp_path):
    app = create_app(f'sqlite:///{tmp_path / "demo.db"}')
    with TestClient(app) as client:
        assert client.get('/health').json()['status'] == 'ok'
        first = client.get('/api/demo/summary').json()
        assert (first['clients'], first['cars'], first['bays'], first['orders']) == (10, 10, 6, 20)
        assert set(first['roles']) == {'client', 'advisor', 'mechanic'}
        assert len(first['statuses']) == 7
        seed(app.state.engine)
        assert client.get('/api/demo/summary').json() == first
        with Session(app.state.engine) as s:
            for model in [Defect, EstimateItem, Message, StatusEvent]:
                assert s.scalar(select(func.count()).select_from(model)) == 20


def test_foreign_key_integrity_and_prices(tmp_path):
    app = create_app(f'sqlite:///{tmp_path / "demo.db"}')
    with TestClient(app) as client:
        assert all(r['price_from'] > 0 for r in client.get('/api/demo/services').json())
        with app.state.engine.connect() as c:
            assert c.execute(text('PRAGMA foreign_key_check')).all() == []
        orders = client.get('/api/demo/orders').json()
        assert len(orders) == 20 and len({r['id'] for r in orders}) == 20


def test_empty_database_when_demo_seed_disabled(tmp_path):
    app = create_app(f'sqlite:///{tmp_path / "empty.db"}', demo_seed=False)
    with TestClient(app) as client:
        assert client.get('/api/demo/summary').json()['orders'] == 0


def test_openapi_has_only_environment_endpoints():
    paths = create_app('sqlite://').openapi()['paths']
    assert set(paths) == {'/health', '/api/demo/summary', '/api/demo/services', '/api/demo/orders'}
    assert all('post' not in methods for methods in paths.values())
