"""Предмети на сцені гри «Знайди предмети» і прогрес гравців (GD-8)."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, Uuid, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SceneItem(Base):
    """Прихований предмет. x, y — центр, w, h — розмір рамки; усе в частках картинки (0..1)."""

    __tablename__ = "scene_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    scene: Mapped[str] = mapped_column(String(50), index=True, default="world", server_default="world")
    category: Mapped[str] = mapped_column(String(30), index=True)
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    w: Mapped[float] = mapped_column(Float)
    h: Mapped[float] = mapped_column(Float)
    points: Mapped[int] = mapped_column(Integer)
    # True - предмет додано вручну (адмін-панель): його немає на готовій картинці, тому клієнт малює значок поверх неї
    overlay: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class SceneFind(Base):
    """Гравець знайшов предмет. Кожен гравець знаходить кожен предмет один раз."""

    __tablename__ = "scene_finds"
    __table_args__ = (UniqueConstraint("user_id", "item_id", name="uq_scene_finds_user_item"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("scene_items.id", ondelete="CASCADE"))
    found_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
