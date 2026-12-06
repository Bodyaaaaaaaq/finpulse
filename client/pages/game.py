"""Гра «Пошук предметів на карті» (GD-1, GD-2, ТЗ 7.7).

GD-1: карта на весь екран і мітки предметів у видимій області. Після кожного переміщення карти
(з паузою MOVE_DELAY) сторінка запитує предмети в новій області: GET /game/items з bounding box.

GD-2: збір. Позиція гравця - з геолокації пристрою; якщо її немає (ПК без GPS, немає дозволу),
вмикається демо-режим: гравець стоїть у центрі карти й "ходить", пересуваючи карту.
Мітки ближче за 50 м - зелені; клік по такій мітці збирає предмет (POST /game/items/:id/collect),
показує "+N балів" і оновлює лічильник. По далекій мітці - підказка, скільки метрів лишилось.
"""
import asyncio

import flet as ft
import flet_map as fm
from components.balance import format_points
from components.form import link_button, page_column
from components.header import Header
from components.map_marker import MapMarker, player_marker
from config import GAME_CENTER_LAT, GAME_CENTER_LNG, GAME_ZOOM
from services.api_client import ApiError
from services.game_service import (
    COLLECT_RADIUS_M,
    collect_item,
    distance_m,
    fetch_items,
    visible_bbox,
)
from services.location_service import get_player_position
from state.auth_state import auth_state
from theme import MUTED, NEGATIVE, POSITIVE, PRIMARY

MOVE_DELAY = 0.4     # пауза після переміщення карти, щоб не слати запит на кожен кадр перетягування
TOAST_SECONDS = 1.6  # скільки показується "+N балів"
TILES_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
APP_ID = "ua.finpulse.app"  # правила OpenStreetMap: додаток має себе назвати


def map_height(ctx) -> int:
    """Карта займає майже весь екран під заголовком і лічильником (мінімум 320 px)."""
    height = getattr(ctx.page, "height", None) or 760
    return max(320, int(height) - 260)


def map_width(ctx) -> int:
    return int(getattr(ctx.page, "width", None) or 390)


def build(ctx) -> ft.Control:
    state = {"center": (GAME_CENTER_LAT, GAME_CENTER_LNG), "zoom": GAME_ZOOM,
             "gps": None,  # позиція з геолокації або None (демо-режим)
             "items": [], "loading": True, "error": "", "notice": "", "busy": None,
             "request": 0, "moves": 0, "toasts": 0}

    points_text = ft.Text(size=16, weight=ft.FontWeight.W_700, color=PRIMARY)
    status_text = ft.Text(size=13, color=MUTED)
    mode_text = ft.Text(size=12, color=MUTED)
    notice_text = ft.Text(size=14)
    error_row = ft.Row(alignment=ft.MainAxisAlignment.CENTER, visible=False)
    toast_text = ft.Text(size=22, weight=ft.FontWeight.W_800, color="white")
    toast = ft.Container(
        toast_text, bgcolor=POSITIVE, border_radius=24,
        padding=ft.Padding(left=20, top=10, right=20, bottom=10),
        opacity=0, animate_opacity=ft.Animation(300, ft.AnimationCurve.EASE_OUT),
    )
    markers = fm.MarkerLayer(markers=[])

    def player() -> tuple[float, float]:
        """Де зараз гравець: GPS або (демо-режим) центр карти."""
        return state["gps"] or state["center"]

    def is_near(item) -> bool:
        return distance_m(*player(), item.latitude, item.longitude) <= COLLECT_RADIUS_M

    def refresh() -> None:
        render()
        ctx.page.update()

    # ---- завантаження предметів (GD-1) ----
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
        if state["gps"] is None:
            refresh()  # демо-режим: гравець "іде" разом із центром карти, мітки перефарбовуються
        await asyncio.sleep(MOVE_DELAY)
        if mine == state["moves"]:  # карта зупинилася
            await load()

    async def on_retry(e=None) -> None:
        await load()

    # ---- позиція гравця (GD-2) ----
    async def locate() -> None:
        position = await get_player_position()
        if position is None:
            return  # лишаємося в демо-режимі
        state["gps"] = position
        state["center"] = position
        try:
            await the_map.center_on(fm.MapLatitudeLongitude(*position), state["zoom"])
        except Exception:
            pass  # карта ще не на екрані - її центр і так оновиться під час завантаження
        await load()

    # ---- збір (GD-2) ----
    async def show_toast(message: str) -> None:
        state["toasts"] += 1
        mine = state["toasts"]
        toast_text.value, toast.opacity = message, 1
        ctx.page.update()
        await asyncio.sleep(TOAST_SECONDS)
        if mine == state["toasts"]:
            toast.opacity = 0
            ctx.page.update()

    def forget(item) -> None:
        state["items"] = [i for i in state["items"] if i.id != item.id]

    async def on_collect(item) -> None:
        if state["busy"]:
            return  # уже збираємо предмет - не шлемо подвійних запитів
        if all(i.id != item.id for i in state["items"]):
            return  # повторний клік по щойно зібраному предмету (мітка ще не встигла зникнути)
        distance = distance_m(*player(), item.latitude, item.longitude)
        if distance > COLLECT_RADIUS_M:
            state["notice"] = f"Підійдіть ближче: до предмета {round(distance)} м (треба до {COLLECT_RADIUS_M} м)"
            refresh()
            return

        state.update(busy=item.id, notice="")
        refresh()
        try:
            result = await collect_item(item.id, *player())
        except ApiError as e:
            state["busy"] = None
            if e.status == 409:
                forget(item)
                state["notice"] = "Цей предмет уже зібрав інший гравець"
            elif e.status == 404:
                forget(item)
                state["notice"] = "Предмет зник з карти"
            else:
                state["notice"] = e.message
            refresh()
            return
        except Exception:
            state.update(busy=None, notice="Сталася помилка")
            refresh()
            return

        state["busy"] = None
        forget(item)
        auth_state.set_user({**(auth_state.user or {}), "points": result.total_points})
        refresh()
        await show_toast(f"+{result.points_earned} балів!")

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
        # Гравець - першим, тобто під мітками: інакше він закриває предмет поруч, по якому треба натиснути
        markers.markers = [player_marker(*player())] + [
            MapMarker(item, on_click=lambda e, i=item: ctx.page.run_task(on_collect, i), near=is_near(item))
            for item in state["items"]
        ]

        if state["loading"]:
            status_text.value = "Шукаємо предмети поруч…"
        elif state["items"]:
            near = sum(1 for item in state["items"] if is_near(item))
            status_text.value = f"Предметів на карті: {len(state['items'])}, поруч: {near}"
        else:
            status_text.value = "Тут предметів немає — пересуньте карту"

        mode_text.value = ("Ваше місцезнаходження визначено" if state["gps"] else
                           "Демо-режим: ви — у центрі карти. Пересуньте карту до зеленої мітки й натисніть на неї")
        if state["busy"]:
            notice_text.value, notice_text.color = "Збираємо…", MUTED
        else:
            notice_text.value, notice_text.color = state["notice"], NEGATIVE
        notice_text.visible = bool(notice_text.value)

        error_row.visible = bool(state["error"])
        error_row.controls = [ft.Text(state["error"], color=NEGATIVE, size=14),
                              link_button("Повторити", on_retry)] if state["error"] else []

    render()
    ctx.page.run_task(load)
    ctx.page.run_task(locate)
    return page_column(ctx, [
        Header("Гра"),
        ft.Row([points_text, status_text], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True),
        mode_text,
        notice_text,
        error_row,
        ft.Stack(
            [
                ft.Container(the_map, border_radius=ft.BorderRadius.all(15),
                             clip_behavior=ft.ClipBehavior.ANTI_ALIAS),
                ft.Container(toast, alignment=ft.Alignment.TOP_CENTER, padding=ft.Padding.only(top=16)),
            ],
        ),
    ])
