"""Гра «Знайди предмети» (GD-8): велика намальована сцена з прихованими предметами (ТЗ 4.3, 7.7).

Сцену можна рухати й масштабувати (InteractiveViewer). Торкання надсилає серверу частку ширини й висоти
картинки; сервер сам каже, чи влучив гравець у предмет, тому координат шуканих предметів у клієнті немає.
Знайдений предмет обводиться зеленим колом, внизу — панель категорій із лічильниками.
"""
import asyncio

import flet as ft

from components.balance import format_points
from components.form import link_button
from components.header import Header
from components.item_panel import ItemPanel
from components.loading_spinner import LoadingSpinner
from services.api_client import ApiError
from services.scene_service import SCENE_ASPECT, SCENE_SRC, apply_find, fetch_scene, hits_found, send_click
from state.auth_state import auth_state
from theme import MUTED, NEGATIVE, POSITIVE, PRIMARY

MISS_SECONDS = 0.6          # як довго видно червоний хрестик «тут нічого немає»
MAX_ZOOM = 6
NON_VIEW_HEIGHT = 330       # заголовок, лічильники й нижня панель: решту висоти займає сцена
SIDE_PADDING = 38           # відступи сторінки (router.py)
RAIL_WIDTH = 220            # бічна панель навігації на десктопі


def scene_size(view_w: float, view_h: float) -> tuple[float, float]:
    """Розмір картинки в точках екрана: по висоті вікна, але не вужча за саме вікно (без порожніх смуг)."""
    width, height = view_h * SCENE_ASPECT, view_h
    if width < view_w:
        width, height = view_w, view_w / SCENE_ASPECT
    return width, height


def view_size(ctx) -> tuple[float, float]:
    page = ctx.page
    width = (getattr(page, "width", None) or 390) - SIDE_PADDING - (RAIL_WIDTH if getattr(ctx, "is_wide", False) else 0)
    height = max(280, (getattr(page, "height", None) or 760) - NON_VIEW_HEIGHT)
    return max(240, width), height


def build(ctx) -> ft.Control:
    view_w, view_h = view_size(ctx)
    sw, sh = scene_size(view_w, view_h)
    state = {"scene": None, "loading": True, "error": "", "message": "", "misses": []}

    points_text = ft.Text(size=16, weight=ft.FontWeight.W_700, color=PRIMARY)
    status_text = ft.Text(size=14, weight=ft.FontWeight.W_600)
    message_text = ft.Text(size=13, color=MUTED)
    error_row = ft.Row(alignment=ft.MainAxisAlignment.CENTER, visible=False)
    panel_slot = ft.Container()
    picture = ft.Image(src=SCENE_SRC, width=sw, height=sh, fit=ft.BoxFit.FILL, gapless_playback=True)
    layers = ft.Stack([picture], width=sw, height=sh)
    spinner = LoadingSpinner("Завантаження гри…")

    def refresh() -> None:
        render()
        ctx.page.update()

    def ring(item) -> ft.Control:
        radius = max(item.w * sw, item.h * sh) / 2 + 7
        return ft.Container(left=item.x * sw - radius, top=item.y * sh - radius, width=radius * 2, height=radius * 2,
                            border=ft.Border.all(3, POSITIVE), border_radius=radius, data=item.id)

    def icon(overlay) -> ft.Control:
        """Предмет, доданий адміном, малюється спрайтом категорії поверх сцени (на готовій картинці його немає)."""
        w, h = overlay.w * sw, overlay.h * sh
        return ft.Image(src=f"/items/{overlay.category}.png", left=overlay.x * sw - w / 2, top=overlay.y * sh - h / 2,
                        width=w, height=h, fit=ft.BoxFit.CONTAIN, data=f"overlay:{overlay.id}")

    def miss_mark(x: float, y: float) -> ft.Control:
        return ft.Container(
            ft.Icon(ft.Icons.CLOSE, color=NEGATIVE, size=26), left=x * sw - 13, top=y * sh - 13, width=26, height=26,
            data="miss")

    def render() -> None:
        scene = state["scene"]
        points_text.value = f"Ваші бали: {format_points(auth_state.points)}"
        spinner.visible = state["loading"] and scene is None
        error_row.visible = bool(state["error"])
        error_row.controls = [ft.Text(state["error"], color=NEGATIVE, size=14),
                              link_button("Повторити", on_retry)] if state["error"] else []
        if scene is None:
            status_text.value, status_text.color = "", MUTED
            panel_slot.content = None
            layers.controls = [picture]
            message_text.value = ""
            return
        if scene.completed:
            status_text.value, status_text.color = "Вітаємо! Ви знайшли всі предмети", POSITIVE
        else:
            status_text.value, status_text.color = f"Знайдено: {scene.found_count} з {scene.total_items}", "black"
        message_text.value = state["message"]
        panel_slot.content = ItemPanel(scene.categories)
        layers.controls = [picture, *[icon(o) for o in scene.overlays], *[ring(i) for i in scene.found], *[miss_mark(x, y) for x, y in state["misses"]]]

    async def load() -> None:
        state.update(loading=True, error="")
        refresh()
        try:
            scene, error = await fetch_scene(), ""
        except ApiError as e:
            scene, error = None, e.message
        except Exception:
            scene, error = None, "Сталася помилка"
        state.update(loading=False, error=error)
        if scene is not None:
            state["scene"] = scene
        refresh()

    async def on_retry(e=None) -> None:
        await load()

    async def hide_miss(mark: tuple) -> None:
        await asyncio.sleep(MISS_SECONDS)
        if mark in state["misses"]:
            state["misses"].remove(mark)
            refresh()

    async def on_tap(e) -> None:
        scene = state["scene"]
        if scene is None or scene.completed or e.local_position is None:
            return
        x, y = e.local_position.x / sw, e.local_position.y / sh
        if not (0 <= x <= 1 and 0 <= y <= 1) or hits_found(scene, x, y):
            return
        try:
            result = await send_click(x, y)
        except ApiError as err:
            state["message"] = err.message
            refresh()
            return
        except Exception:
            state["message"] = "Не вдалося надіслати дотик"
            refresh()
            return
        if result.found:
            state["scene"] = apply_find(state["scene"], result)
            state["message"] = f"+{result.points_earned} балів!"
            if result.total_points is not None:
                auth_state.set_user({**(auth_state.user or {}), "points": result.total_points})
            refresh()
            return
        mark = (x, y)
        state["message"] = "Тут нічого немає"
        state["misses"].append(mark)
        refresh()
        ctx.page.run_task(hide_miss, mark)

    viewer = ft.InteractiveViewer(
        content=ft.GestureDetector(layers, on_tap_down=on_tap),
        constrained=False,
        min_scale=1,
        max_scale=MAX_ZOOM,
        boundary_margin=ft.Margin.all(0),
        width=view_w,
        height=min(view_h, sh),
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
    )

    render()
    ctx.page.run_task(load)
    return ft.Column(
        [
            Header("Гра"),
            ft.Row([status_text, points_text], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True),
            error_row,
            spinner,
            ft.Container(viewer, border_radius=ft.BorderRadius.all(15), clip_behavior=ft.ClipBehavior.ANTI_ALIAS),
            message_text,
            panel_slot,
        ],
        spacing=10,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
