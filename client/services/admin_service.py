"""Адмін-панель (GD-6, сервер - /api/admin/...): заявки, призи, ручне розміщення предметів гри."""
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


async def place_item(latitude: float, longitude: float, points: int, client: ApiClient = default_api) -> dict:
    return await client.post("/admin/game/items",
                             json={"latitude": latitude, "longitude": longitude, "points": points})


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


def parse_item_form(lat: str, lng: str, points: str) -> tuple[Optional[tuple[float, float, int]], str]:
    try:
        latitude = float((lat or "").strip().replace(",", "."))
        longitude = float((lng or "").strip().replace(",", "."))
        value = int((points or "").strip())
    except ValueError:
        return None, "Координати - числа (напр. 49.8420), бали - ціле число"
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return None, "Широта від -90 до 90, довгота від -180 до 180"
    if not 1 <= value <= 1000:
        return None, "Бали - від 1 до 1000"
    return (latitude, longitude, value), ""
