import time
from datetime import datetime, timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.main import create_app
from app.models import Order, User
from app.sprint1 import Booking, LoginCode, LoginSession, MOSCOW, TRANSITIONS

@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(f'sqlite:///{tmp_path / "s1.db"}')) as c:
        yield c

def login(c, phone='+70000000001'):
    r=c.post('/api/auth/request-code',json={'phone':phone})
    assert r.status_code==200,r.text
    code=r.json()
    r=c.post('/api/auth/verify',json={'challenge_id':code['challenge_id'],'code':code['demo_code']})
    assert r.status_code==200,r.text
    return r.json()

def workday():
    day=datetime.now(MOSCOW).date()+timedelta(days=1)
    while day.weekday()==6:day+=timedelta(days=1)
    return str(day)

def payload(**kw):
    d=dict(service_id=1,car_id=1,day=workday(),at='10:00',consent=True,
           complaint='Стук в подвеске',request_key='booking-request-0001')
    d.update(kw)
    return d

def test_invalid_phone_and_code_then_one_time_session(client):
    assert client.post('/api/auth/request-code',json={'phone':'123'}).status_code==422
    code=client.post('/api/auth/request-code',json={'phone':'8 (000) 000-00-01'}).json()
    wrong='000000' if code['demo_code']!='000000' else '111111'
    data={'challenge_id':code['challenge_id'],'code':wrong}
    assert client.post('/api/auth/verify',json=data).status_code==400
    data['code']=code['demo_code']
    response=client.post('/api/auth/verify',json=data)
    assert response.status_code==200
    assert 'HttpOnly' in response.headers['set-cookie']
    assert client.post('/api/auth/verify',json=data).status_code==400
    assert client.get('/api/auth/me').json()['id']==1
    assert client.post('/api/auth/logout',json={}).status_code==204
    assert client.get('/api/auth/me').status_code==401

def test_expired_code_and_attempt_limit(client):
    code=client.post('/api/auth/request-code',json={'phone':'+70000000001'}).json()
    with Session(client.app.state.engine) as s:
        row=s.get(LoginCode,code['challenge_id']);row.expires=int(time.time())-1;s.commit()
    assert client.post('/api/auth/verify',json={'challenge_id':code['challenge_id'],'code':code['demo_code']}).status_code==400
    code=client.post('/api/auth/request-code',json={'phone':'+70000000002'}).json()
    wrong='000000' if code['demo_code']!='000000' else '111111'
    for _ in range(5):assert client.post('/api/auth/verify',json={'challenge_id':code['challenge_id'],'code':wrong}).status_code==400
    assert client.post('/api/auth/verify',json={'challenge_id':code['challenge_id'],'code':code['demo_code']}).status_code==400

def test_resend_limit_and_expired_session(client):
    login(client)
    assert client.post('/api/auth/request-code',json={'phone':'+70000000001'}).status_code==429
    with Session(client.app.state.engine) as s:
        row=s.scalar(select(LoginSession));row.expires=int(time.time())-1;s.commit()
    assert client.get('/api/auth/me').status_code==401

def test_unknown_phone_cannot_choose_staff_role(client):
    user=login(client,'+79990000001')
    assert user['role']=='client'
    assert client.get('/api/staff/reference').status_code==403
    assert client.get('/api/bookings').json()==[]

def test_mutations_reject_foreign_origin(client):
    assert client.post('/api/auth/request-code',json={'phone':'+70000000001'},headers={'Origin':'https://external.example'}).status_code==403

def test_booking_persists_idempotency_and_client_isolation(client):
    assert client.get('/api/slots',params={'day':workday(),'service_id':1}).status_code==401
    login(client)
    available=client.get('/api/slots',params={'day':workday(),'service_id':1}).json()
    assert any(v['at']=='10:00' and v['available']==6 for v in available)
    assert client.post('/api/bookings',json=payload(consent=False)).status_code==422
    assert client.post('/api/bookings',json=payload(car_id=2)).status_code==404
    first=client.post('/api/bookings',json=payload())
    assert first.status_code==201,first.text
    again=client.post('/api/bookings',json=payload())
    assert again.json()['id']==first.json()['id']
    assert client.post('/api/bookings',json=payload(complaint='Другая жалоба')).status_code==409
    assert client.get('/api/bookings').json()[0]['id']==first.json()['id']
    client.post('/api/auth/logout',json={})
    login(client,'+70000000002')
    assert client.get('/api/bookings').json()==[]
    assert client.get('/api/orders/1').status_code==404
    assert client.get('/api/orders/1/history').status_code==404

def test_slot_capacity_and_invalid_dates(client):
    login(client)
    for i in range(6):
        r=client.post('/api/bookings',json=payload(request_key=f'booking-request-{i:04}'))
        assert r.status_code==201,r.text
    assert client.post('/api/bookings',json=payload(request_key='booking-request-9999')).status_code==409
    times=client.get('/api/slots',params={'day':workday(),'service_id':1}).json()
    assert not any(v['at']=='10:00' for v in times)
    assert client.post('/api/bookings',json=payload(at='18:00',request_key='invalid-time-0001')).status_code==422
    assert client.get('/api/slots',params={'day':'2020-01-01','service_id':1}).status_code==422
    assert client.get('/api/slots',params={'day':workday(),'service_id':999}).status_code==404

def test_manual_car_and_vin_stub(client):
    login(client,'+79990000001')
    assert client.get('/api/vin/DEMO0000000000001').json()['model']=='Lada Vesta'
    assert client.get('/api/vin/UNKNOWN0000000001').status_code==404
    data={'vin':'TEST0000000000001','model':'Test Auto'}
    r=client.post('/api/cars',json=data)
    assert r.status_code==201,r.text
    assert client.post('/api/cars',json=data).json()['id']==r.json()['id']
    assert len(client.get('/api/cars').json())==1
    client.post('/api/auth/logout',json={});login(client,'+79990000002')
    assert client.post('/api/cars',json=data).status_code==409

def test_staff_roles_booking_to_order_and_date_history(client):
    login(client)
    b=client.post('/api/bookings',json=payload()).json()
    assert client.post(f"/api/bookings/{b['id']}/order",json={'bay_id':b['bay_id'],'mechanic_id':12}).status_code==403
    assert client.get('/api/demo/orders').status_code==403
    client.post('/api/auth/logout',json={});login(client,'+70000000011')
    assert client.get('/api/bookings').json()[0]['id']==b['id']
    assert len(client.get('/api/staff/reference').json()['bays'])==6
    r=client.post(f"/api/bookings/{b['id']}/order",json={'bay_id':b['bay_id'],'mechanic_id':12})
    assert r.status_code==201,r.text
    oid=r.json()['order_id']
    assert client.post(f"/api/bookings/{b['id']}/order",json={'bay_id':b['bay_id'],'mechanic_id':12}).json()['order_id']==oid
    assert client.get(f'/api/orders/{oid}').json()['status']=='Принят'
    assert client.post(f'/api/orders/{oid}/status',json={'status':'В работе'}).status_code==200
    assert [r['status'] for r in client.get(f'/api/orders/{oid}/history').json()]==['Принят','В работе']
    assert client.post(f'/api/orders/{oid}/planned-date',json={'day':workday()}).status_code==200
    assert len(client.get(f'/api/orders/{oid}/date-history').json())==2
    client.post('/api/auth/logout',json={});login(client,'+70000000012')
    assert client.get('/api/staff/reference').status_code==403
    assert client.get('/api/bookings').status_code==403
    assert client.get('/api/orders/1').status_code==404
    assert client.get(f'/api/orders/{oid}').status_code==200
    assert 'mechanic_id' not in client.get(f'/api/orders/{oid}').json()
    assert client.post(f'/api/orders/{oid}/planned-date',json={'day':workday()}).status_code==403

@pytest.mark.parametrize('before',list(TRANSITIONS))
@pytest.mark.parametrize('after',list(TRANSITIONS))
def test_every_status_pair(client,before,after):
    login(client,'+70000000011')
    with Session(client.app.state.engine) as s:
        s.get(Order,1).status=before;s.commit()
    r=client.post('/api/orders/1/status',json={'status':after})
    assert r.status_code==(200 if after in TRANSITIONS[before] else 409),r.text

def test_unapproved_estimate_blocks_execution(client):
    login(client,'+70000000011')
    # Seed order 3 is waiting for approval with a pending estimate.
    assert client.post('/api/orders/3/status',json={'status':'Выполняется'}).status_code==409
    assert client.get('/api/orders/3').json()['status']=='Ожидает согласования'
