"""Гра «Пошук предметів на карті» (GD-1): карта на весь екран і мітки предметів у видимій області (ТЗ 7.7).

Після кожного переміщення карти (з паузою MOVE_DELAY) сторінка запитує предмети в новій області:
GET /game/items з bounding box, який рахує services/game_service.visible_bbox.
"""
import asyncio

import flet as ft
import flet_map as fm

from components.balance import format_points
from components.form import link_button, page_column
from components.header import Header
from components.map_marker import MapMarker
from config import GAME_CENTER_LAT, GAME_CENTER_LNG, GAME_ZOOM
from services.api_client import ApiError
from services.game_service import fetch_items, visible_bbox
from state.auth_state import auth_state
from theme import MUTED, NEGATIVE, PRIMARY

MOVE_DELAY = 0.4  # пауза після переміщення карти, щоб не слати запит на кожен кадр перетягування
TILES_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
APP_ID = "ua.finpulse.app"  # правила OpenStreetMap: додаток має себе назвати


def map_height(ctx) -> int:
    """Карта займає майже весь екран під заголовком і лічильником (мінімум 320 px)."""
    height = getattr(ctx.page, "height", None) or 760
    return max(320, int(height) - 230)


def map_width(ctx) -> int:
    return int(getattr(ctx.page, "width", None) or 390)


def build(ctx) -> ft.Control:
    state = {"center": (GAME_CENTER_LAT, GAME_CENTER_LNG), "zoom": GAME_ZOOM,
             "items": [], "loading": True, "error": "", "request": 0, "moves": 0}

    points_text = ft.Text(size=16, weight=ft.FontWeight.W_700, color=PRIMARY)
    status_text = ft.Text(size=13, color=MUTED)
    error_row = ft.Row(alignment=ft.MainAxisAlignment.CENTER, visible=False)
    markers = fm.MarkerLayer(markers=[])

    def refresh() -> None:
        render()
        ctx.page.update()

    async def load() -> None:
        state["request"] += 1
        mine = state["request"]
        state.update(loading=True, error="")
        refresh()
        lat, lng = state["center"]
        bbox = visible_bbox(lat, lng, state["zoom"], map_width(ctx), map_height(ctx))
        try:
            items, error = await fetch_items(bbox), ""
        except ApiError as e:
            items, error = None, e.message
        except Exception:
            items, error = None, "Сталася помилка"
        if mine != state["request"]:
            return  # карту вже пересунули далі - ця відповідь застаріла
        state.update(loading=False, error=error)
        if items is not None:
            state["items"] = items
        refresh()

    async def on_move(e) -> None:
        state["moves"] += 1
        mine = state["moves"]
        state["center"] = (e.coordinates.latitude, e.coordinates.longitude)
        state["zoom"] = e.camera.zoom
        await asyncio.sleep(MOVE_DELAY)
        if mine == state["moves"]:  # карта зупинилася
            await load()

    async def on_retry(e=None) -> None:
        await load()

    the_map = fm.Map(
        height=map_height(ctx),
        initial_center=fm.MapLatitudeLongitude(*state["center"]),
        initial_zoom=state["zoom"],
        min_zoom=3,
        max_zoom=19,
        on_position_change=lambda e: ctx.page.run_task(on_move, e),
        layers=[
            fm.TileLayer(url_template=TILES_URL, user_agent_package_name=APP_ID),
            markers,
            fm.SimpleAttribution(text="OpenStreetMap contributors"),  # знак © бібліотека додає сама
        ],
    )

    def render() -> None:
        points_text.value = f"Ваші бали: {format_points(auth_state.points)}"
        markers.markers = [MapMarker(item) for item in state["items"]]
        if state["loading"]:
            status_text.value = "Шукаємо предмети поруч…"
        elif state["items"]:
            status_text.value = f"Предметів на карті: {len(state['items'])}"
        else:
            status_text.value = "Тут предметів немає — пересуньте карту"
        error_row.visible = bool(state["error"])
        error_row.controls = [ft.Text(state["error"], color=NEGATIVE, size=14),
                              link_button("Повторити", on_retry)] if state["error"] else []

    render()
    ctx.page.run_task(load)
    return page_column(ctx, [
        Header("Гра"),
        ft.Row([points_text, status_text], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True),
        error_row,
        ft.Container(the_map, border_radius=ft.BorderRadius.all(15), clip_behavior=ft.ClipBehavior.ANTI_ALIAS),
    ])
