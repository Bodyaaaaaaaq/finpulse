"""Магазин (GD-4, GD-5, сервер — BE-7): призи, обмін балів, мої заявки. Усі адреси вимагають входу."""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from services.api_client import ApiClient, api as default_api
from services.rates_service import parse_time

# Статуси заявки (ТЗ 4.5): REQUESTED - створена, ISSUED - адмін видав приз
STATUS_LABELS = {"REQUESTED": "Очікує видачі", "ISSUED": "Видано"}


@dataclass(frozen=True)
class Reward:
    id: str
    title: str
    description: str
    image_url: Optional[str]
    cost_points: int
    stock: int  # 0 = немає в наявності

    def missing_points(self, balance: int) -> int:
        """Скільки балів бракує на цей приз (0 - вистачає)."""
        return max(0, self.cost_points - balance)

    def can_exchange(self, balance: int) -> bool:
        return self.stock > 0 and self.missing_points(balance) == 0


@dataclass(frozen=True)
class ExchangeResult:
    user_reward_id: str
    total_points: int  # баланс після обміну


@dataclass(frozen=True)
class UserReward:
    id: str
    reward_id: str
    title: str
    image_url: Optional[str]
    cost_points: int
    status: str  # REQUESTED | ISSUED
    created_at: Optional[datetime]

    @property
    def status_label(self) -> str:
        return STATUS_LABELS.get(self.status, self.status)

    @property
    def issued(self) -> bool:
        return self.status == "ISSUED"


def _reward(row: dict) -> Reward:
    return Reward(
        id=str(row["id"]), title=row["title"], description=row.get("description") or "",
        image_url=row.get("imageUrl") or None, cost_points=int(row["costPoints"]), stock=int(row["stock"]),
    )


async def fetch_rewards(client: ApiClient = default_api) -> list[Reward]:
    return [_reward(row) for row in await client.get("/shop/rewards")]


async def exchange_reward(reward_id: str, client: ApiClient = default_api) -> ExchangeResult:
    data = await client.post(f"/shop/rewards/{reward_id}/exchange")
    return ExchangeResult(user_reward_id=str(data["userRewardId"]), total_points=int(data["totalPoints"]))


def _user_reward(row: dict) -> UserReward:
    return UserReward(
        id=str(row["id"]), reward_id=str(row["rewardId"]), title=row["title"],
        image_url=row.get("imageUrl") or None, cost_points=int(row["costPoints"]),
        status=row["status"], created_at=parse_time(row.get("createdAt")),
    )


async def fetch_my_rewards(client: ApiClient = default_api) -> list[UserReward]:
    """Заявки поточного користувача, найновіші першими (GD-5)."""
    return [_user_reward(row) for row in await client.get("/shop/my-rewards")]
