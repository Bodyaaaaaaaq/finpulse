"""Мінімальна адмін-панель (GD-6): призи, ручне розміщення предметів гри, видача заявок (ТЗ 4.4, 4.5).

Усі адреси - лише для адміністраторів: без входу 401, звичайний користувач 403.
"""
import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select, update

from app.dependencies import DbSession
from app.jobs.game_spawner import create_item
from app.middleware.auth import AdminUser
from app.models.reward import Reward
from app.models.user import User
from app.models.user_reward import UserReward, UserRewardStatus
from app.schemas.admin import AdminUserRewardOut, GameItemCreate, RewardCreate, RewardUpdate
from app.schemas.game import GameItemOut
from app.schemas.shop import RewardOut

router = APIRouter(prefix="/admin", tags=["admin"])


def _reward_out(reward: Reward) -> RewardOut:
    return RewardOut(id=reward.id, title=reward.title, description=reward.description, image_url=reward.image_url,
                     cost_points=reward.cost_points, stock=reward.stock)


# --- Призи ---

@router.post("/rewards", response_model=RewardOut, status_code=201)
def create_reward(data: RewardCreate, admin: AdminUser, db: DbSession):
    reward = Reward(title=data.title, description=data.description.strip(), image_url=data.image_url or None,
                    cost_points=data.cost_points, stock=data.stock)
    db.add(reward)
    db.commit()
    db.refresh(reward)
    return _reward_out(reward)


@router.patch("/rewards/{reward_id}", response_model=RewardOut)
def update_reward(reward_id: uuid.UUID, data: RewardUpdate, admin: AdminUser, db: DbSession):
    reward = db.get(Reward, reward_id)
    if reward is None:
        raise HTTPException(status_code=404, detail="Приз не знайдено")
    for field in data.model_fields_set:  # лише передані поля
        value = getattr(data, field)
        if field == "image_url":
            value = value or None
        elif field == "description":
            value = (value or "").strip()
        setattr(reward, field, value)
    db.commit()
    db.refresh(reward)
    return _reward_out(reward)


# --- Предмети гри (ТЗ 4.4: адмін може додати предмет вручну) ---

@router.post("/game/items", response_model=GameItemOut, status_code=201)
def place_game_item(data: GameItemCreate, admin: AdminUser, db: DbSession):
    item = create_item(data.latitude, data.longitude, data.points, db=db)  # та сама функція, що й у крона (GD-3)
    return GameItemOut(id=item.id, latitude=item.latitude, longitude=item.longitude, points=item.points,
                       status=item.status.value)


# --- Заявки на призи (ТЗ 4.5: адмін вручну переводить REQUESTED -> ISSUED) ---

@router.get("/user-rewards", response_model=list[AdminUserRewardOut])
def list_user_rewards(
    admin: AdminUser,
    db: DbSession,
    status: Annotated[UserRewardStatus | None, Query(description="REQUESTED / ISSUED; без параметра - усі")] = None,
):
    query = (
        select(UserReward, Reward, User)
        .join(Reward, Reward.id == UserReward.reward_id)
        .join(User, User.id == UserReward.user_id)
        .order_by(UserReward.created_at.desc(), UserReward.id)
    )
    if status is not None:
        query = query.where(UserReward.status == status)
    return [
        AdminUserRewardOut(
            id=request.id, status=request.status.value, created_at=request.created_at,
            reward_id=reward.id, reward_title=reward.title, cost_points=reward.cost_points,
            user_id=user.id, user_name=user.name, user_email=user.email,
        )
        for request, reward, user in db.execute(query)
    ]


@router.patch("/user-rewards/{request_id}/issue", response_model=AdminUserRewardOut)
def issue_reward(request_id: uuid.UUID, admin: AdminUser, db: DbSession):
    request = db.get(UserReward, request_id)
    if request is None:
        raise HTTPException(status_code=404, detail="Заявку не знайдено")
    # Умова в UPDATE: якщо двоє адмінів натиснуть одночасно, видача зарахується один раз
    changed = db.execute(
        update(UserReward)
        .where(UserReward.id == request_id, UserReward.status == UserRewardStatus.REQUESTED)
        .values(status=UserRewardStatus.ISSUED)
    )
    if changed.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Приз за цією заявкою вже видано")
    db.commit()
    db.refresh(request)
    reward = db.get(Reward, request.reward_id)
    user = db.get(User, request.user_id)
    return AdminUserRewardOut(
        id=request.id, status=request.status.value, created_at=request.created_at,
        reward_id=reward.id, reward_title=reward.title, cost_points=reward.cost_points,
        user_id=user.id, user_name=user.name, user_email=user.email,
    )
