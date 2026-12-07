"""Сторінка гри «Знайди предмети» (GD-8): сцена, дотики, лічильники, помилки."""
from dataclasses import replace
from types import SimpleNamespace

import flet as ft

from pages import game
from services.api_client import ApiError
from services.scene_service import Category, ClickResult, FoundItem, Overlay, SceneState
from state.auth_state import auth_state
from tests.helpers import Ctx, find, run, texts

COIN = FoundItem("c1", "coin", 0.5, 0.5, 0.013, 0.02, 5)
KEY = FoundItem("k1", "key", 0.2, 0.3, 0.013, 0.02, 15)


def scene(found=(), total=3):
    cats = (Category("coin", "Монета", 2, sum(i.category == "coin" for i in found)),
            Category("key", "Ключ", 1, sum(i.category == "key" for i in found)))
    return SceneState(total, len(found), len(found) == total, cats, tuple(found))


def hit(item, total_points=155, found_count=1, total=3):
    return ClickResult(True, item, item.points, total_points, found_count, total, found_count == total)


MISS = ClickResult(False, None, 0, None, 0, 3, False)


def open_page(monkeypatch, state=None, click=None, load_error=None):
    clicks = []

    async def fake_fetch(client=None):
        if load_error:
            raise load_error
        return state or scene()

    async def fake_click(x, y, client=None):
        clicks.append((x, y))
        if isinstance(click, Exception):
            raise click
        return click or MISS

    monkeypatch.setattr(game, "fetch_scene", fake_fetch)
    monkeypatch.setattr(game, "send_click", fake_click)
    monkeypatch.setattr(game, "MISS_SECONDS", 0)
    auth_state.set_session("token", {"name": "Юрій", "email": "y@x.com", "points": 150})
    ctx = Ctx()
    page = game.build(ctx)
    ctx.page.run_pending()
    return ctx, page, clicks


def layers(page) -> ft.Stack:
    return find(page, ft.Stack)[0]


def tap(ctx, page, x, y):
    """Дотик у частках картинки (x, y від 0 до 1)."""
    sw, sh = game.scene_size(*game.view_size(ctx))
    event = SimpleNamespace(local_position=SimpleNamespace(x=x * sw, y=y * sh))
    run(find(page, ft.GestureDetector)[0].on_tap_down(event))


def rings(page):
    return [c for c in layers(page).controls if isinstance(c, ft.Container) and c.data not in (None, "miss")]


def misses(page):
    return [c for c in layers(page).controls if isinstance(c, ft.Container) and c.data == "miss"]


def teardown_function():
    auth_state.clear()


# --- Розмір сцени ---

def test_scene_fills_view_without_empty_strips():
    w, h = game.scene_size(390, 460)
    assert h == 460 and w > 390                      # вузький екран: сцену треба гортати вбік
    w, h = game.scene_size(1200, 300)
    assert w == 1200 and h > 300                     # широкий екран: сцена розтягується до ширини


# --- Завантаження й вигляд ---

def test_shows_scene_progress_and_panel(monkeypatch):
    _, page, _ = open_page(monkeypatch, scene([COIN]))
    shown = texts(page)
    assert "Знайдено: 1 з 3" in shown and "Ваші бали: 150" in shown
    assert "1/2" in shown and "0/1" in shown          # лічильники нижньої панелі
    assert len(rings(page)) == 1                      # знайдений предмет обведено
    viewer = find(page, ft.InteractiveViewer)[0]
    assert viewer.constrained is False and viewer.min_scale == 1 and viewer.max_scale == game.MAX_ZOOM


def test_manual_items_are_drawn_over_the_scene(monkeypatch):
    """Предмет, доданий адміном, відсутній на готовій картинці: клієнт малює спрайт його категорії."""
    state = replace(scene(), overlays=(Overlay("o1", "coin", 0.4, 0.6, 0.014, 0.027),))
    _, page, _ = open_page(monkeypatch, state=state)
    icons = [c for c in layers(page).controls if str(getattr(c, "data", "")).startswith("overlay:")]
    assert [i.src for i in icons] == ["/items/coin.png"]


def test_picture_uses_scene_asset(monkeypatch):
    _, page, _ = open_page(monkeypatch)
    assert find(page, ft.Image)[0].src == "/scenes/world.jpg"
    assert {i.src for i in find(page, ft.Image)} >= {"/scenes/world.jpg", "/items/coin.png", "/items/key.png"}


def test_load_error_shows_message_and_retry(monkeypatch):
    ctx, page, _ = open_page(monkeypatch, load_error=ApiError("Не вдалося звʼязатися із сервером"))
    assert "Не вдалося звʼязатися із сервером" in texts(page)
    assert "Повторити" in [t.content.value for t in find(page, ft.TextButton)]
    assert layers(page).controls == [find(page, ft.Image)[0]]  # лише картинка, без кіл і панелі


# --- Дотики ---

def test_tap_on_hidden_item_rings_it_and_updates_points(monkeypatch):
    ctx, page, clicks = open_page(monkeypatch, scene(), click=hit(KEY))
    tap(ctx, page, 0.2, 0.3)
    assert clicks and abs(clicks[0][0] - 0.2) < 1e-6 and abs(clicks[0][1] - 0.3) < 1e-6
    assert len(rings(page)) == 1
    shown = texts(page)
    assert "Знайдено: 1 з 3" in shown and "+15 балів!" in shown and "Ваші бали: 155" in shown
    assert "1/1" in shown                              # категорія «Ключ» виконана
    assert auth_state.points == 155


def test_tap_elsewhere_shows_temporary_miss_mark(monkeypatch):
    ctx, page, clicks = open_page(monkeypatch, scene(), click=MISS)
    tap(ctx, page, 0.9, 0.9)
    assert len(clicks) == 1 and len(misses(page)) == 1 and "Тут нічого немає" in texts(page)
    ctx.page.run_pending()                             # пауза MISS_SECONDS = 0 -> хрестик зникає
    assert misses(page) == []
    assert auth_state.points == 150


def test_tap_on_already_found_item_sends_nothing(monkeypatch):
    ctx, page, clicks = open_page(monkeypatch, scene([COIN]))
    tap(ctx, page, 0.5, 0.5)
    assert clicks == []


def test_tap_outside_picture_is_ignored(monkeypatch):
    ctx, page, clicks = open_page(monkeypatch)
    sw, sh = game.scene_size(*game.view_size(ctx))
    run(find(page, ft.GestureDetector)[0].on_tap_down(SimpleNamespace(local_position=SimpleNamespace(x=sw + 5, y=1))))
    assert clicks == []


def test_tap_server_error_is_shown(monkeypatch):
    ctx, page, _ = open_page(monkeypatch, scene(), click=ApiError("Сервер недоступний"))
    tap(ctx, page, 0.3, 0.3)
    assert "Сервер недоступний" in texts(page) and rings(page) == []


def test_last_item_completes_the_game(monkeypatch):
    almost = scene([COIN, FoundItem("c2", "coin", 0.7, 0.7, 0.013, 0.02, 5)])
    ctx, page, clicks = open_page(monkeypatch, almost, click=hit(KEY, found_count=3))
    tap(ctx, page, 0.2, 0.3)
    assert "Вітаємо! Ви знайшли всі предмети" in texts(page)
    tap(ctx, page, 0.9, 0.9)                           # після завершення дотики вже не надсилаються
    assert len(clicks) == 1
