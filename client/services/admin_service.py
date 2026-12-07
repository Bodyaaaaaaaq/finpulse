"""Адмін-панель (GD-6, сервер - /api/admin/...): заявки, призи, предмети гри «Знайди предмети»."""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from services.api_client import ApiClient, api as default_api
from services.rates_service import parse_time
from services.shop_service import Reward, _reward


@dataclass(frozen=True)
class AdminRequest:
    id: str
    status: str
    created_at: Optional[datetime]
    reward_title: str
    cost_points: int
    user_name: str
    user_email: str


@dataclass(frozen=True)
class AdminItem:
    """Предмет сцени, як його бачить адміністратор: з координатами й кількістю гравців, що його знайшли."""

    id: str
    category: str
    label: str
    x: float  # центр, частка ширини картинки 0..1
    y: float
    points: int
    found_count: int


def _request(row: dict) -> AdminRequest:
    return AdminRequest(
        id=str(row["id"]), status=row["status"], created_at=parse_time(row.get("createdAt")),
        reward_title=row["rewardTitle"], cost_points=int(row["costPoints"]),
        user_name=row.get("userName") or "", user_email=row.get("userEmail") or "",
    )


async def fetch_requests(status: Optional[str] = "REQUESTED", client: ApiClient = default_api) -> list[AdminRequest]:
    params = {"status": status} if status else None
    return [_request(row) for row in await client.get("/admin/user-rewards", params=params)]


async def issue_request(request_id: str, client: ApiClient = default_api) -> AdminRequest:
    return _request(await client.patch(f"/admin/user-rewards/{request_id}/issue"))


async def save_reward(fields: dict, reward_id: Optional[str] = None, client: ApiClient = default_api) -> Reward:
    """Без reward_id - новий приз (POST), з ним - зміна наявного (PATCH)."""
    if reward_id is None:
        return _reward(await client.post("/admin/rewards", json=fields))
    return _reward(await client.patch(f"/admin/rewards/{reward_id}", json=fields))


async def fetch_items(client: ApiClient = default_api) -> list[AdminItem]:
    return [
        AdminItem(id=str(r["id"]), category=r["category"], label=r["label"], x=float(r["x"]), y=float(r["y"]),
                  points=int(r["points"]), found_count=int(r["foundCount"]))
        for r in await client.get("/admin/scene/items")
    ]


async def add_item(category: str, x: float, y: float, points: Optional[int] = None,
                   client: ApiClient = default_api) -> AdminItem:
    """Без points сервер бере бали за категорією."""
    body = {"category": category, "x": round(x, 5), "y": round(y, 5)}
    if points is not None:
        body["points"] = points
    row = await client.post("/admin/scene/items", json=body)
    return AdminItem(id=str(row["id"]), category=row["category"], label=row["label"], x=float(row["x"]),
                     y=float(row["y"]), points=int(row["points"]), found_count=int(row["foundCount"]))


async def delete_item(item_id: str, client: ApiClient = default_api) -> None:
    await client.delete(f"/admin/scene/items/{item_id}")


def parse_reward_form(title: str, description: str, cost: str, stock: str, image_url: str) -> tuple[dict, str]:
    """Перевіряє форму призу. Повертає (поля для сервера, текст помилки або "")."""
    title = (title or "").strip()
    if not title:
        return {}, "Вкажіть назву призу"
    try:
        cost_points = int((cost or "").strip())
        stock_count = int((stock or "").strip())
    except ValueError:
        return {}, "Вартість і залишок мають бути цілими числами"
    if cost_points <= 0:
        return {}, "Вартість має бути більше за 0"
    if stock_count < 0:
        return {}, "Залишок не може бути від'ємним"
    return {"title": title, "description": (description or "").strip(), "costPoints": cost_points,
            "stock": stock_count, "imageUrl": (image_url or "").strip()}, ""


def parse_points(points: str) -> tuple[Optional[int], str]:
    """Бали предмета: порожньо - за категорією (None), інакше ціле від 1 до 1000. Повертає (бали, помилка)."""
    text = (points or "").strip()
    if not text:
        return None, ""
    try:
        value = int(text)
    except ValueError:
        return None, "Бали - ціле число (або залиште порожнім)"
    if not 1 <= value <= 1000:
        return None, "Бали - від 1 до 1000"
    return value, ""
