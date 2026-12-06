"""Конвертер (FE-7, сервер — BE-5): список активів для вибору й розрахунок через POST /converter.

Три типи активів, як на сервері (AssetType): валюта, криптовалюта, метал. Метали рахуються в грамах.
Адреса /converter вимагає входу: токен додає ApiClient.
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Optional

from services.api_client import ApiClient, api as default_api
from services.rates_service import fetch_crypto, fetch_currency, fetch_metals, parse_time

CURRENCY = "CURRENCY"
CRYPTO = "CRYPTO"
METAL = "METAL"

# (значення fromType/toType для сервера, підпис у списку типів)
ASSET_TYPES: list[tuple[str, str]] = [
    (CURRENCY, "Валюта"),
    (CRYPTO, "Криптовалюта"),
    (METAL, "Метал"),
]

CRYPTO_LIMIT = 100                      # максимум, який віддає сервер (BE-4)
MAX_AMOUNT = Decimal("1000000000000")   # ліміт сервера: amount ≤ 1e12
MAX_DECIMALS = 10                       # ліміт сервера: decimal_places=10
DECIMALS = {CURRENCY: 2, CRYPTO: 8, METAL: 4}   # скільки знаків у результаті (так само округлює сервер)


@dataclass(frozen=True)
class AssetOption:
    code: str   # USD, BTC, GOLD — значення fromCode/toCode для сервера
    name: str   # Долар США, Bitcoin, Золото

    @property
    def label(self) -> str:
        return f"{self.code} · {self.name}" if self.name and self.name != self.code else self.code


@dataclass(frozen=True)
class ConversionResult:
    amount_to: float
    rate: float                         # скільки одиниць «to» дає 1 одиниця «from»
    updated_at: Optional[datetime]      # «дані станом на»; None, якщо UAH → UAH


@dataclass(frozen=True)
class HistoryItem:
    id: str
    from_type: str
    from_code: str
    to_type: str
    to_code: str
    amount_from: float
    amount_to: float
    created_at: Optional[datetime]


UAH = AssetOption("UAH", "Українська гривня")
HISTORY_LIMIT = 10      # скільки останніх конвертацій показуємо (сервер віддає до 100, за замовчуванням 20)


async def fetch_options(asset_type: str, client: ApiClient = default_api) -> list[AssetOption]:
    """Що можна обрати для типу: валюти (+ гривня, якої немає в курсах НБУ), монети, метали."""
    if asset_type == CURRENCY:
        rows = await fetch_currency(client)
        return [UAH] + [AssetOption(r.code, r.name) for r in rows if r.code != UAH.code]
    if asset_type == CRYPTO:
        rows = await fetch_crypto(limit=CRYPTO_LIMIT, client=client)
        return [AssetOption(r.code, r.name) for r in rows]
    if asset_type == METAL:
        # Сервер чекає код металу великими літерами (GOLD), а rates_service нормалізує до нижнього регістру
        return [AssetOption(r.code.upper(), r.name) for r in await fetch_metals(client)]
    raise ValueError(f"Невідомий тип активу: {asset_type}")


async def convert(from_type: str, from_code: str, to_type: str, to_code: str, amount: Decimal,
                  client: ApiClient = default_api) -> ConversionResult:
    data = await client.post("/converter", json={
        "fromType": from_type, "fromCode": from_code,
        "toType": to_type, "toCode": to_code,
        # Рядком, а не float: дрібні суми не повинні губити знаки по дорозі
        "amount": format(amount, "f"),
    })
    return ConversionResult(float(data["amountTo"]), float(data["rate"]), parse_time(data.get("updatedAt")))


async def fetch_history(limit: int = HISTORY_LIMIT, client: ApiClient = default_api) -> list[HistoryItem]:
    """Останні конвертації користувача, найновіші першими (GET /converter/history)."""
    rows = await client.get("/converter/history", params={"limit": limit})
    return [HistoryItem(str(r["id"]), r["fromType"], r["fromCode"], r["toType"], r["toCode"],
                        float(r["amountFrom"]), float(r["amountTo"]), parse_time(r.get("createdAt")))
            for r in rows]


# ---------- введення й відображення ----------
class AmountError(ValueError):
    """Що не так із сумою (текст для користувача). Порожній текст — поле просто порожнє."""


def parse_amount(text: Optional[str]) -> Decimal:
    """'1 234,5' -> Decimal('1234.5'). Порожньо / не число / ≤ 0 / завелике — AmountError."""
    cleaned = (text or "").replace(" ", "").replace(" ", "").replace(",", ".")
    if not cleaned:
        raise AmountError("")
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise AmountError("Введіть суму цифрами") from None
    if not value.is_finite():
        raise AmountError("Введіть суму цифрами")
    if value <= 0:
        raise AmountError("Сума має бути більшою за нуль")
    if value > MAX_AMOUNT:
        raise AmountError("Занадто велика сума")
    if -value.as_tuple().exponent > MAX_DECIMALS:
        raise AmountError(f"Не більше {MAX_DECIMALS} знаків після коми")
    return value


def _group(number: float, decimals: int, trim: bool) -> str:
    text = f"{number:,.{decimals}f}"
    if trim and "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(",", " ").replace(".", ",")


def unit_label(asset_type: str, option: Optional[AssetOption]) -> str:
    """'UAH', 'BTC', 'г (Золото)': що стоїть після числа."""
    if option is None:
        return ""
    return f"г ({option.name})" if asset_type == METAL else option.code


def format_amount(value: float, asset_type: str) -> str:
    """1 234,56 (валюта, завжди 2 знаки); 0,00123456 (крипта) і 3,5 (метал) — без зайвих нулів."""
    return _group(value, DECIMALS.get(asset_type, 2), trim=asset_type != CURRENCY)


def format_with_unit(value: float, asset_type: str, option: Optional[AssetOption]) -> str:
    return f"{format_amount(value, asset_type)} {unit_label(asset_type, option)}".strip()


def format_rate(rate: float, from_type: str, from_option: Optional[AssetOption],
                to_type: str, to_option: Optional[AssetOption]) -> str:
    """'1 USD = 41,2345 UAH'. Курс точніший за результат: дрібна монета не округлюється до нуля."""
    decimals = 8 if rate < 0.01 else 2 if rate >= 1000 else 4
    return (f"1 {unit_label(from_type, from_option)} = "
            f"{_group(rate, decimals, trim=True)} {unit_label(to_type, to_option)}").strip()


def format_history_line(item: HistoryItem, options: Optional[dict[str, list[AssetOption]]] = None) -> str:
    """'100 USD → 4 123,45 UAH'; назву металу беремо зі списку, якщо він завантажений, інакше лишається код."""
    def unit(asset_type: str, code: str) -> str:
        found = next((o for o in (options or {}).get(asset_type, []) if o.code == code), None)
        return unit_label(asset_type, found or AssetOption(code, code))

    return (f"{format_amount(item.amount_from, item.from_type)} {unit(item.from_type, item.from_code)} → "
            f"{format_amount(item.amount_to, item.to_type)} {unit(item.to_type, item.to_code)}")


def format_history_time(moment: Optional[datetime]) -> str:
    """'06.12 22:50' у місцевому часі комп'ютера, де запущено клієнт."""
    if moment is None:
        return ""
    if moment.tzinfo is not None:
        moment = moment.astimezone()
    return moment.strftime("%d.%m %H:%M")
