"""Local phase-4 environment. Product stories are implemented in later iterations."""
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import (DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint,
                        create_engine, func, select, text)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    phone: Mapped[str] = mapped_column(String(20), unique=True)
    role: Mapped[str] = mapped_column(String(20))


class Bay(Base):
    __tablename__ = 'bays'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)


class Car(Base):
    __tablename__ = 'cars'
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    vin: Mapped[str] = mapped_column(String(17), unique=True)
    model: Mapped[str] = mapped_column(String(100))


class Service(Base):
    __tablename__ = 'services'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    price_from: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class Order(Base):
    __tablename__ = 'orders'
    id: Mapped[int] = mapped_column(primary_key=True)
    car_id: Mapped[int] = mapped_column(ForeignKey('cars.id'))
    mechanic_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    bay_id: Mapped[int] = mapped_column(ForeignKey('bays.id'))
    status: Mapped[str] = mapped_column(String(40))
    complaint: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Defect(Base):
    __tablename__ = 'defects'
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id'))
    description: Mapped[str] = mapped_column(String(500))
    photo_stub: Mapped[str] = mapped_column(String(200))


class EstimateItem(Base):
    __tablename__ = 'estimate_items'
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id'))
    defect_id: Mapped[int] = mapped_column(ForeignKey('defects.id'))
    name: Mapped[str] = mapped_column(String(200))
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    decision: Mapped[str] = mapped_column(String(20))


class Message(Base):
    __tablename__ = 'messages'
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id'))
    author_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    body: Mapped[str] = mapped_column(String(2000))


class StatusEvent(Base):
    __tablename__ = 'status_events'
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id'))
    status: Mapped[str] = mapped_column(String(40))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


STATUSES = ['Принят', 'В работе', 'Ожидает согласования', 'Выполняется',
            'Готов', 'Выдан', 'Ожидает деталь']


def seed(engine):
    """Deterministic synthetic seed, idempotent. Refuses a non-demo database."""
    with Session(engine) as s:
        count = s.scalar(select(func.count()).select_from(User))
        if count:
            if s.get(User, 1).phone != '+70000000001':
                raise RuntimeError('Database is not an empty or initialized demo database')
            return
        s.add_all([User(id=i, name=f'Демо-клиент {i:02}', phone=f'+7000000{i:04}',
                        role='client') for i in range(1, 11)])
        s.add_all([User(id=11, name='Демо-приёмщик', phone='+70000000011', role='advisor'),
                   User(id=12, name='Демо-механик 1', phone='+70000000012', role='mechanic'),
                   User(id=13, name='Демо-механик 2', phone='+70000000013', role='mechanic')])
        s.add_all([Bay(id=i, name=f'Пост {i}') for i in range(1, 7)])
        s.flush()
        models = ['Lada Vesta', 'Kia Rio', 'Hyundai Solaris', 'Renault Logan', 'Skoda Octavia']
        s.add_all([Car(id=i, owner_id=i, vin=f'DEMO000000000{i:04}', model=models[(i-1) % 5])
                   for i in range(1, 11)])
        s.add_all([Service(id=1, name='Диагностика подвески', price_from=Decimal('1500')),
                   Service(id=2, name='Плановое ТО', price_from=Decimal('3500')),
                   Service(id=3, name='Диагностика двигателя', price_from=Decimal('2000'))])
        s.flush()
        for i in range(1, 21):
            status = STATUSES[(i-1) % len(STATUSES)]
            at = datetime(2026, 10, 20, 9, tzinfo=timezone.utc) + timedelta(hours=i)
            s.add(Order(id=i, car_id=(i-1) % 10 + 1, mechanic_id=12 + i % 2,
                        bay_id=(i-1) % 6 + 1, status=status,
                        complaint='Проверить подвеску. Демонстрационный заказ.', created_at=at))
            s.flush()
            s.add(Defect(id=i, order_id=i, description='Люфт шаровой опоры. Демо.',
                         photo_stub='stubs/defect.svg'))
            s.flush()
            s.add(EstimateItem(id=i, order_id=i, defect_id=i, name='Замена шаровой опоры',
                               price=Decimal('4200'), decision='pending' if status ==
                               'Ожидает согласования' else 'approved'))
            s.add(Message(order_id=i, author_id=11, body='Фото и смета подготовлены для демонстрации.'))
            s.add(StatusEvent(order_id=i, status=status, at=at))
        s.commit()


