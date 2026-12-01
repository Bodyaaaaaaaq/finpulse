"""Тести BE-5: конвертер і історія (ТЗ 4.2, 5.2)."""
import time
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models.crypto_rate import CryptoRate
from app.models.currency_rate import CurrencyRate
from app.models.metal_rate import MetalRate, MetalType

OLDER = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
NEWER = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


def logged_in_client(email: str = "ivan@gmail.com") -> TestClient:
    client = TestClient(app)
    response = client.post("/api/auth/register", json={"email": email, "name": "Іван", "password": "password123"})
    assert response.status_code == 201
    return client


@pytest.fixture
def client():
    return logged_in_client()


@pytest.fixture
def rates():
    """1 USD = 40 UAH, 1 EUR = 44 UAH, 1 BTC = 50 000 USD, 1 г золота = 100 USD."""
    with SessionLocal() as db:
        db.add_all([
            CurrencyRate(code="USD", name="Долар США", rate=Decimal("40"), updated_at=NEWER),
            CurrencyRate(code="EUR", name="Євро", rate=Decimal("44"), updated_at=OLDER),
            CryptoRate(coin_id="bitcoin", symbol="BTC", name="Bitcoin", rank=1, price_usd=Decimal("50000"),
                       updated_at=NEWER),
            MetalRate(metal=MetalType.GOLD, price_per_gram_usd=Decimal("100"), updated_at=NEWER),
        ])
        db.commit()


def convert(client, from_type, from_code, to_type, to_code, amount):
    return client.post("/api/converter", json={
        "fromType": from_type, "fromCode": from_code, "toType": to_type, "toCode": to_code, "amount": amount,
    })


# --- Розрахунок (ТЗ 4.2) ---

@pytest.mark.parametrize(("from_type", "from_code", "to_type", "to_code", "amount", "expected"), [
    ("CURRENCY", "USD", "CURRENCY", "UAH", 10, 400.0),           # 10 × 40
    ("CURRENCY", "UAH", "CURRENCY", "USD", 1000, 25.0),          # 1000 / 40
    ("CURRENCY", "EUR", "CURRENCY", "USD", 100, 110.0),          # 100 × 44 / 40
    ("CRYPTO", "BTC", "CURRENCY", "UAH", 0.5, 1000000.0),        # 0.5 × 50 000 × 40
    ("CURRENCY", "UAH", "CRYPTO", "BTC", 1000, 0.0005),          # 1000 / 2 000 000, 8 знаків
    ("METAL", "GOLD", "CURRENCY", "USD", 10, 1000.0),            # 10 г × 100
    ("CRYPTO", "BTC", "METAL", "GOLD", 1, 500.0),                # 50 000 / 100 г
    ("CURRENCY", "usd", "CURRENCY", "uah", 1, 40.0),             # регістр коду не важливий
])
def test_conversion(client, rates, from_type, from_code, to_type, to_code, amount, expected):
    response = convert(client, from_type, from_code, to_type, to_code, amount)
    assert response.status_code == 200
    assert response.json()["amountTo"] == expected


def test_result_has_rate_and_oldest_update_time(client, rates):
    body = convert(client, "CURRENCY", "EUR", "CURRENCY", "USD", 1).json()
    assert body["rate"] == 1.1
    # Курс EUR старіший за USD. Порівнюємо момент часу, а не рядок:
    # PostgreSQL може повернути той самий час в іншому часовому поясі (11:00+02:00 = 09:00 UTC)
    updated_at = datetime.fromisoformat(body["updatedAt"])
    if updated_at.tzinfo is None:  # SQLite зберігає час без поясу (у UTC)
        updated_at = updated_at.replace(tzinfo=UTC)
    assert updated_at == OLDER


def test_rounding_to_two_decimals_for_currency(client, rates):
    assert convert(client, "CURRENCY", "UAH", "CURRENCY", "USD", 1).json()["amountTo"] == 0.03  # 0.025 -> 0.03


def test_uah_to_uah_has_no_update_time(client):
    body = convert(client, "CURRENCY", "UAH", "CURRENCY", "UAH", 5).json()
    assert body["amountTo"] == 5.0
    assert body["updatedAt"] is None


# --- Помилки ---

def test_missing_rate_returns_503(client, rates):
    response = convert(client, "CURRENCY", "GBP", "CURRENCY", "UAH", 1)
    assert response.status_code == 503
    assert response.json() == {"message": "Курс GBP поки недоступний"}


def test_crypto_without_usd_rate_returns_503(client):
    with SessionLocal() as db:
        db.add(CryptoRate(coin_id="bitcoin", symbol="BTC", name="Bitcoin", rank=1, price_usd=Decimal("1"),
                          updated_at=NEWER))
        db.commit()
    response = convert(client, "CRYPTO", "BTC", "CURRENCY", "UAH", 1)
    assert response.status_code == 503
    assert response.json() == {"message": "Курс USD поки недоступний"}


def test_unknown_metal_returns_503(client, rates):
    assert convert(client, "METAL", "COPPER", "CURRENCY", "UAH", 1).status_code == 503


@pytest.mark.parametrize(("amount", "message"), [
    (0, "Поле amount має бути більше за 0"),
    (-5, "Поле amount має бути більше за 0"),
    ("abc", "Поле amount має бути числом"),
])
def test_bad_amount_returns_400(client, rates, amount, message):
    response = convert(client, "CURRENCY", "USD", "CURRENCY", "UAH", amount)
    assert response.status_code == 400
    assert response.json() == {"message": message}


def test_unknown_type_returns_400(client, rates):
    response = convert(client, "STOCK", "AAPL", "CURRENCY", "UAH", 1)
    assert response.status_code == 400
    assert response.json()["message"].startswith("Неправильне значення fromType")


def test_converter_requires_login(rates):
    response = convert(TestClient(app), "CURRENCY", "USD", "CURRENCY", "UAH", 1)
    assert response.status_code == 401


# --- Історія ---

def test_history_saves_conversions_newest_first(client, rates):
    convert(client, "CURRENCY", "USD", "CURRENCY", "UAH", 10)
    time.sleep(0.05)  # годинник Windows у Python 3.12 "крокує" ~15 мс: без паузи обидва записи мають однаковий час
    convert(client, "CRYPTO", "BTC", "CURRENCY", "USD", 2)

    history = client.get("/api/converter/history").json()
    assert len(history) == 2
    newest = history[0]
    assert {k: newest[k] for k in ("fromType", "fromCode", "toType", "toCode", "amountFrom", "amountTo")} == {
        "fromType": "CRYPTO", "fromCode": "BTC", "toType": "CURRENCY", "toCode": "USD",
        "amountFrom": 2.0, "amountTo": 100000.0,
    }
    assert "id" in newest and "createdAt" in newest


def test_failed_conversion_is_not_saved(client, rates):
    convert(client, "CURRENCY", "GBP", "CURRENCY", "UAH", 1)
    assert client.get("/api/converter/history").json() == []


def test_history_shows_only_own_conversions(client, rates):
    convert(client, "CURRENCY", "USD", "CURRENCY", "UAH", 10)
    other = logged_in_client("petro@gmail.com")
    assert other.get("/api/converter/history").json() == []


def test_history_limit(client, rates):
    for amount in (1, 2, 3):
        convert(client, "CURRENCY", "USD", "CURRENCY", "UAH", amount)
    assert len(client.get("/api/converter/history?limit=2").json()) == 2


def test_history_requires_login():
    assert TestClient(app).get("/api/converter/history").status_code == 401
