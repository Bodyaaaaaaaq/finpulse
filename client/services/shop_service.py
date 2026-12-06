"""Магазин (GD-4, GD-5, сервер — BE-7): призи, обмін балів, мої заявки. Усі адреси вимагають входу."""
from dataclasses import dataclass
from typing import Optional

from services.api_client import ApiClient, api as default_api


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
