"""Тести GD-6: адмін-панель - доступ, призи, предмети гри, видача заявок, команда make_admin."""
import re
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app import make_admin
from app.database import SessionLocal
from app.main import app
from app.models.user import User

ADMIN_ROUTES = sorted(
    (method.upper(), path)
    for path, operations in app.openapi()["paths"].items() if path.startswith("/api/admin/")
    for method in operations
)


def logged_in_client(email: str, points: int = 0, admin: bool = False) -> TestClient:
    client = TestClient(app)
    response = client.post("/api/auth/register", json={"email": email, "name": "Користувач", "password": "password123"})
    assert response.status_code == 201
    with SessionLocal() as db:
        db.execute(update(User).where(User.email == email).values(points=points, is_admin=admin))
        db.commit()
    return client


@pytest.fixture
def admin():
    return logged_in_client("admin@finpulse.com", admin=True)


@pytest.fixture
def player():
    return logged_in_client("player@gmail.com", points=500)


def new_reward(admin, **changes):
    body = {"title": "Чашка", "description": "Біла", "costPoints": 100, "stock": 2, **changes}
    return admin.post("/api/admin/rewards", json=body)


# --- Доступ ---

def test_admin_routes_exist():
    assert len(ADMIN_ROUTES) == 5


@pytest.mark.parametrize(("method", "path"), ADMIN_ROUTES, ids=[f"{m} {p}" for m, p in ADMIN_ROUTES])
def test_regular_user_gets_403(player, method, path):
    url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)
    response = player.request(method, url, json={})
    assert response.status_code == 403
    assert response.json() == {"message": "Потрібні права адміністратора"}


def test_me_shows_admin_flag(admin, player):
    assert admin.get("/api/auth/me").json()["isAdmin"] is True
    assert player.get("/api/auth/me").json()["isAdmin"] is False


# --- Призи ---

def test_create_reward_appears_in_shop(admin, player):
    response = new_reward(admin, title="  Футболка  ", imageUrl="https://example.com/t.png", costPoints=300)

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Футболка" and body["costPoints"] == 300 and body["stock"] == 2
    assert [r["title"] for r in player.get("/api/shop/rewards").json()] == ["Футболка"]


@pytest.mark.parametrize(("changes", "message"), [
    ({"costPoints": 0}, "Поле costPoints має бути більше за 0"),
    ({"stock": -1}, "Поле stock замале: мінімум 0"),
    ({"title": "   "}, "Поле не може бути порожнім"),
])
def test_create_reward_validation(admin, changes, message):
    response = new_reward(admin, **changes)
    assert response.status_code == 400
    assert response.json() == {"message": message}


def test_update_only_given_fields(admin):
    reward = new_reward(admin).json()
    response = admin.patch(f"/api/admin/rewards/{reward['id']}", json={"stock": 10})

    assert response.status_code == 200
    body = response.json()
    assert body["stock"] == 10
    assert body["title"] == "Чашка" and body["costPoints"] == 100  # інші поля не змінились


def test_update_can_remove_image(admin):
    reward = new_reward(admin, imageUrl="https://example.com/x.png").json()
    body = admin.patch(f"/api/admin/rewards/{reward['id']}", json={"imageUrl": ""}).json()
    assert body["imageUrl"] is None


def test_update_empty_body_returns_400(admin):
    reward = new_reward(admin).json()
    response = admin.patch(f"/api/admin/rewards/{reward['id']}", json={})
    assert response.status_code == 400
    assert response.json() == {"message": "Немає даних для зміни"}


def test_update_unknown_reward_returns_404(admin):
    response = admin.patch(f"/api/admin/rewards/{uuid.uuid4()}", json={"stock": 1})
    assert response.status_code == 404


def test_restocked_reward_can_be_exchanged_again(admin, player):
    reward = new_reward(admin, stock=0).json()
    assert player.post(f"/api/shop/rewards/{reward['id']}/exchange").status_code == 400
    admin.patch(f"/api/admin/rewards/{reward['id']}", json={"stock": 1})
    assert player.post(f"/api/shop/rewards/{reward['id']}/exchange").status_code == 200


# --- Предмети гри ---

def test_place_game_item_appears_on_map(admin, player):
    response = admin.post("/api/admin/game/items", json={"latitude": 49.8420, "longitude": 24.0316, "points": 25})

    assert response.status_code == 201
    item = response.json()
    assert item["status"] == "ACTIVE" and item["points"] == 25
    on_map = player.get("/api/game/items?minLat=49.8&minLng=24.0&maxLat=49.9&maxLng=24.1").json()
    assert [i["id"] for i in on_map] == [item["id"]]


def test_place_game_item_validation(admin):
    response = admin.post("/api/admin/game/items", json={"latitude": 91, "longitude": 24, "points": 5})
    assert response.status_code == 400
    assert response.json() == {"message": "Поле latitude завелике: максимум 90"}


# --- Заявки ---

def test_issue_request(admin, player):
    reward = new_reward(admin).json()
    request_id = player.post(f"/api/shop/rewards/{reward['id']}/exchange").json()["userRewardId"]

    waiting = admin.get("/api/admin/user-rewards?status=REQUESTED").json()
    assert [(r["id"], r["rewardTitle"], r["userEmail"], r["status"]) for r in waiting] == [
        (request_id, "Чашка", "player@gmail.com", "REQUESTED")]

    response = admin.patch(f"/api/admin/user-rewards/{request_id}/issue")
    assert response.status_code == 200
    assert response.json()["status"] == "ISSUED"
    assert player.get("/api/shop/my-rewards").json()[0]["status"] == "ISSUED"
    assert admin.get("/api/admin/user-rewards?status=REQUESTED").json() == []
    assert len(admin.get("/api/admin/user-rewards").json()) == 1


def test_issue_twice_returns_409(admin, player):
    reward = new_reward(admin).json()
    request_id = player.post(f"/api/shop/rewards/{reward['id']}/exchange").json()["userRewardId"]
    admin.patch(f"/api/admin/user-rewards/{request_id}/issue")

    response = admin.patch(f"/api/admin/user-rewards/{request_id}/issue")
    assert response.status_code == 409
    assert response.json() == {"message": "Приз за цією заявкою вже видано"}


def test_issue_unknown_request_returns_404(admin):
    assert admin.patch(f"/api/admin/user-rewards/{uuid.uuid4()}/issue").status_code == 404


# --- Команда make_admin ---

def test_make_admin_command(player, capsys):
    assert make_admin.main(["PLAYER@gmail.com"]) == 0
    assert player.get("/api/auth/me").json()["isAdmin"] is True
    assert "тепер адміністратор" in capsys.readouterr().out

    assert make_admin.main(["player@gmail.com", "--remove"]) == 0
    assert player.get("/api/auth/me").json()["isAdmin"] is False


def test_make_admin_unknown_email():
    assert make_admin.main(["nobody@gmail.com"]) == 1
