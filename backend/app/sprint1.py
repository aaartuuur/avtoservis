"""Sprint 1: demo OTP, role access, booking, order API and audited transitions."""
import hashlib
import json
import os
import re
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, String, UniqueConstraint, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from .models import Base, Bay, Car, EstimateItem, Order, Service, StatusEvent, User

router = APIRouter()
MOSCOW = timezone(timedelta(hours=3))
ORIGINS = {'http://127.0.0.1:5173', 'http://localhost:5173',
           'http://127.0.0.1:8000', 'http://localhost:8000'}
COOKIE = 'avtoservis_session'


class LoginCode(Base):
    __tablename__ = 'login_codes'
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    phone: Mapped[str] = mapped_column(String(20), index=True)
    digest: Mapped[str] = mapped_column(String(64))
    expires: Mapped[int]
    created: Mapped[int]
    attempts: Mapped[int] = mapped_column(default=0)
    used: Mapped[bool] = mapped_column(default=False)


class LoginSession(Base):
    __tablename__ = 'login_sessions'
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    expires: Mapped[int]


class Booking(Base):
    __tablename__ = 'bookings'
    __table_args__ = (UniqueConstraint('day', 'at', 'bay_id', name='uq_booking_slot'),
                      UniqueConstraint('user_id', 'request_key', name='uq_booking_request'))
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    car_id: Mapped[int] = mapped_column(ForeignKey('cars.id'))
    service_id: Mapped[int] = mapped_column(ForeignKey('services.id'))
    bay_id: Mapped[int] = mapped_column(ForeignKey('bays.id'))
    day: Mapped[str] = mapped_column(String(10))
    at: Mapped[str] = mapped_column(String(5))
    complaint: Mapped[str] = mapped_column(String(500))
    consent_at: Mapped[str] = mapped_column(String(40))
    request_key: Mapped[str] = mapped_column(String(64))
    request_hash: Mapped[str] = mapped_column(String(64))


class BookingOrder(Base):
    __tablename__ = 'booking_orders'
    booking_id: Mapped[int] = mapped_column(ForeignKey('bookings.id'), primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id'), unique=True)


class OrderDateEvent(Base):
    __tablename__ = 'order_date_events'
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id'))
    planned_day: Mapped[str] = mapped_column(String(10))
    at: Mapped[str] = mapped_column(String(40))


class PhoneIn(BaseModel):
    phone: str = Field(max_length=30)


class VerifyIn(BaseModel):
    challenge_id: str = Field(max_length=64)
    code: str = Field(pattern=r'^\d{6}$')


class CarIn(BaseModel):
    model: str = Field(min_length=2, max_length=100)
    vin: str = Field(pattern=r'^[A-Za-z0-9]{17}$')


class BookingIn(BaseModel):
    service_id: int = Field(gt=0)
    car_id: int = Field(gt=0)
    day: date
    at: str = Field(pattern=r'^\d{2}:00$')
    complaint: str = Field(default='', max_length=500)
    consent: bool
    request_key: str = Field(min_length=16, max_length=64)


class AssignIn(BaseModel):
    bay_id: int = Field(gt=0)
    mechanic_id: int = Field(gt=0)


class TransitionIn(BaseModel):
    status: str


class PlannedDateIn(BaseModel):
    day: date


TRANSITIONS = {
    'Принят': ['В работе'],
    'В работе': ['Ожидает согласования', 'Ожидает деталь'],
    'Ожидает согласования': ['Выполняется', 'Ожидает деталь'],
    'Выполняется': ['Готов', 'Ожидает деталь'],
    'Ожидает деталь': ['В работе', 'Ожидает согласования', 'Выполняется'],
    'Готов': ['Выдан'],
    'Выдан': [],
}


def db(request):
    return Session(request.app.state.engine)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def mutation_origin(request):
    if request.headers.get('origin') and request.headers['origin'] not in ORIGINS:
        raise HTTPException(403, 'Недопустимый источник запроса')


def public_user(user):
    return dict(id=user.id, name=user.name, role=user.role, phone=user.phone)


def require_user(request: Request, roles=None):
    token = request.cookies.get(COOKIE)
    with db(request) as s:
        session = s.get(LoginSession, digest(token)) if token else None
        if not session or session.expires <= int(time.time()):
            raise HTTPException(401, 'Войдите по номеру телефона')
        user = s.get(User, session.user_id)
        if not user or (roles is not None and user.role not in roles):
            raise HTTPException(403, 'Недостаточно прав')
        return public_user(user)


def user_order(s, order_id, user):
    order = s.get(Order, order_id)
    if not order:
        raise HTTPException(404, 'Наряд не найден')
    if user['role'] == 'client' and s.get(Car, order.car_id).owner_id != user['id']:
        raise HTTPException(404, 'Наряд не найден')
    if user['role'] == 'mechanic' and order.mechanic_id != user['id']:
        raise HTTPException(404, 'Наряд не найден')
    return order


def booking_dict(row):
    return dict(id=row.id, service_id=row.service_id, car_id=row.car_id,
                day=row.day, at=row.at, bay_id=row.bay_id, complaint=row.complaint,
                consent_at=row.consent_at)


def check_day(day):
    today = datetime.now(MOSCOW).date()
    if day < today or day > today + timedelta(days=30) or day.weekday() == 6:
        raise HTTPException(422, 'Выберите рабочий день в ближайшие 30 дней. Воскресенье — выходной.')


def slot_hours(day):
    now = datetime.now(MOSCOW)
    return [f'{h:02}:00' for h in range(9, 18)
            if datetime.combine(day, datetime.min.time(), MOSCOW).replace(hour=h) > now]


@router.post('/api/auth/request-code')
def request_code(body: PhoneIn, request: Request):
    mutation_origin(request)
    digits = re.sub(r'\D', '', body.phone)
    if len(digits) != 11 or digits[0] not in '78':
        raise HTTPException(422, 'Введите российский номер из 11 цифр, начиная с +7 или 8')
    phone = '+7' + digits[1:]
    now = int(time.time())
    with db(request) as s:
        latest = s.scalar(select(LoginCode).where(LoginCode.phone == phone).order_by(LoginCode.created.desc()))
        if latest and now - latest.created < 30:
            raise HTTPException(429, 'Повторный код доступен через 30 секунд')
        code = f'{secrets.randbelow(1000000):06}'
        challenge = secrets.token_urlsafe(24)
        s.add(LoginCode(id=challenge, phone=phone, digest=digest(challenge + code),
                        expires=now + 180, created=now))
        s.commit()
    return dict(challenge_id=challenge, demo_code=code, expires_in=180,
                message='Учебный код вместо SMS. Действует 3 минуты.')


@router.post('/api/auth/verify')
def verify(body: VerifyIn, request: Request, response: Response):
    mutation_origin(request)
    now = int(time.time())
    with db(request) as s:
        challenge = s.get(LoginCode, body.challenge_id)
        if not challenge or challenge.used or challenge.expires <= now or challenge.attempts >= 5:
            raise HTTPException(400, 'Код истёк, использован или заблокирован. Запросите новый.')
        if not secrets.compare_digest(challenge.digest, digest(challenge.id + body.code)):
            challenge.attempts += 1
            s.commit()
            raise HTTPException(400, 'Неверный код')
        # Conditional claim makes OTP one-time even for concurrent requests.
        claimed = s.execute(update(LoginCode).where(LoginCode.id == challenge.id,
                            LoginCode.used == False).values(used=True))
        if claimed.rowcount != 1:
            raise HTTPException(400, 'Код уже использован')
        user = s.scalar(select(User).where(User.phone == challenge.phone))
        if not user:
            user = User(name='Клиент', phone=challenge.phone, role='client')
            s.add(user)
            s.flush()
        token = secrets.token_urlsafe(32)
        s.add(LoginSession(digest=digest(token), user_id=user.id, expires=now + 8 * 3600))
        result = public_user(user)
        s.commit()
    response.set_cookie(COOKIE, token, httponly=True, samesite='lax', max_age=8 * 3600,
                        secure=os.getenv('COOKIE_SECURE', '0') == '1')
    return result


@router.get('/api/auth/me')
def me(request: Request):
    return require_user(request)


@router.post('/api/auth/logout', status_code=204)
def logout(request: Request, response: Response):
    mutation_origin(request)
    token = request.cookies.get(COOKIE)
    if token:
        with db(request) as s:
            existing = s.get(LoginSession, digest(token))
            if existing:
                s.delete(existing)
                s.commit()
    response.delete_cookie(COOKIE)


@router.get('/api/cars')
def cars(request: Request):
    user = require_user(request, {'client'})
    with db(request) as s:
        return [dict(id=r.id, vin=r.vin, model=r.model) for r in
                s.scalars(select(Car).where(Car.owner_id == user['id']).order_by(Car.id))]


@router.get('/api/vin/{vin}')
def vin_lookup(vin: str, request: Request):
    require_user(request, {'client'})
    path = Path(__file__).resolve().parents[2] / 'stubs' / 'vin.json'
    # Docker copies the same stubs into backend/stubs.
    if not path.exists():
        path = Path(__file__).resolve().parents[1] / 'stubs' / 'vin.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    value = data.get(vin.upper())
    if not value:
        raise HTTPException(404, 'VIN отсутствует в демонстрационной базе. Введите автомобиль вручную.')
    return value


@router.post('/api/cars', status_code=201)
def create_car(body: CarIn, request: Request):
    mutation_origin(request)
    user = require_user(request, {'client'})
    model = body.model.strip()
    if len(model) < 2:
        raise HTTPException(422, 'Укажите марку и модель')
    with db(request) as s:
        car = s.scalar(select(Car).where(Car.vin == body.vin.upper()))
        if car:
            if car.owner_id != user['id']:
                raise HTTPException(409, 'Автомобиль с таким VIN уже зарегистрирован')
            return dict(id=car.id, vin=car.vin, model=car.model)
        car = Car(owner_id=user['id'], vin=body.vin.upper(), model=model)
        s.add(car)
        try:
            s.commit()
        except IntegrityError:
            raise HTTPException(409, 'Автомобиль с таким VIN уже зарегистрирован')
        return dict(id=car.id, vin=car.vin, model=car.model)


@router.get('/api/slots')
def slots(day: date, service_id: int, request: Request):
    require_user(request, {'client'})
    check_day(day)
    with db(request) as s:
        if not s.get(Service, service_id):
            raise HTTPException(404, 'Услуга не найдена')
        bays = s.scalar(select(func.count()).select_from(Bay))
        occupied = dict(s.execute(select(Booking.at, func.count()).where(Booking.day == str(day)).group_by(Booking.at)).all())
        return [dict(at=at, available=bays-occupied.get(at, 0))
                for at in slot_hours(day) if bays > occupied.get(at, 0)]


@router.post('/api/bookings', status_code=201)
def book(body: BookingIn, request: Request):
    mutation_origin(request)
    user = require_user(request, {'client'})
    if not body.consent:
        raise HTTPException(422, 'Для записи требуется согласие на обработку данных')
    payload_hash = digest(body.model_dump_json(exclude={'request_key'}))
    with db(request) as s:
        existing = s.scalar(select(Booking).where(Booking.user_id == user['id'], Booking.request_key == body.request_key))
        if existing:
            if existing.request_hash != payload_hash:
                raise HTTPException(409, 'Ключ запроса уже использован для другой записи')
            return booking_dict(existing)
        check_day(body.day)
        if body.at not in slot_hours(body.day):
            raise HTTPException(422, 'Время недоступно')
        car = s.get(Car, body.car_id)
        if not car or car.owner_id != user['id']:
            raise HTTPException(404, 'Автомобиль не найден')
        if not s.get(Service, body.service_id):
            raise HTTPException(404, 'Услуга не найдена')
        bay_ids = list(s.scalars(select(Bay.id).order_by(Bay.id)))
        for bay_id in bay_ids:
            row = Booking(user_id=user['id'], car_id=body.car_id, service_id=body.service_id,
                          bay_id=bay_id, day=str(body.day), at=body.at,
                          complaint=body.complaint.strip(), consent_at=datetime.now(MOSCOW).isoformat(),
                          request_key=body.request_key, request_hash=payload_hash)
            try:
                s.add(row)
                s.commit()
                return booking_dict(row)
            except IntegrityError:
                s.rollback()
                # Another request may have won the same request key or the same bay.
                existing = s.scalar(select(Booking).where(Booking.user_id == user['id'], Booking.request_key == body.request_key))
                if existing:
                    if existing.request_hash != payload_hash:
                        raise HTTPException(409, 'Ключ запроса уже использован')
                    return booking_dict(existing)
        raise HTTPException(409, 'Это время только что заняли. Выберите другой слот.')


@router.get('/api/bookings')
def bookings(request: Request):
    user = require_user(request, {'client', 'advisor'})
    with db(request) as s:
        query = select(Booking)
        if user['role'] == 'client':
            query = query.where(Booking.user_id == user['id'])
        result = []
        for b in s.scalars(query.order_by(Booking.id.desc())):
            row = booking_dict(b)
            link = s.get(BookingOrder, b.id)
            row['order_id'] = link.order_id if link else None
            result.append(row)
        return result


@router.get('/api/staff/reference')
def reference(request: Request):
    require_user(request, {'advisor'})
    with db(request) as s:
        return dict(bays=[dict(id=r.id, name=r.name) for r in s.scalars(select(Bay))],
                    mechanics=[dict(id=r.id, name=r.name) for r in s.scalars(select(User).where(User.role == 'mechanic'))])


@router.post('/api/bookings/{booking_id}/order', status_code=201)
def make_order(booking_id: int, body: AssignIn, request: Request):
    mutation_origin(request)
    require_user(request, {'advisor'})
    with db(request) as s:
        booking = s.get(Booking, booking_id)
        if not booking:
            raise HTTPException(404, 'Заявка не найдена')
        link = s.get(BookingOrder, booking_id)
        if link:
            return dict(order_id=link.order_id)
        mechanic = s.get(User, body.mechanic_id)
        if not s.get(Bay, body.bay_id) or not mechanic or mechanic.role != 'mechanic':
            raise HTTPException(422, 'Укажите существующий пост и механика')
        if body.bay_id != booking.bay_id:
            raise HTTPException(409, 'Для заявки уже зарезервирован другой пост')
        order = Order(car_id=booking.car_id, mechanic_id=body.mechanic_id, bay_id=body.bay_id,
                      status='Принят', complaint=booking.complaint, created_at=datetime.now(MOSCOW))
        s.add(order)
        s.flush()
        s.add(BookingOrder(booking_id=booking_id, order_id=order.id))
        s.add(StatusEvent(order_id=order.id, status='Принят', at=datetime.now(MOSCOW)))
        s.add(OrderDateEvent(order_id=order.id, planned_day=booking.day, at=datetime.now(MOSCOW).isoformat()))
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            link = s.get(BookingOrder, booking_id)
            if not link:
                raise HTTPException(409, 'Не удалось создать наряд')
            return dict(order_id=link.order_id)
        return dict(order_id=order.id)


@router.get('/api/orders')
def orders(request: Request):
    user = require_user(request)
    with db(request) as s:
        q = select(Order)
        if user['role'] == 'client':
            q = q.join(Car, Order.car_id == Car.id).where(Car.owner_id == user['id'])
        elif user['role'] == 'mechanic':
            q = q.where(Order.mechanic_id == user['id'])
        return [dict(id=r.id, car_id=r.car_id, status=r.status, complaint=r.complaint)
                for r in s.scalars(q.order_by(Order.id.desc()))]


@router.get('/api/orders/{order_id}')
def order_detail(order_id: int, request: Request):
    user = require_user(request)
    with db(request) as s:
        r = user_order(s, order_id, user)
        result = dict(id=r.id, car_id=r.car_id, status=r.status, complaint=r.complaint)
        planned = s.scalar(select(OrderDateEvent).where(OrderDateEvent.order_id == order_id).order_by(OrderDateEvent.id.desc()))
        result['planned_day'] = planned.planned_day if planned else None
        if user['role'] == 'advisor':
            result.update(bay_id=r.bay_id, mechanic_id=r.mechanic_id)
        return result


@router.get('/api/orders/{order_id}/history')
def history(order_id: int, request: Request):
    user = require_user(request)
    with db(request) as s:
        user_order(s, order_id, user)
        return [dict(status=r.status, at=r.at.isoformat()) for r in
                s.scalars(select(StatusEvent).where(StatusEvent.order_id == order_id).order_by(StatusEvent.id))]


@router.get('/api/status-model')
def status_model(request: Request):
    require_user(request, {'advisor', 'mechanic'})
    return TRANSITIONS


@router.post('/api/orders/{order_id}/status')
def change_status(order_id: int, body: TransitionIn, request: Request):
    mutation_origin(request)
    user = require_user(request, {'advisor', 'mechanic'})
    with db(request) as s:
        order = user_order(s, order_id, user)
        old = order.status
        if body.status not in TRANSITIONS.get(old, []):
            raise HTTPException(409, 'Недопустимый переход статуса')
        if user['role'] == 'mechanic' and body.status == 'Выдан':
            raise HTTPException(403, 'Выдачу автомобиля подтверждает приёмщик')
        if body.status in {'Выполняется', 'Готов', 'Выдан'}:
            pending = s.scalar(select(func.count()).select_from(EstimateItem).where(
                EstimateItem.order_id == order_id, EstimateItem.decision != 'approved'))
            if pending:
                raise HTTPException(409, 'Есть несогласованные позиции сметы')
        changed = s.execute(update(Order).where(Order.id == order_id, Order.status == old).values(status=body.status))
        if changed.rowcount != 1:
            raise HTTPException(409, 'Наряд изменён другим пользователем. Обновите данные.')
        s.add(StatusEvent(order_id=order_id, status=body.status, at=datetime.now(MOSCOW)))
        s.commit()
        return dict(id=order_id, status=body.status)


@router.post('/api/orders/{order_id}/planned-date')
def planned_date(order_id: int, body: PlannedDateIn, request: Request):
    mutation_origin(request)
    user = require_user(request, {'advisor'})
    if body.day < datetime.now(MOSCOW).date():
        raise HTTPException(422, 'Плановая дата не может быть в прошлом')
    with db(request) as s:
        order = user_order(s, order_id, user)
        if order.status == 'Выдан':
            raise HTTPException(409, 'Нельзя переносить завершённый наряд')
        s.add(OrderDateEvent(order_id=order_id, planned_day=str(body.day), at=datetime.now(MOSCOW).isoformat()))
        s.commit()
        return dict(id=order_id, planned_day=str(body.day))


@router.get('/api/orders/{order_id}/date-history')
def date_history(order_id: int, request: Request):
    user = require_user(request)
    with db(request) as s:
        user_order(s, order_id, user)
        return [dict(planned_day=r.planned_day, at=r.at) for r in s.scalars(
            select(OrderDateEvent).where(OrderDateEvent.order_id == order_id).order_by(OrderDateEvent.id))]
