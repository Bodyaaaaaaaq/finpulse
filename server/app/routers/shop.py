"""Магазин: обмін балів на призи (ТЗ 4.5, 5.2, задача BE-7). Усі адреси вимагають входу."""
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from sqlalchemy import select, update

from app.dependencies import DbSession
from app.middleware.auth import CurrentUser
from app.models.reward import Reward
from app.models.user import User
from app.models.user_reward import UserReward, UserRewardStatus
from app.schemas.shop import ExchangeResult, RewardOut, UserRewardOut

router = APIRouter(prefix="/shop", tags=["shop"])


@router.get("/rewards", response_model=list[RewardOut])
def list_rewards(user: CurrentUser, db: DbSession):
    rows = db.scalars(select(Reward).order_by(Reward.cost_points, Reward.title))
    return [
        RewardOut(
            id=row.id,
            title=row.title,
            description=row.description,
            image_url=row.image_url,
            cost_points=row.cost_points,
            stock=row.stock,
        )
        for row in rows
    ]


@router.post("/rewards/{reward_id}/exchange", response_model=ExchangeResult)
def exchange_points(reward_id: uuid.UUID, user: CurrentUser, db: DbSession):
    reward = db.get(Reward, reward_id)
    if reward is None:
        raise HTTPException(status_code=404, detail="Приз не знайдено")

    # ТЗ 4.5: усе однією транзакцією. Перевірки стоять у самих UPDATE (points >= cost, stock > 0),
    # тому два одночасні обміни не зможуть списати більше балів, ніж є, чи видати більше призів, ніж на складі.
    paid = db.execute(
        update(User)
        .where(User.id == user.id, User.points >= reward.cost_points)
        .values(points=User.points - reward.cost_points)
    )
    if paid.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=400, detail="Недостатньо балів для обміну")

    taken = db.execute(
        update(Reward).where(Reward.id == reward_id, Reward.stock > 0).values(stock=Reward.stock - 1)
    )
    if taken.rowcount != 1:
        db.rollback()  # бали повертаються: списання вище скасовується разом із транзакцією
        raise HTTPException(status_code=400, detail="Приз закінчився")

    request = UserReward(
        user_id=user.id,
        reward_id=reward_id,
        status=UserRewardStatus.REQUESTED,
        # Час із мікросекундами, щоб заявки в "Моїх призах" мали стабільний порядок (SQLite now() - до секунди)
        created_at=datetime.now(UTC),
    )
    db.add(request)
    db.commit()

    total = db.scalar(select(User.points).where(User.id == user.id))
    return ExchangeResult(user_reward_id=request.id, total_points=total)


@router.get("/my-rewards", response_model=list[UserRewardOut])
def my_rewards(user: CurrentUser, db: DbSession):
    rows = db.execute(
        select(UserReward, Reward)
        .join(Reward, Reward.id == UserReward.reward_id)
        .where(UserReward.user_id == user.id)
        .order_by(UserReward.created_at.desc(), UserReward.id)
    )
    return [
        UserRewardOut(
            id=request.id,
            reward_id=reward.id,
            title=reward.title,
            image_url=reward.image_url,
            cost_points=reward.cost_points,
            status=request.status.value,
            created_at=request.created_at,
        )
        for request, reward in rows
    ]
