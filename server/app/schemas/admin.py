"""Схеми для адмін-панелі /admin (GD-6): призи, заявки, предмети гри «Знайди предмети»."""
import uuid
from datetime import datetime

from pydantic import Field, field_validator, model_validator

from app.schemas.rates import CamelModel
from app.services.scene import CATEGORIES


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        raise ValueError("Поле не може бути порожнім")
    return value


class RewardCreate(CamelModel):
    title: str = Field(max_length=200)
    description: str = Field(default="", max_length=1000)
    image_url: str | None = Field(default=None, max_length=500)
    cost_points: int = Field(gt=0, le=1_000_000)
    stock: int = Field(ge=0, le=100_000)

    _title = field_validator("title")(_clean_text)


class RewardUpdate(CamelModel):
    """Можна передати лише ті поля, які змінюються."""

    title: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    image_url: str | None = Field(default=None, max_length=500)
    cost_points: int | None = Field(default=None, gt=0, le=1_000_000)
    stock: int | None = Field(default=None, ge=0, le=100_000)

    _title = field_validator("title")(_clean_text)

    @model_validator(mode="after")
    def _something_to_change(self):
        if not self.model_fields_set:
            raise ValueError("Немає даних для зміни")
        return self


class SceneItemCreate(CamelModel):
    """Предмет гри «Знайди предмети»: центр у частках картинки 0..1; бали за замовчуванням — за категорією."""

    category: str
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    points: int | None = Field(default=None, ge=1, le=1000)

    @field_validator("category")
    @classmethod
    def _known_category(cls, value: str) -> str:
        if value not in CATEGORIES:
            raise ValueError("Невідома категорія предмета")
        return value


class AdminSceneItemOut(CamelModel):
    id: uuid.UUID
    category: str
    label: str
    x: float
    y: float
    w: float
    h: float
    points: int
    found_count: int


class AdminUserRewardOut(CamelModel):
    id: uuid.UUID
    status: str
    created_at: datetime
    reward_id: uuid.UUID
    reward_title: str
    cost_points: int
    user_id: uuid.UUID
    user_name: str
    user_email: str
