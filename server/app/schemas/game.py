"""Схеми для /game (ТЗ 5.2, 5.3, задача BE-6)."""
import uuid

from pydantic import Field

from app.schemas.rates import CamelModel


class GameItemOut(CamelModel):
    id: uuid.UUID
    latitude: float
    longitude: float
    points: int
    status: str


class CollectRequest(CamelModel):
    """Де зараз гравець."""

    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class CollectResult(CamelModel):
    points_earned: int
    total_points: int
