"""Сторінка гри: карта й мітки (GD-1), позиція гравця і збір предметів (GD-2)."""
import asyncio
from types import SimpleNamespace

import flet as ft
import flet_map as fm

from pages import game
from services.api_client import ApiError
from services.game_service import CollectResult, GameItem
from state.auth_state import auth_state
from tests.helpers import Ctx, find, run, texts

CENTER = (game.GAME_CENTER_LAT, game.GAME_CENTER_LNG)
NEAR = GameItem("near", CENTER[0] + 0.0002, CENTER[1], 10)   # ~22 м від центру карти
FAR = GameItem("far", CENTER[0] + 0.001, CENTER[1], 20)      # ~111 м
ITEMS = [NEAR, FAR]


def open_page(monkeypatch, items=lambda bbox: ITEMS, gps=None, collect=None):
    """Відкриває сторінку з підміненими запитами. Повертає (ctx, сторінка, виклики)."""
    calls = {"fetch": [], "collect": []}

    async def fake_fetch(bbox, client=None):
        calls["fetch"].append(bbox)
        return items(bbox)

    async def fake_collect(item_id, lat, lng, client=None):
        calls["collect"].append((item_id, round(lat, 6), round(lng, 6)))
        if collect is None:
            return CollectResult(10, auth_state.points + 10)
        return collect(item_id)

    async def fake_position():
        return gps

    monkeypatch.setattr(game, "fetch_items", fake_fetch)
    monkeypatch.setattr(game, "collect_item", fake_collect)
    monkeypatch.setattr(game, "get_player_position", fake_position)
    monkeypatch.setattr(game, "MOVE_DELAY", 0)
    monkeypatch.setattr(game, "TOAST_SECONDS", 0)
    auth_state.set_session("token", {"name": "Юрій", "email": "y@x.com", "points": 1500})
    ctx = Ctx()
    page = game.build(ctx)
    ctx.page.run_pending()
    return ctx, page, calls


def the_map(page) -> fm.Map:
    return find(page, fm.Map)[0]


def all_markers(page) -> list:
    layer = next(layer for layer in the_map(page).layers if isinstance(layer, fm.MarkerLayer))
    return layer.markers


def item_markers(page) -> list:
    return [m for m in all_markers(page) if m.content.tooltip != "Ви тут"]


def player(page):
    return next(m for m in all_markers(page) if m.content.tooltip == "Ви тут").coordinates


def marker_of(page, item_id):
    return next(m for m in item_markers(page) if m.content.data == item_id)


def click(ctx, page, item_id):
    marker_of(page, item_id).content.on_click(None)
    ctx.page.run_pending()


def move_map(ctx, page, lat, lng, zoom=15):
    event = SimpleNamespace(coordinates=fm.MapLatitudeLongitude(lat, lng), camera=SimpleNamespace(zoom=zoom))
    the_map(page).on_position_change(event)
    ctx.page.run_pending()


def teardown_function():
    auth_state.clear()


# ---------- GD-1: карта й мітки ----------

def test_shows_map_with_osm_tiles_and_attribution(monkeypatch):
    _, page, _ = open_page(monkeypatch)
    layers = the_map(page).layers
    assert isinstance(layers[0], fm.TileLayer) and "openstreetmap" in layers[0].url_template
    attribution = next(layer for layer in layers if isinstance(layer, fm.SimpleAttribution))
    assert attribution.text == "OpenStreetMap contributors"  # "©" додає сама бібліотека


def test_player_is_drawn_under_items(monkeypatch):
    """Інакше точка гравця закриває предмет поруч, по якому якраз треба натиснути."""
    _, page, _ = open_page(monkeypatch)
    assert all_markers(page)[0].content.tooltip == "Ви тут"
    assert the_map(page).initial_center == fm.MapLatitudeLongitude(*CENTER)


def test_items_become_markers_with_points(monkeypatch):
    _, page, calls = open_page(monkeypatch)
    assert [m.content.content.value for m in item_markers(page)] == ["+10", "+20"]
    assert "Предметів на карті: 2, поруч: 1" in texts(page)
    assert len(calls["fetch"]) == 1 and calls["fetch"][0].contains(*CENTER)


def test_shows_player_points(monkeypatch):
    _, page, _ = open_page(monkeypatch)
    assert "Ваші бали: 1 500" in texts(page)


def test_empty_area_hint(monkeypatch):
    _, page, _ = open_page(monkeypatch, items=lambda bbox: [])
    assert item_markers(page) == []
    assert "Тут предметів немає — пересуньте карту" in texts(page)


def test_moving_map_loads_items_for_new_area(monkeypatch):
    ctx, page, calls = open_page(monkeypatch, items=lambda b: [i for i in ITEMS if b.contains(i.latitude, i.longitude)])
    move_map(ctx, page, 50.4501, 30.5234)  # Київ - тут предметів немає

    assert len(calls["fetch"]) == 2
    assert calls["fetch"][1].contains(50.4501, 30.5234) and not calls["fetch"][1].contains(*CENTER)
    assert item_markers(page) == []


def test_only_last_move_triggers_request(monkeypatch):
    """Під час перетягування карта шле багато подій; запит іде лише після зупинки."""
    ctx, page, calls = open_page(monkeypatch)
    monkeypatch.setattr(game, "MOVE_DELAY", 0.05)
    for lng in (24.03, 24.04, 24.05):  # три кадри перетягування поспіль
        event = SimpleNamespace(coordinates=fm.MapLatitudeLongitude(49.85, lng), camera=SimpleNamespace(zoom=16))
        the_map(page).on_position_change(event)

    async def run_together():  # як у справжньому Flet: обробники працюють одночасно
        pending, ctx.page.tasks = ctx.page.tasks, []
        await asyncio.gather(*(handler(*args) for handler, args in pending))

    run(run_together())
    assert len(calls["fetch"]) == 2  # початкове завантаження + одне після зупинки карти
    assert calls["fetch"][1].contains(49.85, 24.05) and not calls["fetch"][1].contains(49.85, 24.03)


def test_error_shows_message_and_retry(monkeypatch):
    def failing(bbox):
        raise ApiError("Не вдалося звʼязатися із сервером")

    ctx, page, _ = open_page(monkeypatch, items=failing)
    assert "Не вдалося звʼязатися із сервером" in texts(page)

    async def ok(bbox, client=None):
        return ITEMS

    monkeypatch.setattr(game, "fetch_items", ok)
    retry = next(b for b in find(page, ft.TextButton) if b.content.value == "Повторити")
    run(retry.on_click(None))
    assert len(item_markers(page)) == 2
    assert "Не вдалося звʼязатися із сервером" not in texts(page)


# ---------- GD-2: позиція гравця ----------

def test_demo_mode_player_is_map_centre(monkeypatch):
    _, page, _ = open_page(monkeypatch, gps=None)
    assert player(page) == fm.MapLatitudeLongitude(*CENTER)
    assert any(t.startswith("Демо-режим") for t in texts(page))


def test_near_markers_are_green_far_are_blue(monkeypatch):
    _, page, _ = open_page(monkeypatch)
    assert marker_of(page, "near").content.bgcolor == game.POSITIVE
    assert marker_of(page, "far").content.bgcolor == game.PRIMARY


def test_demo_player_walks_with_map(monkeypatch):
    ctx, page, _ = open_page(monkeypatch)
    move_map(ctx, page, FAR.latitude, FAR.longitude)  # "підійшли" до далекого предмета
    assert player(page) == fm.MapLatitudeLongitude(FAR.latitude, FAR.longitude)
    assert marker_of(page, "far").content.bgcolor == game.POSITIVE
    assert marker_of(page, "near").content.bgcolor == game.PRIMARY  # тепер до нього 89 м


def test_gps_position_is_used_and_does_not_follow_map(monkeypatch):
    gps = (FAR.latitude, FAR.longitude)
    ctx, page, _ = open_page(monkeypatch, gps=gps)
    assert player(page) == fm.MapLatitudeLongitude(*gps)
    assert "Ваше місцезнаходження визначено" in texts(page)

    move_map(ctx, page, 50.4501, 30.5234)  # користувач просто роздивляється карту
    assert player(page) == fm.MapLatitudeLongitude(*gps)


# ---------- GD-2: збір ----------

def test_collect_near_item(monkeypatch):
    ctx, page, calls = open_page(monkeypatch)
    click(ctx, page, "near")

    assert calls["collect"] == [("near", round(CENTER[0], 6), round(CENTER[1], 6))]
    assert [m.content.data for m in item_markers(page)] == ["far"]  # зібраний предмет зник
    assert auth_state.points == 1510
    assert "Ваші бали: 1 510" in texts(page)
    assert "+10 балів!" in texts(page)


def test_far_item_is_not_sent_to_server(monkeypatch):
    ctx, page, calls = open_page(monkeypatch)
    click(ctx, page, "far")

    assert calls["collect"] == []
    assert "Підійдіть ближче: до предмета 111 м (треба до 50 м)" in texts(page)
    assert auth_state.points == 1500


def test_item_taken_by_other_player(monkeypatch):
    def taken(item_id):
        raise ApiError("Предмет уже зібрано", 409)

    ctx, page, _ = open_page(monkeypatch, collect=taken)
    click(ctx, page, "near")

    assert "Цей предмет уже зібрав інший гравець" in texts(page)
    assert [m.content.data for m in item_markers(page)] == ["far"]
    assert auth_state.points == 1500


def test_item_disappeared(monkeypatch):
    def gone(item_id):
        raise ApiError("Предмет не знайдено", 404)

    ctx, page, _ = open_page(monkeypatch, collect=gone)
    click(ctx, page, "near")
    assert "Предмет зник з карти" in texts(page)


def test_server_says_too_far(monkeypatch):
    """Сервер перевіряє відстань сам (напр., GPS неточний) - показуємо його повідомлення, предмет лишається."""
    def too_far(item_id):
        raise ApiError("Предмет задалеко: 60 м, підійдіть ближче ніж на 50 м", 400)

    ctx, page, _ = open_page(monkeypatch, collect=too_far)
    click(ctx, page, "near")
    assert "Предмет задалеко: 60 м, підійдіть ближче ніж на 50 м" in texts(page)
    assert "near" in [m.content.data for m in item_markers(page)]


def double_click(ctx, page, item_id):
    marker = marker_of(page, item_id)
    marker.content.on_click(None)
    marker.content.on_click(None)  # другий клік по тій самій мітці

    async def run_together():  # обидва кліки обробляються одночасно, як у справжньому Flet
        pending, ctx.page.tasks = ctx.page.tasks, []
        await asyncio.gather(*(handler(*args) for handler, args in pending))

    run(run_together())


def test_double_click_while_request_in_flight_sends_one_request(monkeypatch):
    async def slow_network(item_id, lat, lng, client=None):
        calls.append(item_id)
        await asyncio.sleep(0.01)
        return CollectResult(10, 1510)

    ctx, page, _ = open_page(monkeypatch)
    calls = []
    monkeypatch.setattr(game, "collect_item", slow_network)
    double_click(ctx, page, "near")
    assert calls == ["near"]
    assert auth_state.points == 1510


def test_double_click_after_fast_collect_does_not_show_false_409(monkeypatch):
    ctx, page, calls = open_page(monkeypatch)
    double_click(ctx, page, "near")
    assert len(calls["collect"]) == 1
    assert "Цей предмет уже зібрав інший гравець" not in texts(page)
    assert auth_state.points == 1510
