"""Схеми для /shop (ТЗ 5.2, задача BE-7)."""
import uuid
from datetime import datetime

from app.schemas.rates import CamelModel


class RewardOut(CamelModel):
    id: uuid.UUID
    title: str
    description: str
    image_url: str | None
    cost_points: int
    stock: int  # 0 = немає в наявності


class ExchangeResult(CamelModel):
    user_reward_id: uuid.UUID
    total_points: int  # баланс після обміну - щоб фронтенд одразу оновив лічильник


class UserRewardOut(CamelModel):
    id: uuid.UUID
    reward_id: uuid.UUID
    title: str
    image_url: str | None
    cost_points: int
    status: str  # REQUESTED / ISSUED
    created_at: datetime
