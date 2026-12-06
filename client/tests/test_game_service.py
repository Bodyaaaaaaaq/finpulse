"""Сервіс гри (GD-1): межі видимої області карти і запит предметів."""
from types import SimpleNamespace

import pytest

from services import game_service as gs
from services.api_client import ApiError
from tests.helpers import run

LVIV = (49.8400, 24.0200)


class FakeApi:
    def __init__(self, data=None, error=None):
        self.data, self.error, self.calls = data, error, []

    async def get(self, path, **kw):
        self.calls.append((path, kw.get("params")))
        if self.error:
            raise self.error
        return self.data


def test_bbox_is_centred_on_map_centre():
    box = gs.visible_bbox(*LVIV, zoom=15, width_px=390, height_px=600)
    assert box.min_lat < LVIV[0] < box.max_lat
    assert box.min_lng < LVIV[1] < box.max_lng
    assert (box.min_lng + box.max_lng) / 2 == pytest.approx(LVIV[1])


def test_bbox_size_matches_screen_at_zoom_15():
    # На масштабі 15 один піксель ≈ 360 / (256 · 2^15) ≈ 0.0000429° довготи
    box = gs.visible_bbox(*LVIV, zoom=15, width_px=400, height_px=400, margin=1)
    assert box.max_lng - box.min_lng == pytest.approx(400 * 360 / (256 * 2 ** 15))
    # По широті та сама кількість пікселів дає менше градусів (cos 49.84° ≈ 0.645)
    assert box.max_lat - box.min_lat == pytest.approx((box.max_lng - box.min_lng) * 0.645, rel=0.01)


def test_zooming_out_doubles_the_area_side():
    near = gs.visible_bbox(*LVIV, zoom=15, width_px=400, height_px=400)
    far = gs.visible_bbox(*LVIV, zoom=14, width_px=400, height_px=400)
    assert far.max_lng - far.min_lng == pytest.approx(2 * (near.max_lng - near.min_lng))


def test_bbox_never_leaves_the_world():
    box = gs.visible_bbox(0, 0, zoom=0, width_px=4000, height_px=4000)
    assert box.min_lat >= -90 and box.max_lat <= 90
    assert box.min_lng >= -180 and box.max_lng <= 180


def test_bbox_params_match_server_names():
    box = gs.BBox(49.1234567, 24.1, 49.9, 24.2)
    assert box.as_params() == {"minLat": 49.123457, "minLng": 24.1, "maxLat": 49.9, "maxLng": 24.2}


def test_fetch_items_parses_response_and_sends_bbox():
    api = FakeApi([{"id": "a1", "latitude": 49.8401, "longitude": 24.0201, "points": 10, "status": "ACTIVE"}])
    box = gs.BBox(49.8, 24.0, 49.9, 24.1)

    items = run(gs.fetch_items(box, client=api))

    assert items == [gs.GameItem("a1", 49.8401, 24.0201, 10)]
    assert api.calls == [("/game/items", {"minLat": 49.8, "minLng": 24.0, "maxLat": 49.9, "maxLng": 24.1})]


def test_fetch_items_passes_server_error_through():
    api = FakeApi(error=ApiError("Потрібно увійти в акаунт", 401))
    with pytest.raises(ApiError):
        run(gs.fetch_items(gs.BBox(0, 0, 1, 1), client=api))


# ---------- GD-2 ----------

class FakePostApi:
    def __init__(self, data):
        self.data, self.calls = data, []

    async def post(self, path, **kw):
        self.calls.append((path, kw.get("json")))
        return self.data


def test_distance_matches_server_formula():
    assert gs.distance_m(*LVIV, *LVIV) == 0
    assert round(gs.distance_m(49.841952, 24.031592, 49.842952, 24.031592)) == 111  # як у тестах сервера
    assert round(gs.distance_m(50.4501, 30.5234, 49.8397, 24.0297) / 1000) == 468  # Київ - Львів


def test_collect_item_sends_player_position():
    api = FakePostApi({"pointsEarned": 10, "totalPoints": 160})
    result = run(gs.collect_item("a1", 49.84, 24.02, client=api))

    assert result == gs.CollectResult(points_earned=10, total_points=160)
    assert api.calls == [("/game/items/a1/collect", {"lat": 49.84, "lng": 24.02})]


class FakeGeolocator:
    """Замість flet_geolocator.Geolocator: дозвіл і позиція задаються в тесті."""

    def __init__(self, permission="whileInUse", position=None, error=None):
        self.permission, self.position, self.error = permission, position, error

    async def request_permission(self):
        if self.error:
            raise self.error
        return self.permission

    async def get_current_position(self):
        return self.position


def use_geolocator(monkeypatch, fake):
    import flet_geolocator as fg

    monkeypatch.setattr(fg, "Geolocator", lambda: fake)


def test_position_from_geolocator(monkeypatch):
    from services import location_service

    use_geolocator(monkeypatch, FakeGeolocator(position=SimpleNamespace(latitude=49.84, longitude=24.02)))
    assert run(location_service.get_player_position()) == (49.84, 24.02)


def test_no_location_service_means_demo_mode(monkeypatch):
    """ПК без служби геолокації: повертається None (демо-режим), а не помилка."""
    from services import location_service

    use_geolocator(monkeypatch, FakeGeolocator(error=RuntimeError("Location services are disabled")))
    assert run(location_service.get_player_position()) is None


def test_permission_denied_means_demo_mode(monkeypatch):
    from services import location_service

    use_geolocator(monkeypatch, FakeGeolocator(permission="denied"))
    assert run(location_service.get_player_position()) is None
