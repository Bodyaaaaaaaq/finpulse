"""Тести BE-8: загальні правила API, які мають виконуватися для всіх адрес (ТЗ 5.1, розділ 8).

Тут немає перевірок окремих функцій - лише "контракт" усього сервера:
- кожна приватна адреса без входу повертає 401 (ТЗ 8: "401 на приватних роутах");
- публічні адреси працюють без входу;
- будь-яка помилка має вигляд {"message": "..."}, а несподівана - не розкриває подробиць.
"""
import re
import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.middleware.errors import register_error_handlers
from app.models.crypto_rate import CryptoRate
from app.models.currency_rate import CurrencyRate

# Адреси, доступні без входу (ТЗ 5.1: реєстрація, вхід і публічні дані - курси й новини)
PUBLIC = {
    ("GET", "/api/health"),
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("GET", "/api/currency"),
    ("GET", "/api/crypto"),
    ("GET", "/api/metals"),
    ("GET", "/api/news"),
}


def all_api_routes() -> list[tuple[str, str]]:
    """Усі адреси сервера - зі схеми OpenAPI, з якої будується Swagger.

    Так надійніше, ніж перебирати app.routes: у нових версіях FastAPI підключені роутери
    зберігаються "згорнутими", а схема завжди містить повний список адрес.
    """
    paths = app.openapi()["paths"]
    return sorted((method.upper(), path) for path, operations in paths.items() for method in operations)


PRIVATE = [route for route in all_api_routes() if route not in PUBLIC]


def test_route_list_is_complete():
    """Якщо публічну адресу перейменували або видалили, список PUBLIC вище треба оновити."""
    assert PUBLIC <= set(all_api_routes())
    assert len(PRIVATE) >= 11  # /auth/me, профіль (3), конвертер (2), гра (2), магазин (3)


@pytest.mark.parametrize(("method", "path"), PRIVATE, ids=[f"{m} {p}" for m, p in PRIVATE])
def test_private_route_without_login_returns_401(method, path):
    url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)  # {item_id} -> будь-який uuid
    response = TestClient(app).request(method, url, json={})

    assert response.status_code == 401, f"{method} {path} доступна без входу"
    assert response.json() == {"message": "Потрібно увійти в акаунт"}


@pytest.mark.parametrize(("method", "path"), sorted(PUBLIC - {("POST", "/api/auth/register"),
                                                                 ("POST", "/api/auth/login")}))
def test_public_route_works_without_login(method, path):
    response = TestClient(app).request(method, path)
    assert response.status_code == 200


def test_private_route_with_fake_token_returns_401():
    client = TestClient(app)
    client.cookies.set("token", "not-a-real-token")
    assert client.get("/api/converter/history").status_code == 401


# --- Формат помилок (ТЗ 5.1) ---

def test_unexpected_error_hides_details():
    """Несподівана помилка в коді -> 500 і загальний текст, без подробиць і traceback."""
    broken = FastAPI()
    register_error_handlers(broken)

    @broken.get("/boom")
    def boom():
        raise RuntimeError("секретна деталь про базу даних")

    response = TestClient(broken, raise_server_exceptions=False).get("/boom")
    assert response.status_code == 500
    assert response.json() == {"message": "Внутрішня помилка сервера"}
    assert "секретна" not in response.text


def test_unknown_route_returns_message():
    response = TestClient(app).get("/api/nothing-here")
    assert response.status_code == 404
    assert set(response.json()) == {"message"}


# --- Конвертер: курс, якого ще немає в базі (ТЗ 4.2: 503) ---

@pytest.fixture
def client_with_usd():
    client = TestClient(app)
    client.post("/api/auth/register", json={"email": "ivan@gmail.com", "name": "Іван", "password": "password123"})
    with SessionLocal() as db:
        db.add(CurrencyRate(code="USD", name="Долар США", rate=Decimal("40"), updated_at=datetime.now(UTC)))
        db.add(CryptoRate(coin_id="bitcoin", symbol="BTC", name="Bitcoin", rank=1, price_usd=Decimal("50000"),
                          updated_at=datetime.now(UTC)))
        db.commit()
    return client


@pytest.mark.parametrize(("from_type", "code"), [("CRYPTO", "DOGE"), ("METAL", "GOLD")])
def test_converter_known_type_without_rate_returns_503(client_with_usd, from_type, code):
    response = client_with_usd.post("/api/converter", json={
        "fromType": from_type, "fromCode": code, "toType": "CURRENCY", "toCode": "UAH", "amount": 1,
    })
    assert response.status_code == 503
    assert response.json() == {"message": f"Курс {code} поки недоступний"}
