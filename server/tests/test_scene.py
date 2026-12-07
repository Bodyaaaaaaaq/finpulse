"""Тести GD-8: гра «Знайди предмети» на великій картинці (/game/scene)."""
import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models.scene_item import SceneFind, SceneItem
from app.models.user import User
from app.services import scene as scene_service
from app.services.scene import CATEGORIES, find_hit, load_scene_items


def logged_in_client(email: str = "ivan@gmail.com") -> TestClient:
    client = TestClient(app)
    response = client.post("/api/auth/register", json={"email": email, "name": "Гравець", "password": "password123"})
    assert response.status_code == 201
    return client


def add_item(category="coin", x=0.5, y=0.5, w=0.013, h=0.02, points=5) -> uuid.UUID:
    with SessionLocal() as db:
        item = SceneItem(category=category, x=x, y=y, w=w, h=h, points=points)
        db.add(item)
        db.commit()
        return item.id


def points_of(email: str) -> int:
    with SessionLocal() as db:
        return db.query(User).filter(User.email == email).one().points


@pytest.fixture
def client():
    return logged_in_client()


# --- Влучання ---

class Box:
    def __init__(self, x, y, w=0.013, h=0.02):
        self.x, self.y, self.w, self.h = x, y, w, h


def test_find_hit_inside_and_with_padding():
    box = Box(0.5, 0.5)
    assert find_hit([box], 0.5, 0.5) is box
    assert find_hit([box], 0.5 + 0.0065, 0.5) is box          # край рамки
    assert find_hit([box], 0.5 + 0.0065 + 0.004, 0.5) is box  # у межах запасу (~10 px)
    assert find_hit([box], 0.5 + 0.03, 0.5) is None
    assert find_hit([box], 0.1, 0.9) is None


def test_find_hit_picks_nearest_when_boxes_overlap():
    near, far = Box(0.5, 0.5), Box(0.508, 0.5)
    assert find_hit([far, near], 0.5005, 0.5) is near
    assert find_hit([], 0.5, 0.5) is None


# --- GET /game/scene ---

def test_scene_requires_login():
    assert TestClient(app).get("/api/game/scene").status_code == 401
    assert TestClient(app).post("/api/game/scene/click", json={"x": 0.5, "y": 0.5}).status_code == 401


def test_scene_empty(client):
    body = client.get("/api/game/scene").json()
    assert body["totalItems"] == 0 and body["foundCount"] == 0 and body["completed"] is False
    assert body["categories"] == [] and body["found"] == []


def test_scene_lists_categories_in_panel_order_and_hides_unfound_coordinates(client):
    add_item("key", 0.2, 0.2)
    add_item("coin", 0.4, 0.4)
    add_item("coin", 0.6, 0.6)
    body = client.get("/api/game/scene").json()
    assert [c["key"] for c in body["categories"]] == ["coin", "key"]  # порядок як у CATEGORIES
    coin = body["categories"][0]
    assert coin == {"key": "coin", "label": CATEGORIES["coin"][0], "total": 2, "found": 0}
    assert body["totalItems"] == 3
    assert body["found"] == []  # координат ненайдених предметів немає у відповіді
    assert "0.4" not in json.dumps(body)


# --- POST /game/scene/click ---

def test_click_on_item_finds_it_and_gives_points(client):
    add_item("coin", 0.5, 0.5, points=5)
    response = client.post("/api/game/scene/click", json={"x": 0.5, "y": 0.5})
    assert response.status_code == 200
    body = response.json()
    assert body["found"] is True and body["pointsEarned"] == 5
    assert body["item"]["category"] == "coin"
    assert body["foundCount"] == 1 and body["totalItems"] == 1 and body["completed"] is True
    assert body["totalPoints"] == points_of("ivan@gmail.com")

    state = client.get("/api/game/scene").json()
    assert state["foundCount"] == 1 and state["completed"] is True
    assert state["categories"][0]["found"] == 1
    assert state["found"][0]["id"] == body["item"]["id"]


def test_click_elsewhere_is_a_miss(client):
    add_item("coin", 0.5, 0.5)
    before = points_of("ivan@gmail.com")
    body = client.post("/api/game/scene/click", json={"x": 0.1, "y": 0.1}).json()
    assert body["found"] is False and body["item"] is None and body["pointsEarned"] == 0
    assert body["foundCount"] == 0
    assert points_of("ivan@gmail.com") == before


def test_item_can_be_found_only_once_per_player(client):
    add_item("coin", 0.5, 0.5, points=5)
    first = client.post("/api/game/scene/click", json={"x": 0.5, "y": 0.5}).json()
    second = client.post("/api/game/scene/click", json={"x": 0.5, "y": 0.5}).json()
    assert first["found"] is True and second["found"] is False
    assert second["foundCount"] == 1
    with SessionLocal() as db:
        assert db.query(SceneFind).count() == 1


def test_each_player_has_own_progress(client):
    add_item("coin", 0.5, 0.5, points=5)
    other = logged_in_client("petro@gmail.com")
    assert client.post("/api/game/scene/click", json={"x": 0.5, "y": 0.5}).json()["found"] is True
    assert other.get("/api/game/scene").json()["foundCount"] == 0
    assert other.post("/api/game/scene/click", json={"x": 0.5, "y": 0.5}).json()["found"] is True


def test_click_validates_coordinates(client):
    assert client.post("/api/game/scene/click", json={"x": 1.5, "y": 0.5}).status_code in (400, 422)
    assert client.post("/api/game/scene/click", json={"x": 0.5}).status_code in (400, 422)


def test_completed_only_when_everything_found(client):
    add_item("coin", 0.2, 0.2)
    add_item("key", 0.8, 0.8)
    first = client.post("/api/game/scene/click", json={"x": 0.2, "y": 0.2}).json()
    assert first["completed"] is False and first["foundCount"] == 1 and first["totalItems"] == 2
    last = client.post("/api/game/scene/click", json={"x": 0.8, "y": 0.8}).json()
    assert last["completed"] is True


# --- Завантаження предметів ---

def test_load_scene_items_from_shipped_json_once():
    with SessionLocal() as db:
        added = load_scene_items(db)
        assert added == 25
        assert load_scene_items(db) == 0  # повторно нічого не додає
        assert {item.category for item in db.query(SceneItem)} == set(CATEGORIES)
        assert all(0 < item.x < 1 and 0 < item.y < 1 and item.points > 0 for item in db.query(SceneItem))


def test_load_scene_items_uses_points_of_category(tmp_path):
    path = tmp_path / "items.json"
    path.write_text(json.dumps({"items": [{"category": "chest", "x": 0.1, "y": 0.2, "w": 0.01, "h": 0.02}]}),
                    encoding="utf-8")
    with SessionLocal() as db:
        assert load_scene_items(db, path) == 1
        assert db.query(SceneItem).one().points == CATEGORIES["chest"][1]


def test_scene_size_matches_shipped_picture_ratio():
    assert scene_service.SCENE_WIDTH_PX / scene_service.SCENE_HEIGHT_PX == pytest.approx(2576 / 1438)


# --- Запуск через run.bat (app.jobs.bootstrap) ---

def test_bootstrap_game_loads_items_once():
    from app.jobs import bootstrap

    bootstrap.load_game()
    bootstrap.load_game()  # повторний запуск нічого не дублює
    with SessionLocal() as db:
        assert db.query(SceneItem).count() == 25


def test_bootstrap_rejects_unknown_step():
    from app.jobs import bootstrap

    with pytest.raises(SystemExit):
        bootstrap.main(["nonsense"])
