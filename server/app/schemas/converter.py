"""Схеми для /converter (ТЗ 5.2, задача BE-5). У JSON - camelCase: fromType, amountTo..."""
import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import Field, field_validator

from app.models.conversion_history import AssetType
from app.schemas.rates import CamelModel


class ConvertRequest(CamelModel):
    from_type: AssetType
    from_code: str = Field(min_length=1, max_length=20)
    to_type: AssetType
    to_code: str = Field(min_length=1, max_length=20)
    amount: Decimal = Field(gt=0, le=Decimal("1000000000000"), decimal_places=10)

    @field_validator("from_code", "to_code")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.strip().upper()


class ConvertResult(CamelModel):
    amount_to: float
    rate: float  # скільки одиниць toCode дає 1 одиниця fromCode
    updated_at: datetime | None  # "дані станом на" (ТЗ 4.1); None, якщо конвертуємо UAH -> UAH


class ConversionOut(CamelModel):
    id: uuid.UUID
    from_type: AssetType
    from_code: str
    to_type: AssetType
    to_code: str
    amount_from: float
    amount_to: float
    created_at: datetime
