"""Сервіс гри «Знайди предмети» (GD-8): розбір відповідей, оновлення стану без запиту."""
from services import scene_service as ss
from tests.helpers import run

SCENE = {
    "scene": "world", "totalItems": 3, "foundCount": 1, "completed": False,
    "categories": [{"key": "coin", "label": "Монета", "total": 2, "found": 1},
                   {"key": "key", "label": "Ключ", "total": 1, "found": 0}],
    "found": [{"id": "a1", "category": "coin", "x": 0.5, "y": 0.5, "w": 0.013, "h": 0.02, "points": 5}],
}
CLICK_HIT = {"found": True, "item": {"id": "b2", "category": "key", "x": 0.2, "y": 0.3, "w": 0.013, "h": 0.02,
                                      "points": 15},
             "pointsEarned": 15, "totalPoints": 165, "foundCount": 2, "totalItems": 3, "completed": False}
CLICK_MISS = {"found": False, "item": None, "pointsEarned": 0, "totalPoints": None, "foundCount": 1,
              "totalItems": 3, "completed": False}


class FakeApi:
    def __init__(self, data):
        self.data, self.calls = data, []

    async def get(self, path, **kw):
        self.calls.append(("GET", path, kw))
        return self.data

    async def post(self, path, **kw):
        self.calls.append(("POST", path, kw))
        return self.data


def test_fetch_scene_parses_categories_and_found_items():
    api = FakeApi(SCENE)
    scene = run(ss.fetch_scene(api))
    assert api.calls == [("GET", "/game/scene", {})]
    assert (scene.total_items, scene.found_count, scene.completed) == (3, 1, False)
    assert [(c.key, c.label, c.total, c.found) for c in scene.categories] == [("coin", "Монета", 2, 1),
                                                                               ("key", "Ключ", 1, 0)]
    assert scene.found[0] == ss.FoundItem("a1", "coin", 0.5, 0.5, 0.013, 0.02, 5)


def test_send_click_posts_fractions_and_parses_hit():
    api = FakeApi(CLICK_HIT)
    result = run(ss.send_click(0.123456789, 0.3, api))
    assert api.calls == [("POST", "/game/scene/click", {"json": {"x": 0.12346, "y": 0.3}})]
    assert result.found and result.points_earned == 15 and result.total_points == 165
    assert result.item.category == "key" and result.found_count == 2


def test_send_click_parses_miss():
    result = run(ss.send_click(0.9, 0.9, FakeApi(CLICK_MISS)))
    assert not result.found and result.item is None and result.total_points is None


def test_apply_find_adds_item_and_counts_category():
    scene = run(ss.fetch_scene(FakeApi(SCENE)))
    hit = run(ss.send_click(0.2, 0.3, FakeApi(CLICK_HIT)))
    after = ss.apply_find(scene, hit)
    assert after.found_count == 2 and len(after.found) == 2
    assert {c.key: c.found for c in after.categories} == {"coin": 1, "key": 1}
    assert scene.found_count == 1  # старий стан не змінено


def test_apply_find_ignores_miss_and_duplicates():
    scene = run(ss.fetch_scene(FakeApi(SCENE)))
    assert ss.apply_find(scene, run(ss.send_click(0, 0, FakeApi(CLICK_MISS)))) is scene
    hit = run(ss.send_click(0.2, 0.3, FakeApi(CLICK_HIT)))
    once = ss.apply_find(scene, hit)
    assert ss.apply_find(once, hit) is once


def test_hits_found_checks_only_found_items_with_padding():
    scene = run(ss.fetch_scene(FakeApi(SCENE)))
    assert ss.hits_found(scene, 0.5, 0.5)
    assert ss.hits_found(scene, 0.5 + 0.0065 + 0.004, 0.5)  # у межах запасу
    assert not ss.hits_found(scene, 0.6, 0.5)


def test_fetch_scene_parses_overlays():
    data = {**SCENE, "overlays": [{"id": "o1", "category": "coin", "x": 0.4, "y": 0.6, "w": 0.014, "h": 0.027}]}
    scene = run(ss.fetch_scene(FakeApi(data)))
    assert scene.overlays == (ss.Overlay("o1", "coin", 0.4, 0.6, 0.014, 0.027),)
    assert run(ss.fetch_scene(FakeApi(SCENE))).overlays == ()  # старий сервер без поля теж підходить
