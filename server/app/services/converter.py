"""Розрахунок конвертації (ТЗ 4.2, задача BE-5).

    amountTo = amountFrom × rate(from → UAH) / rate(to → UAH)

Курс до гривні:
- валюта: офіційний курс НБУ з currency_rates (UAH = 1);
- криптовалюта: price_usd × курс USD→UAH;
- метал: ціна за грам у USD × курс USD→UAH (кількість металу - у грамах).
Якщо потрібного курсу ще немає в базі - RateUnavailable (роутер віддає 503).
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.conversion_history import AssetType
from app.models.crypto_rate import CryptoRate
from app.models.currency_rate import CurrencyRate
from app.models.metal_rate import MetalRate, MetalType

# Скільки знаків після коми показувати в результаті залежно від того, у що конвертуємо
DECIMALS = {AssetType.CURRENCY: 2, AssetType.CRYPTO: 8, AssetType.METAL: 4}


class RateUnavailable(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.message = f"Курс {code} поки недоступний"


@dataclass
class UahRate:
    value: Decimal  # скільки гривень коштує 1 одиниця (1 USD, 1 BTC, 1 грам золота)
    updated_at: datetime | None  # None для гривні


@dataclass
class Conversion:
    amount_to: Decimal
    rate: Decimal  # скільки одиниць "to" дає 1 одиниця "from"
    updated_at: datetime | None  # найстаріше оновлення серед використаних курсів


def _usd_to_uah(db: Session) -> UahRate:
    usd = db.scalar(select(CurrencyRate).where(CurrencyRate.code == "USD"))
    if usd is None:
        raise RateUnavailable("USD")
    return UahRate(usd.rate, usd.updated_at)


def rate_to_uah(db: Session, asset_type: AssetType, code: str) -> UahRate:
    if asset_type == AssetType.CURRENCY:
        if code == "UAH":
            return UahRate(Decimal(1), None)
        row = db.scalar(select(CurrencyRate).where(CurrencyRate.code == code))
        if row is None:
            raise RateUnavailable(code)
        return UahRate(row.rate, row.updated_at)

    if asset_type == AssetType.CRYPTO:
        # Символ може повторюватися у різних монет - беремо найбільшу за капіталізацією
        row = db.scalar(
            select(CryptoRate)
            .where(CryptoRate.symbol == code)
            .order_by(CryptoRate.rank.is_(None), CryptoRate.rank)
            .limit(1)
        )
        if row is None:
            raise RateUnavailable(code)
        usd = _usd_to_uah(db)
        return UahRate(row.price_usd * usd.value, min(row.updated_at, usd.updated_at))

    # AssetType.METAL
    try:
        metal = MetalType(code)
    except ValueError:
        raise RateUnavailable(code) from None
    row = db.scalar(select(MetalRate).where(MetalRate.metal == metal))
    if row is None:
        raise RateUnavailable(code)
    usd = _usd_to_uah(db)
    return UahRate(row.price_per_gram_usd * usd.value, min(row.updated_at, usd.updated_at))


def convert(
    db: Session, from_type: AssetType, from_code: str, to_type: AssetType, to_code: str, amount: Decimal
) -> Conversion:
    source = rate_to_uah(db, from_type, from_code)
    target = rate_to_uah(db, to_type, to_code)

    rate = source.value / target.value
    places = Decimal(1).scaleb(-DECIMALS[to_type])  # 2 знаки -> Decimal("0.01")
    amount_to = (amount * rate).quantize(places, rounding=ROUND_HALF_UP)

    dates = [d for d in (source.updated_at, target.updated_at) if d is not None]
    return Conversion(amount_to=amount_to, rate=rate, updated_at=min(dates) if dates else None)
