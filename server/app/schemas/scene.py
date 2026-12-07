"""Схеми для /game/scene (GD-8)."""
import uuid

from pydantic import Field

from app.schemas.rates import CamelModel


class FoundItemOut(CamelModel):
    id: uuid.UUID
    category: str
    x: float
    y: float
    w: float
    h: float
    points: int


class OverlayOut(CamelModel):
    """Предмет, доданий вручну: його немає на картинці сцени, тому клієнт малює значок сам (знайдений чи ні)."""

    id: uuid.UUID
    category: str
    x: float
    y: float
    w: float
    h: float


class CategoryOut(CamelModel):
    key: str
    label: str
    total: int
    found: int


class SceneOut(CamelModel):
    """Стан гри для гравця. Координати нечайдених предметів не віддаються, щоб їх не можна було підглянути."""

    scene: str
    total_items: int
    found_count: int
    completed: bool
    categories: list[CategoryOut]
    found: list[FoundItemOut]
    overlays: list[OverlayOut] = []


class ClickRequest(CamelModel):
    """Куди клацнув гравець: частка ширини й висоти картинки (0..1)."""

    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


class ClickResult(CamelModel):
    found: bool
    item: FoundItemOut | None = None
    points_earned: int = 0
    total_points: int | None = None
    found_count: int
    total_items: int
    completed: bool
