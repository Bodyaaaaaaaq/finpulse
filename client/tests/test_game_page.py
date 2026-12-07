"""Сторінка гри (GD-1): карта, мітки предметів, завантаження за видимою областю, помилки."""
import asyncio
from types import SimpleNamespace

import flet_map as fm

from pages import game
from services.api_client import ApiError
from services.game_service import GameItem
from state.auth_state import auth_state
from tests.helpers import Ctx, find, run, texts

ITEMS = [GameItem("a1", 49.8401, 24.0201, 10), GameItem("a2", 49.8405, 24.0210, 20)]


def patch_fetch(monkeypatch, behaviour):
    calls = []

    async def fake(bbox, client=None):
        calls.append(bbox)
        return behaviour(bbox)

    monkeypatch.setattr(game, "fetch_items", fake)
    monkeypatch.setattr(game, "MOVE_DELAY", 0)
    return calls


def open_page(monkeypatch, behaviour=lambda bbox: ITEMS):
    calls = patch_fetch(monkeypatch, behaviour)
    auth_state.set_session("token", {"name": "Юрій", "email": "y@x.com", "points": 1500})
    ctx = Ctx()
    page = game.build(ctx)
    ctx.page.run_pending()
    return ctx, page, calls


def the_map(page) -> fm.Map:
    return find(page, fm.Map)[0]


def markers(page) -> list:
    layer = next(layer for layer in the_map(page).layers if isinstance(layer, fm.MarkerLayer))
    return layer.markers


def move_map(ctx, page, lat, lng, zoom=15):
    event = SimpleNamespace(coordinates=fm.MapLatitudeLongitude(lat, lng), camera=SimpleNamespace(zoom=zoom))
    the_map(page).on_position_change(event)
    ctx.page.run_pending()


def teardown_function():
    auth_state.clear()


def test_shows_map_with_osm_tiles_and_attribution(monkeypatch):
    _, page, _ = open_page(monkeypatch)
    layers = the_map(page).layers
    assert isinstance(layers[0], fm.TileLayer) and "openstreetmap" in layers[0].url_template
    assert any(isinstance(layer, fm.SimpleAttribution) for layer in layers)
    assert the_map(page).initial_center == fm.MapLatitudeLongitude(game.GAME_CENTER_LAT, game.GAME_CENTER_LNG)


def test_items_become_markers_with_points(monkeypatch):
    _, page, calls = open_page(monkeypatch)
    shown = markers(page)
    assert [(m.coordinates.latitude, m.coordinates.longitude) for m in shown] == [(49.8401, 24.0201),
                                                                                  (49.8405, 24.0210)]
    assert [m.content.content.value for m in shown] == ["+10", "+20"]
    assert "Предметів на карті: 2" in texts(page)
    assert len(calls) == 1 and calls[0].contains(game.GAME_CENTER_LAT, game.GAME_CENTER_LNG)


def test_shows_player_points(monkeypatch):
    _, page, _ = open_page(monkeypatch)
    assert "Ваші бали: 1 500" in texts(page)


def test_empty_area_hint(monkeypatch):
    _, page, _ = open_page(monkeypatch, lambda bbox: [])
    assert markers(page) == []
    assert "Тут предметів немає — пересуньте карту" in texts(page)


def test_moving_map_loads_items_for_new_area(monkeypatch):
    ctx, page, calls = open_page(monkeypatch, lambda bbox: [i for i in ITEMS if bbox.contains(i.latitude, i.longitude)])
    move_map(ctx, page, 50.4501, 30.5234)  # Київ - тут предметів немає

    assert len(calls) == 2
    assert calls[1].contains(50.4501, 30.5234) and not calls[1].contains(49.8401, 24.0201)
    assert markers(page) == []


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
    assert len(calls) == 2  # початкове завантаження + одне після зупинки карти
    assert calls[1].contains(49.85, 24.05) and not calls[1].contains(49.85, 24.03)


def test_error_shows_message_and_retry(monkeypatch):
    def failing(bbox):
        raise ApiError("Не вдалося звʼязатися із сервером")

    ctx, page, calls = open_page(monkeypatch, failing)
    assert "Не вдалося звʼязатися із сервером" in texts(page)

    monkeypatch.setattr(game, "fetch_items", lambda bbox, client=None: _items_async())
    retry = next(b for b in find(page, game.ft.TextButton) if b.content.value == "Повторити")
    run(retry.on_click(None))
    assert len(markers(page)) == 2
    assert "Не вдалося звʼязатися із сервером" not in texts(page)


async def _items_async():
    return ITEMS
