"""Тести BE-6: гра - предмети на карті і їх збір (ТЗ 4.3, 5.2, 5.4)."""
import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

import app.routers.game as game_router
from app.database import SessionLocal
from app.main import app
from app.models.game_item import GameItem, GameItemStatus
from app.models.user import User
from app.utils.distance import haversine_m

# Площа Ринок у Львові
LAT, LNG = 49.841952, 24.031592
BBOX = "minLat=49.80&minLng=23.95&maxLat=49.88&maxLng=24.10"


def logged_in_client(email: str = "ivan@gmail.com") -> TestClient:
    client = TestClient(app)
    response = client.post("/api/auth/register", json={"email": email, "name": "Гравець", "password": "password123"})
    assert response.status_code == 201
    return client


def add_item(lat=LAT, lng=LNG, points=10, status=GameItemStatus.ACTIVE) -> uuid.UUID:
    with SessionLocal() as db:
        item = GameItem(latitude=Decimal(str(lat)), longitude=Decimal(str(lng)), points=points, status=status)
        db.add(item)
        db.commit()
        return item.id


def collect(client, item_id, lat=LAT, lng=LNG):
    return client.post(f"/api/game/items/{item_id}/collect", json={"lat": lat, "lng": lng})


@pytest.fixture
def client():
    return logged_in_client()


# --- Відстань ---

def test_haversine_known_distances():
    assert haversine_m(LAT, LNG, LAT, LNG) == 0
    assert round(haversine_m(50.4501, 30.5234, 49.8397, 24.0297) / 1000) == 468  # Київ - Львів
    assert 11 < haversine_m(LAT, LNG, LAT + 0.0001, LNG) < 11.2  # 0.0001° широти ≈ 11,1 м


# --- GET /game/items ---

def test_items_in_area_returns_only_active_items_inside(client):
    inside = add_item(points=15)
    add_item(lat=50.4501, lng=30.5234)  # Київ, поза областю
    add_item(status=GameItemStatus.COLLECTED)

    body = client.get(f"/api/game/items?{BBOX}").json()
    assert body == [{"id": str(inside), "latitude": LAT, "longitude": LNG, "points": 15, "status": "ACTIVE"}]


def test_items_requires_login():
    assert TestClient(app).get(f"/api/game/items?{BBOX}").status_code == 401


def test_items_missing_bbox_param_returns_400(client):
    response = client.get("/api/game/items?minLat=49&minLng=23&maxLat=50")
    assert response.status_code == 400
    assert response.json() == {"message": "Не заповнено поле maxLng"}


def test_items_inverted_bbox_returns_400(client):
    response = client.get("/api/game/items?minLat=50&minLng=23&maxLat=49&maxLng=24")
    assert response.status_code == 400
    assert response.json()["message"].startswith("Неправильна область карти")


# --- POST /game/items/:id/collect ---

def test_collect_adds_points(client):
    item_id = add_item(points=10)
    response = collect(client, item_id, lat=LAT + 0.0002, lng=LNG)  # ~22 м від предмета

    assert response.status_code == 200
    assert response.json() == {"pointsEarned": 10, "totalPoints": 10}
    assert client.get("/api/auth/me").json()["points"] == 10

    with SessionLocal() as db:
        item = db.get(GameItem, item_id)
        user_id = db.query(User.id).filter(User.email == "ivan@gmail.com").scalar()
        assert item.status == GameItemStatus.COLLECTED
        assert item.collected_by_user_id == user_id
        assert item.collected_at is not None


def test_points_accumulate(client):
    collect(client, add_item(points=10))
    assert collect(client, add_item(points=5)).json() == {"pointsEarned": 5, "totalPoints": 15}


def test_collected_item_disappears_from_map(client):
    item_id = add_item()
    collect(client, item_id)
    assert client.get(f"/api/game/items?{BBOX}").json() == []


def test_collect_twice_returns_409(client):
    item_id = add_item(points=10)
    collect(client, item_id)
    response = collect(client, item_id)

    assert response.status_code == 409
    assert response.json() == {"message": "Предмет уже зібрано"}
    assert client.get("/api/auth/me").json()["points"] == 10  # бали не нараховано вдруге


def test_other_player_cannot_collect_same_item(client):
    item_id = add_item()
    collect(client, item_id)
    assert collect(logged_in_client("petro@gmail.com"), item_id).status_code == 409


def test_collect_too_far_returns_400_and_changes_nothing(client):
    item_id = add_item(points=10)
    response = collect(client, item_id, lat=LAT + 0.001, lng=LNG)  # ~111 м

    assert response.status_code == 400
    assert response.json()["message"].startswith("Предмет задалеко: 111 м")
    assert client.get("/api/auth/me").json()["points"] == 0
    with SessionLocal() as db:
        assert db.get(GameItem, item_id).status == GameItemStatus.ACTIVE


def test_collect_unknown_item_returns_404(client):
    response = collect(client, uuid.uuid4())
    assert response.status_code == 404
    assert response.json() == {"message": "Предмет не знайдено"}


def test_collect_bad_id_returns_400(client):
    response = client.post("/api/game/items/not-a-uuid/collect", json={"lat": LAT, "lng": LNG})
    assert response.status_code == 400
    assert response.json() == {"message": "Неправильний ідентифікатор item_id"}


def test_collect_bad_coordinates_returns_400(client):
    response = collect(client, add_item(), lat=95)
    assert response.status_code == 400
    assert response.json() == {"message": "Поле lat завелике: максимум 90"}


def test_collect_requires_login():
    assert collect(TestClient(app), add_item()).status_code == 401


def test_race_only_one_player_gets_points(client, monkeypatch):
    """Інший гравець збирає предмет саме між нашою перевіркою і записом.

    Умова status = ACTIVE в UPDATE має це помітити: наш запит отримує 409, бали не нараховуються.
    """
    item_id = add_item(points=10)
    other = logged_in_client("petro@gmail.com")
    with SessionLocal() as db:
        other_id = db.query(User.id).filter(User.email == "petro@gmail.com").scalar()
    real_distance = game_router.haversine_m

    def distance_while_someone_collects(*args):
        with SessionLocal() as db:
            item = db.get(GameItem, item_id)
            item.status = GameItemStatus.COLLECTED
            item.collected_by_user_id = other_id
            db.commit()
        return real_distance(*args)

    monkeypatch.setattr(game_router, "haversine_m", distance_while_someone_collects)
    response = collect(client, item_id)

    assert response.status_code == 409
    assert client.get("/api/auth/me").json()["points"] == 0
    with SessionLocal() as db:
        assert db.get(GameItem, item_id).collected_by_user_id == other_id
    assert other.get("/api/auth/me").status_code == 200
