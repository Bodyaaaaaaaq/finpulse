"""Мінімальна адмін-панель (GD-6): видача заявок, призи, предмети гри «Знайди предмети» (ТЗ 4.4, 4.5).

Видно лише адміністраторам (auth_state.is_admin). Права однаково перевіряє сервер: інакше 403.
"""
import asyncio

import flet as ft

from components.balance import format_points
from components.card import Card
from components.form import (error_text, labeled, link_button, page_column, primary_button, show_error,
                             text_field)
from components.header import Header
from components.loading_spinner import LoadingSpinner
from services.admin_service import (add_item, delete_item, fetch_items, fetch_requests, issue_request,
                                    parse_points, parse_reward_form, save_reward)
from services.api_client import ApiError
from services.scene_service import SCENE_ASPECT, SCENE_SRC, fetch_scene
from services.shop_service import fetch_rewards
from state.auth_state import auth_state
from theme import MUTED, NEGATIVE, POSITIVE, PRIMARY

SIDE_PADDING = 38      # відступи сторінки (router.py)
RAIL_WIDTH = 220       # бічна панель навігації на десктопі
PICK_RADIUS_PX = 12    # торкання ближче за стільки пікселів до наявного предмета вибирає його
MAX_ZOOM = 6


def section_title(text: str) -> ft.Text:
    return ft.Text(text, size=22, weight=ft.FontWeight.W_600)


def small_button(text: str, on_click) -> ft.Button:
    return ft.Button(content=text, on_click=on_click, height=36,
                     style=ft.ButtonStyle(bgcolor=PRIMARY, color="white", shape=ft.StadiumBorder()))


def picture_width(ctx) -> float:
    page = ctx.page
    wide = RAIL_WIDTH if getattr(ctx, "is_wide", False) else 0
    return max(240, (getattr(page, "width", None) or 390) - SIDE_PADDING - wide)


def build(ctx) -> ft.Control:
    if not auth_state.is_admin:
        return page_column(ctx, [Header("Адмін-панель"),
                                 Card(ft.Text("Немає доступу: сторінка лише для адміністраторів", color=MUTED))])

    state = {"requests": None, "rewards": None, "requests_error": "", "rewards_error": "", "message": "",
             "items": None, "categories": [], "items_error": "",
             "spot": None,       # (x, y) - обране місце для нового предмета, частки картинки
             "selected": None}   # id наявного предмета, вибраного для видалення
    pw = picture_width(ctx)
    ph = pw / SCENE_ASPECT
    message = ft.Text(size=14, color=POSITIVE)
    requests_box = ft.Column(spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    rewards_box = ft.Column(spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    category_dd = ft.Dropdown(hint_text="Категорія", filled=True, text_size=16, menu_height=320)
    points_field = text_field("Бали (порожньо - за категорією)", keyboard_type=ft.KeyboardType.NUMBER)
    item_error = error_text()
    item_info = ft.Text(size=13, color=MUTED)
    layers = ft.Stack([ft.Image(src=SCENE_SRC, width=pw, height=ph, fit=ft.BoxFit.FILL, gapless_playback=True)],
                      width=pw, height=ph)
    delete_button = ft.Button(content="Видалити предмет", height=40, visible=False,
                              style=ft.ButtonStyle(bgcolor=NEGATIVE, color="white", shape=ft.StadiumBorder()))

    def refresh() -> None:
        render()
        ctx.page.update()

    def say(text: str) -> None:
        state["message"] = text
        refresh()

    # ---- завантаження ----
    # Обидва списки вантажимо разом і оновлюємо сторінку один раз: окремі паралельні завантаження
    # давали серію накладених оновлень, і Flet іноді малював текст поверх старого (видно в браузері).
    async def fetch_requests_state() -> None:
        try:
            state["requests"] = await fetch_requests("REQUESTED")
        except ApiError as e:
            state.update(requests=[], requests_error=e.message)

    async def fetch_rewards_state() -> None:
        try:
            state["rewards"] = await fetch_rewards()
        except ApiError as e:
            state.update(rewards=[], rewards_error=e.message)

    async def fetch_items_state() -> None:
        try:
            state["items"] = await fetch_items()
            state["categories"] = (await fetch_scene()).categories
        except ApiError as e:
            state.update(items=[], items_error=e.message)

    async def load_all() -> None:
        state.update(requests=None, rewards=None, requests_error="", rewards_error="", items_error="")
        await asyncio.gather(fetch_requests_state(), fetch_rewards_state(), fetch_items_state())
        refresh()

    async def load_requests() -> None:
        state["requests_error"] = ""
        await fetch_requests_state()
        refresh()

    async def load_rewards() -> None:
        state["rewards_error"] = ""
        await fetch_rewards_state()
        refresh()

    # ---- заявки ----

    async def on_issue(request) -> None:
        try:
            await issue_request(request.id)
        except ApiError as e:
            if e.status in (404, 409):
                await load_requests()  # хтось уже видав - показуємо актуальний список
            state["requests_error"] = e.message  # після оновлення, інакше воно стерло б повідомлення
            refresh()
            return
        state["requests"] = [r for r in state["requests"] if r.id != request.id]
        say(f"Видано «{request.reward_title}»: {request.user_name or request.user_email}")

    def request_row(request) -> ft.Control:
        when = request.created_at.astimezone().strftime("%d.%m.%Y %H:%M") if request.created_at else ""
        return Card(ft.Row([
            ft.Column([
                ft.Text(request.reward_title, weight=ft.FontWeight.W_700),
                ft.Text(request.user_name, size=12, color=MUTED),
                # Email окремим рядком і без переносу посередині (довгий - обрізається з "…")
                ft.Text(request.user_email, size=12, color=MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ft.Text(f"{format_points(request.cost_points)} балів · {when}", size=12, color=MUTED),
            ], spacing=2, expand=True),
            small_button("Видати", lambda e, r=request: ctx.page.run_task(on_issue, r)),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER), padding=12)

    # ---- призи ----
    def open_reward_dialog(reward=None) -> None:
        """Створення (reward=None) або зміна призу."""
        title = text_field("Назва")
        description = text_field("Опис")
        cost = text_field("Вартість, балів", keyboard_type=ft.KeyboardType.NUMBER)
        stock = text_field("Залишок, шт.", keyboard_type=ft.KeyboardType.NUMBER)
        image = text_field("Посилання на зображення (необовʼязково)")
        if reward is not None:
            title.value, description.value = reward.title, reward.description
            cost.value, stock.value, image.value = str(reward.cost_points), str(reward.stock), reward.image_url or ""
        dialog_error = error_text()
        save = ft.TextButton(content=ft.Text("Зберегти", color=PRIMARY, weight=ft.FontWeight.W_700))

        async def on_cancel(e=None) -> None:
            ctx.page.pop_dialog()

        async def on_save(e=None) -> None:
            fields, problem = parse_reward_form(title.value, description.value, cost.value, stock.value, image.value)
            if problem:
                show_error(dialog_error, problem)
                ctx.page.update()
                return
            save.disabled = True
            show_error(dialog_error, "")
            ctx.page.update()
            try:
                saved = await save_reward(fields, None if reward is None else reward.id)
            except ApiError as err:
                show_error(dialog_error, err.message)
                save.disabled = False
                ctx.page.update()
                return
            ctx.page.pop_dialog()
            state["message"] = f"Приз «{saved.title}» {'додано' if reward is None else 'збережено'}"
            await load_rewards()

        save.on_click = on_save
        ctx.page.show_dialog(ft.AlertDialog(
            modal=True,
            title=ft.Text("Новий приз" if reward is None else "Змінити приз"),
            content=ft.Column([title, description, cost, stock, image, dialog_error], tight=True, spacing=10),
            actions=[ft.TextButton(content="Скасувати", on_click=on_cancel), save],
        ))

    def reward_row(reward) -> ft.Control:
        stock_color = NEGATIVE if reward.stock == 0 else MUTED
        return Card(ft.Row([
            ft.Column([
                ft.Text(reward.title, weight=ft.FontWeight.W_700),
                ft.Text(f"{format_points(reward.cost_points)} балів · залишок {reward.stock}", size=12,
                        color=stock_color),
            ], spacing=2, expand=True),
            small_button("Змінити", lambda e, r=reward: open_reward_dialog(r)),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER), padding=12)

    # ---- предмети гри ----
    def item_at(x: float, y: float):
        """Наявний предмет під точкою торкання (за відстанню в пікселях картинки) або None."""
        best, best_dist = None, PICK_RADIUS_PX
        for item in state["items"] or []:
            dist = ((x - item.x) ** 2 * pw * pw + (y - item.y) ** 2 * ph * ph) ** 0.5
            if dist <= best_dist:
                best, best_dist = item, dist
        return best

    def on_pick(e) -> None:
        if state["items"] is None or e.local_position is None:
            return
        x, y = e.local_position.x / pw, e.local_position.y / ph
        if not (0 <= x <= 1 and 0 <= y <= 1):
            return
        hit = item_at(x, y)
        state.update(selected=hit.id if hit else None, spot=None if hit else (x, y))
        show_error(item_error, "")
        refresh()

    def selected_item():
        return next((i for i in state["items"] or [] if i.id == state["selected"]), None)

    async def on_place(e=None) -> None:
        if state["spot"] is None:
            show_error(item_error, "Торкніться картинки, щоб вибрати місце для предмета")
            ctx.page.update()
            return
        if not category_dd.value:
            show_error(item_error, "Оберіть категорію предмета")
            ctx.page.update()
            return
        points, problem = parse_points(points_field.value)
        show_error(item_error, problem)
        if problem:
            ctx.page.update()
            return
        x, y = state["spot"]
        try:
            item = await add_item(category_dd.value, x, y, points)
        except ApiError as err:
            show_error(item_error, err.message)
            ctx.page.update()
            return
        state["items"] = state["items"] + [item]
        state["spot"] = None
        say(f"Предмет «{item.label}» (+{item.points}) розміщено")

    async def on_delete(e=None) -> None:
        item = selected_item()
        if item is None:
            return
        try:
            await delete_item(item.id)
        except ApiError as err:
            if err.status == 404:  # уже прибрав інший адмін
                state["items"] = [i for i in state["items"] if i.id != item.id]
                state["selected"] = None
            show_error(item_error, err.message)
            refresh()
            return
        state["items"] = [i for i in state["items"] if i.id != item.id]
        state["selected"] = None
        say(f"Предмет «{item.label}» видалено")

    def dot(item) -> ft.Control:
        chosen = item.id == state["selected"]
        radius = 8 if chosen else 5
        return ft.Container(left=item.x * pw - radius, top=item.y * ph - radius, width=radius * 2, height=radius * 2,
                            bgcolor=NEGATIVE if chosen else "#FFD54F", border=ft.Border.all(2, "white"),
                            border_radius=radius, data=item.id)

    def spot_mark(x: float, y: float) -> ft.Control:
        return ft.Container(left=x * pw - 11, top=y * ph - 11, width=22, height=22,
                            border=ft.Border.all(3, PRIMARY), border_radius=11, data="spot")

    def render_items() -> None:
        items = state["items"]
        category_dd.options = [ft.DropdownOption(key=c.key, text=c.label) for c in state["categories"]]
        marks = [dot(i) for i in items or []]
        if state["spot"] is not None:
            marks.append(spot_mark(*state["spot"]))
        layers.controls = [layers.controls[0], *marks]
        chosen = selected_item()
        delete_button.visible = chosen is not None
        if items is None:
            item_info.value = "Завантаження предметів…"
        elif chosen is not None:
            item_info.value = (f"Вибрано: {chosen.label}, +{chosen.points} балів, знайшли гравців: "
                               f"{chosen.found_count}")
        elif state["spot"] is not None:
            item_info.value = "Місце вибрано: оберіть категорію й натисніть «Розмістити»"
        else:
            item_info.value = (f"Предметів на сцені: {len(items)}. Торкніться картинки - вибрати місце для нового; "
                               f"торкніться жовтої точки - вибрати наявний предмет")
        if state["items_error"]:
            item_info.value = state["items_error"]

    def render() -> None:
        message.value = state["message"]
        message.visible = bool(state["message"])

        if state["requests"] is None:
            requests_box.controls = [LoadingSpinner()]
        else:
            rows = [request_row(r) for r in state["requests"]]
            if not rows and not state["requests_error"]:
                rows = [Card(ft.Text("Нових заявок немає", color=MUTED))]
            if state["requests_error"]:
                rows.insert(0, ft.Text(state["requests_error"], color=NEGATIVE, size=14))
            requests_box.controls = rows

        render_items()

        if state["rewards"] is None:
            rewards_box.controls = [LoadingSpinner()]
        else:
            rows = [reward_row(r) for r in state["rewards"]]
            if not rows and not state["rewards_error"]:
                rows = [Card(ft.Text("Призів ще немає", color=MUTED))]
            if state["rewards_error"]:
                rows.insert(0, ft.Text(state["rewards_error"], color=NEGATIVE, size=14))
            rewards_box.controls = rows

    async def on_refresh(e=None) -> None:
        state["message"] = ""
        refresh()
        await load_all()

    delete_button.on_click = on_delete
    viewer = ft.InteractiveViewer(
        content=ft.GestureDetector(layers, on_tap_down=on_pick), constrained=False, min_scale=1, max_scale=MAX_ZOOM,
        boundary_margin=ft.Margin.all(0), width=pw, height=ph,
    )
    render()
    ctx.page.run_task(load_all)
    return page_column(ctx, [
        ft.Row([Header("Адмін-панель"), link_button("Оновити", on_refresh)],
               alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        message,
        section_title("Заявки на видачу"),
        requests_box,
        ft.Row([section_title("Призи"), small_button("Додати приз", lambda e: open_reward_dialog())],
               alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        rewards_box,
        section_title("Предмети гри"),
        ft.Text("Гра «Знайди предмети»: нові предмети одразу зʼявляються в усіх гравців.", size=12, color=MUTED),
        viewer,
        item_info,
        delete_button,
        labeled("Категорія нового предмета", category_dd),
        labeled("Бали за предмет", points_field),
        item_error,
        primary_button("Розмістити", on_place),
    ])
