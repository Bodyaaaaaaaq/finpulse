"""Мінімальна адмін-панель (GD-6): видача заявок, призи, ручне розміщення предметів гри (ТЗ 4.4, 4.5).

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
from config import GAME_CENTER_LAT, GAME_CENTER_LNG
from services.admin_service import (fetch_requests, issue_request, parse_item_form, parse_reward_form,
                                    place_item, save_reward)
from services.api_client import ApiError
from services.shop_service import fetch_rewards
from state.auth_state import auth_state
from theme import MUTED, NEGATIVE, POSITIVE, PRIMARY


def section_title(text: str) -> ft.Text:
    return ft.Text(text, size=22, weight=ft.FontWeight.W_600)


def small_button(text: str, on_click) -> ft.Button:
    return ft.Button(content=text, on_click=on_click, height=36,
                     style=ft.ButtonStyle(bgcolor=PRIMARY, color="white", shape=ft.StadiumBorder()))


def build(ctx) -> ft.Control:
    if not auth_state.is_admin:
        return page_column(ctx, [Header("Адмін-панель"),
                                 Card(ft.Text("Немає доступу: сторінка лише для адміністраторів", color=MUTED))])

    state = {"requests": None, "rewards": None, "requests_error": "", "rewards_error": "", "message": ""}
    message = ft.Text(size=14, color=POSITIVE)
    requests_box = ft.Column(spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    rewards_box = ft.Column(spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    lat_field = text_field("Широта", keyboard_type=ft.KeyboardType.NUMBER)
    lng_field = text_field("Довгота", keyboard_type=ft.KeyboardType.NUMBER)
    points_field = text_field("Бали", keyboard_type=ft.KeyboardType.NUMBER)
    lat_field.value, lng_field.value, points_field.value = f"{GAME_CENTER_LAT:.6f}", f"{GAME_CENTER_LNG:.6f}", "10"
    item_error = error_text()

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

    async def load_all() -> None:
        state.update(requests=None, rewards=None, requests_error="", rewards_error="")
        await asyncio.gather(fetch_requests_state(), fetch_rewards_state())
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
    async def on_place(e=None) -> None:
        values, problem = parse_item_form(lat_field.value, lng_field.value, points_field.value)
        show_error(item_error, problem)
        if values is None:
            ctx.page.update()
            return
        try:
            await place_item(*values)
        except ApiError as err:
            show_error(item_error, err.message)
            ctx.page.update()
            return
        lat, lng, points = values
        say(f"Предмет на {points} балів розміщено: {lat:.6f}, {lng:.6f}")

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
        section_title("Розмістити предмет гри"),
        ft.Text("Предмет зʼявиться на карті одразу (крон GD-3 додає їх і сам, раз на годину).", size=12, color=MUTED),
        ft.Row([ft.Container(labeled("Широта", lat_field), expand=True),
                ft.Container(labeled("Довгота", lng_field), expand=True)]),
        labeled("Бали за предмет", points_field),
        item_error,
        primary_button("Розмістити", on_place),
    ])
