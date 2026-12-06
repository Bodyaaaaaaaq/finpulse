"""Гра «Пошук предметів на карті» (ТЗ 4.3, 5.2, 5.4, задача BE-6). Обидві адреси вимагають входу."""
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select, update

from app.dependencies import DbSession
from app.middleware.auth import CurrentUser
from app.models.game_item import GameItem, GameItemStatus
from app.models.user import User
from app.schemas.game import CollectRequest, CollectResult, GameItemOut
from app.utils.distance import haversine_m

router = APIRouter(prefix="/game", tags=["game"])

COLLECT_RADIUS_M = 50  # ТЗ 4.3: предмет можна зібрати з відстані до 50 метрів
MAX_ITEMS = 500  # захист від запиту "весь світ" одним bbox


@router.get("/items", response_model=list[GameItemOut])
def items_in_area(
    user: CurrentUser,
    db: DbSession,
    min_lat: Annotated[float, Query(alias="minLat", ge=-90, le=90)],
    min_lng: Annotated[float, Query(alias="minLng", ge=-180, le=180)],
    max_lat: Annotated[float, Query(alias="maxLat", ge=-90, le=90)],
    max_lng: Annotated[float, Query(alias="maxLng", ge=-180, le=180)],
):
    """Активні предмети у видимій області карти (bounding box, ТЗ 5.4)."""
    if min_lat > max_lat or min_lng > max_lng:
        raise HTTPException(status_code=400, detail="Неправильна область карти: min має бути не більше за max")

    rows = db.scalars(
        select(GameItem)
        .where(
            GameItem.status == GameItemStatus.ACTIVE,
            GameItem.latitude.between(min_lat, max_lat),
            GameItem.longitude.between(min_lng, max_lng),
        )
        .order_by(GameItem.created_at, GameItem.id)
        .limit(MAX_ITEMS)
    )
    return [
        GameItemOut(
            id=row.id, latitude=row.latitude, longitude=row.longitude, points=row.points, status=row.status.value
        )
        for row in rows
    ]


@router.post("/items/{item_id}/collect", response_model=CollectResult)
def collect_item(item_id: uuid.UUID, data: CollectRequest, user: CurrentUser, db: DbSession):
    item = db.get(GameItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Предмет не знайдено")
    if item.status != GameItemStatus.ACTIVE:
        raise HTTPException(status_code=409, detail="Предмет уже зібрано")

    distance = haversine_m(data.lat, data.lng, float(item.latitude), float(item.longitude))
    if distance > COLLECT_RADIUS_M:
        raise HTTPException(
            status_code=400,
            detail=f"Предмет задалеко: {round(distance)} м, підійдіть ближче ніж на {COLLECT_RADIUS_M} м",
        )

    # ТЗ 4.3: усе однією транзакцією. Умова status = ACTIVE в самому UPDATE захищає від
    # одночасного збору: якщо інший гравець встиг першим, змінено 0 рядків -> 409.
    collected = db.execute(
        update(GameItem)
        .where(GameItem.id == item_id, GameItem.status == GameItemStatus.ACTIVE)
        .values(status=GameItemStatus.COLLECTED, collected_by_user_id=user.id, collected_at=datetime.now(UTC))
    )
    if collected.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Предмет уже зібрано")

    db.execute(update(User).where(User.id == user.id).values(points=User.points + item.points))
    db.commit()

    total = db.scalar(select(User.points).where(User.id == user.id))
    return CollectResult(points_earned=item.points, total_points=total)
