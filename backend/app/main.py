import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session
from .models import Base, User, Bay, Car, Service, Order, Defect, EstimateItem, Message, StatusEvent, seed, STATUSES
from .sprint1 import router, require_user

class Health(BaseModel):
    status: str
    database: str
    phase: str


class Counts(BaseModel):
    clients: int
    cars: int
    bays: int
    orders: int
    roles: list[str]
    statuses: dict[str, int]


def create_app(database_url=None, demo_seed=None):
    url = database_url or os.getenv('DATABASE_URL', 'sqlite:///./demo.db')
    engine = create_engine(url, connect_args={'check_same_thread': False}
                           if url.startswith('sqlite') else {})
    if url.startswith('sqlite'):
        from sqlalchemy import event
        @event.listens_for(engine, 'connect')
        def foreign_keys(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')
    should_seed = demo_seed if demo_seed is not None else os.getenv('DEMO_SEED', '1') == '1'

    @asynccontextmanager
    async def lifespan(app):
        Base.metadata.create_all(engine)
        if should_seed:
            seed(engine)
        yield
        engine.dispose()

    app = FastAPI(title='АвтоСервис-Онлайн. Итерация 1', version='0.2.0', lifespan=lifespan,
                  description='Учебный прототип С1. Код входа показывается в интерфейсе, без SMS.')
    app.state.engine = engine
    app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173', 'http://127.0.0.1:5173'],
                       allow_methods=['GET', 'POST'], allow_headers=['*'], allow_credentials=True)

    @app.get('/health', response_model=Health)
    def health():
        with engine.connect() as c:
            c.execute(text('SELECT 1'))
        return Health(status='ok', database=engine.dialect.name, phase='С1. Онлайн-запись и API заказ-наряда')

    @app.get('/api/demo/summary', response_model=Counts)
    def summary(request: Request):
        require_user(request, roles={'advisor'})
        with Session(engine) as s:
            count = lambda model: s.scalar(select(func.count()).select_from(model))
            return Counts(clients=s.scalar(select(func.count()).select_from(User).where(User.role == 'client')),
                          cars=count(Car), bays=count(Bay), orders=count(Order),
                          roles=list(s.scalars(select(User.role).distinct())),
                          statuses=dict(s.execute(select(Order.status, func.count()).group_by(Order.status)).all()))

    @app.get('/api/demo/services')
    def services():
        with Session(engine) as s:
            return [dict(id=r.id, name=r.name, price_from=float(r.price_from))
                    for r in s.scalars(select(Service).order_by(Service.id))]

    @app.get('/api/demo/orders')
    def orders(request: Request):
        require_user(request, roles={'advisor'})
        with Session(engine) as s:
            return [dict(id=r.id, car_id=r.car_id, mechanic_id=r.mechanic_id,
                         bay_id=r.bay_id, status=r.status, complaint=r.complaint)
                    for r in s.scalars(select(Order).order_by(Order.id))]
    app.include_router(router)
    return app


app = create_app()
