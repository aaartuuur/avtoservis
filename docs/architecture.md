# Архитектура окружения С0

Выбранный стек из базового плана сохранён: FastAPI, PostgreSQL, React и TypeScript, Docker Compose. Capacitor добавляется в итерации мобильного приложения. Каркас не закрывает пользовательские истории и не меняет согласованный объём проекта.

```mermaid
flowchart LR
    Browser[React + TypeScript] --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> Contract[OpenAPI]
    Seed[Синтетический набор данных] --> DB
```

В Docker используется PostgreSQL. Для локальной проверки без Docker можно запустить API с SQLite. Проверка на SQLite не доказывает работу PostgreSQL или контейнеров.

## Начальная модель данных

```mermaid
erDiagram
    USERS ||--o{ CARS : owns
    CARS ||--o{ ORDERS : has
    USERS ||--o{ ORDERS : mechanic
    BAYS ||--o{ ORDERS : assigned
    ORDERS ||--o{ DEFECTS : contains
    DEFECTS ||--o{ ESTIMATE_ITEMS : explains
    ORDERS ||--o{ ESTIMATE_ITEMS : priced
    ORDERS ||--o{ MESSAGES : discussion
    USERS ||--o{ MESSAGES : author
    ORDERS ||--o{ STATUS_EVENTS : history
```

Справочник услуг `services` содержит цены «от». Свободные слоты, заявки на запись, сессии авторизации, правила переходов и согласования будут спроектированы при выполнении С1–С3. Текущая схема является начальной основой, а не окончательной ER-моделью продукта.

## Реализованные маршруты

* `GET /health` проверяет соединение с БД.
* `GET /api/demo/summary` возвращает количество демонстрационных объектов.
* `GET /api/demo/services` читает справочник услуг.
* `GET /api/demo/orders` читает синтетические наряды для проверки окружения.

Все маршруты читают только демонстрационный набор. Разграничение доступа и вход по коду относятся к С1 и пока не реализованы. Контейнеры публикуют порты только на localhost. Для публичного стенда сначала реализуются авторизация и правила доступа.

OpenAPI генерируется из действующего приложения и проверяется в CI. Это контракт окружения. Контракт продуктовых историй нужно расширять вместе с реализацией. Для будущих экранов до готовности API используются отдельные согласованные mock-данные.

## Источники технических решений

* FastAPI, SQL databases: https://fastapi.tiangolo.com/tutorial/sql-databases/
* Docker Compose: https://docs.docker.com/compose/gettingstarted/

Состав продукта, роли, идентификаторы ИСР и итерации взяты из документов команды «АвтоСервис-Онлайн».
