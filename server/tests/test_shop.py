"""Тести BE-7: магазин - список призів, обмін балів, мої призи (ТЗ 4.5, 5.2)."""
import time
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.database import SessionLocal
from app.main import app
from app.models.reward import Reward
from app.models.user import User
from app.models.user_reward import UserReward


def logged_in_client(email: str = "ivan@gmail.com", points: int = 0) -> TestClient:
    client = TestClient(app)
    response = client.post("/api/auth/register", json={"email": email, "name": "Гравець", "password": "password123"})
    assert response.status_code == 201
    if points:
        with SessionLocal() as db:
            db.execute(update(User).where(User.email == email).values(points=points))
            db.commit()
    return client


def add_reward(title="Чашка FinPulse", cost=100, stock=3) -> uuid.UUID:
    with SessionLocal() as db:
        reward = Reward(title=title, description="Опис", image_url=None, cost_points=cost, stock=stock)
        db.add(reward)
        db.commit()
        return reward.id


def stock_of(reward_id) -> int:
    with SessionLocal() as db:
        return db.get(Reward, reward_id).stock


def points(client) -> int:
    return client.get("/api/auth/me").json()["points"]


def exchange(client, reward_id):
    return client.post(f"/api/shop/rewards/{reward_id}/exchange")


@pytest.fixture
def rich_client():
    return logged_in_client(points=150)


# --- GET /shop/rewards ---

def test_rewards_list_cheapest_first(rich_client):
    add_reward(title="Футболка", cost=300, stock=0)
    mug = add_reward(title="Чашка", cost=100, stock=3)

    body = rich_client.get("/api/shop/rewards").json()
    assert [row["title"] for row in body] == ["Чашка", "Футболка"]
    assert body[0] == {
        "id": str(mug), "title": "Чашка", "description": "Опис", "imageUrl": None, "costPoints": 100, "stock": 3,
    }
    assert body[1]["stock"] == 0  # закінчився, але показується (кнопка на фронтенді неактивна)


def test_shop_requires_login():
    client = TestClient(app)
    reward_id = add_reward()
    assert client.get("/api/shop/rewards").status_code == 401
    assert exchange(client, reward_id).status_code == 401
    assert client.get("/api/shop/my-rewards").status_code == 401


# --- POST /shop/rewards/:id/exchange ---

def test_exchange_success(rich_client):
    reward_id = add_reward(cost=100, stock=3)
    response = exchange(rich_client, reward_id)

    assert response.status_code == 200
    body = response.json()
    assert body["totalPoints"] == 50
    assert points(rich_client) == 50
    assert stock_of(reward_id) == 2
    with SessionLocal() as db:
        request = db.get(UserReward, uuid.UUID(body["userRewardId"]))
        assert request.status.value == "REQUESTED"
        assert request.reward_id == reward_id


def test_exchange_with_exact_points(rich_client):
    assert exchange(rich_client, add_reward(cost=150)).json()["totalPoints"] == 0


def test_not_enough_points_returns_400_and_changes_nothing():
    client = logged_in_client(points=99)
    reward_id = add_reward(cost=100, stock=3)
    response = exchange(client, reward_id)

    assert response.status_code == 400
    assert response.json() == {"message": "Недостатньо балів для обміну"}
    assert points(client) == 99
    assert stock_of(reward_id) == 3
    assert client.get("/api/shop/my-rewards").json() == []


def test_out_of_stock_returns_400_and_keeps_points(rich_client):
    reward_id = add_reward(cost=100, stock=0)
    response = exchange(rich_client, reward_id)

    assert response.status_code == 400
    assert response.json() == {"message": "Приз закінчився"}
    assert points(rich_client) == 150  # списання балів відкотилося разом із транзакцією
    assert stock_of(reward_id) == 0


def test_last_item_goes_to_first_player_only(rich_client):
    reward_id = add_reward(cost=100, stock=1)
    other = logged_in_client("petro@gmail.com", points=500)

    assert exchange(rich_client, reward_id).status_code == 200
    assert exchange(other, reward_id).status_code == 400
    assert points(other) == 500
    assert stock_of(reward_id) == 0


def test_cannot_spend_more_points_than_available(rich_client):
    reward_id = add_reward(cost=100, stock=5)
    assert exchange(rich_client, reward_id).status_code == 200  # 150 -> 50
    assert exchange(rich_client, reward_id).status_code == 400  # 50 < 100
    assert points(rich_client) == 50


def test_exchange_unknown_reward_returns_404(rich_client):
    response = exchange(rich_client, uuid.uuid4())
    assert response.status_code == 404
    assert response.json() == {"message": "Приз не знайдено"}


def test_exchange_bad_id_returns_400(rich_client):
    response = rich_client.post("/api/shop/rewards/abc/exchange")
    assert response.status_code == 400
    assert response.json() == {"message": "Неправильний ідентифікатор reward_id"}


# --- GET /shop/my-rewards ---

def test_my_rewards_newest_first_with_reward_details():
    client = logged_in_client(points=1000)
    mug = add_reward(title="Чашка", cost=100)
    shirt = add_reward(title="Футболка", cost=300)
    exchange(client, mug)
    time.sleep(0.05)  # годинник Windows у Python 3.12 "крокує" ~15 мс: без паузи обидві заявки мають однаковий час
    exchange(client, shirt)

    body = client.get("/api/shop/my-rewards").json()
    assert [row["title"] for row in body] == ["Футболка", "Чашка"]
    first = body[0]
    assert first["rewardId"] == str(shirt)
    assert first["costPoints"] == 300
    assert first["status"] == "REQUESTED"
    assert set(first) == {"id", "rewardId", "title", "imageUrl", "costPoints", "status", "createdAt"}


def test_my_rewards_shows_only_own(rich_client):
    exchange(rich_client, add_reward())
    assert logged_in_client("petro@gmail.com").get("/api/shop/my-rewards").json() == []
