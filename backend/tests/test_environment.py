from fastapi.testclient import TestClient
from sqlalchemy import select, func, text
from sqlalchemy.orm import Session
from app.main import create_app, seed, Base, User, Order, Defect, EstimateItem, Message, StatusEvent

def advisor(client):
    code = client.post('/api/auth/request-code', json={'phone': '+70000000011'}).json()
    assert client.post('/api/auth/verify', json={'challenge_id': code['challenge_id'], 'code': code['demo_code']}).status_code == 200


def test_seed_is_idempotent_and_has_required_demo_coverage(tmp_path):
    app = create_app(f'sqlite:///{tmp_path / "demo.db"}')
    with TestClient(app) as client:
        advisor(client)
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
        advisor(client)
        assert all(r['price_from'] > 0 for r in client.get('/api/demo/services').json())
        with app.state.engine.connect() as c:
            assert c.execute(text('PRAGMA foreign_key_check')).all() == []
        orders = client.get('/api/demo/orders').json()
        assert len(orders) == 20 and len({r['id'] for r in orders}) == 20


def test_empty_database_when_demo_seed_disabled(tmp_path):
    app = create_app(f'sqlite:///{tmp_path / "empty.db"}', demo_seed=False)
    with TestClient(app) as client:
        assert client.get('/health').json()['status'] == 'ok'
        assert client.get('/api/demo/summary').status_code == 401
        with Session(app.state.engine) as s:
            assert s.scalar(select(func.count()).select_from(Order)) == 0


def test_openapi_includes_sprint1_and_environment():
    paths = create_app('sqlite://').openapi()['paths']
    assert {'/health', '/api/demo/services', '/api/auth/verify', '/api/bookings', '/api/orders/{order_id}/status'} <= set(paths)
    assert 'post' in paths['/api/bookings']
