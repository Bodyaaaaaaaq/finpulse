"""Магазин (GD-4, ТЗ 7.8): сітка призів, обмін балів на приз з підтвердженням (ТЗ 7.10).

Кнопка «Обміняти» неактивна, якщо бракує балів або приз закінчився. Після обміну баланс
оновлюється одразу (сервер повертає totalPoints), а заявка з'являється в «Мої призи».
"""
from dataclasses import replace

import flet as ft
from components.balance import format_points
from components.card import Card
from components.form import (
    error_text,
    link_button,
    page_column,
    primary_button,
    show_error,
)
from components.header import Header
from components.loading_spinner import LoadingSpinner
from services.api_client import ApiError
from services.shop_service import exchange_reward, fetch_rewards
from state.auth_state import auth_state
from theme import MUTED, NEGATIVE, POSITIVE, PRIMARY

IMAGE_HEIGHT = 110


def reward_image(reward) -> ft.Control:
    tile = ft.Container(
        ft.Icon(ft.Icons.CARD_GIFTCARD, size=40, color="white"),
        height=IMAGE_HEIGHT, bgcolor=PRIMARY, border_radius=10, alignment=ft.Alignment.CENTER,
    )
    if not reward.image_url:
        return tile
    return ft.Image(src=reward.image_url, height=IMAGE_HEIGHT, fit=ft.BoxFit.COVER, border_radius=10,
                    error_content=tile)


def stock_label(reward) -> ft.Text:
    if reward.stock == 0:
        return ft.Text("Немає в наявності", size=12, color=NEGATIVE)
    return ft.Text(f"Залишилось: {reward.stock}", size=12, color=MUTED)


def build(ctx) -> ft.Control:
    state = {"rewards": [], "loading": True, "error": "", "success": ""}
    balance_text = ft.Text(size=16, weight=ft.FontWeight.W_700, color=PRIMARY)
    success_text = ft.Text(size=14, color=POSITIVE)
    body = ft.Column(spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def refresh() -> None:
        render()
        ctx.page.update()

    async def load() -> None:
        state.update(loading=True, error="")
        refresh()
        try:
            state["rewards"] = await fetch_rewards()
        except ApiError as e:
            state["error"] = e.message
        except Exception:
            state["error"] = "Сталася помилка"
        state["loading"] = False
        refresh()

    async def on_retry(e=None) -> None:
        await load()

    async def on_my_rewards(e=None) -> None:
        await ctx.go("/shop/my-rewards")

    async def on_exchange(reward) -> None:
        """Підтвердження перед обміном (ТЗ 7.10)."""
        dialog_error = error_text()
        confirm = ft.TextButton(content=ft.Text("Обміняти", color=PRIMARY, weight=ft.FontWeight.W_700))

        async def on_cancel(e=None) -> None:
            ctx.page.pop_dialog()

        async def on_confirm(e=None) -> None:
            confirm.disabled = True
            show_error(dialog_error, "")
            ctx.page.update()
            try:
                result = await exchange_reward(reward.id)
            except ApiError as err:
                show_error(dialog_error, err.message)
                confirm.disabled = False
                ctx.page.update()
                if err.status in (400, 404):
                    ctx.page.run_task(load)  # залишок чи баланс змінились - оновлюємо список
                return
            except Exception:
                show_error(dialog_error, "Сталася помилка")
                confirm.disabled = False
                ctx.page.update()
                return
            ctx.page.pop_dialog()
            auth_state.set_user({**(auth_state.user or {}), "points": result.total_points})
            state["rewards"] = [replace(r, stock=r.stock - 1) if r.id == reward.id else r for r in state["rewards"]]
            state["success"] = f"Заявку на «{reward.title}» створено. Статус — у «Мої призи»"
            refresh()

        confirm.on_click = on_confirm
        ctx.page.show_dialog(ft.AlertDialog(
            modal=True,
            title=ft.Text("Обміняти бали?"),
            content=ft.Column(
                [
                    ft.Text(f"«{reward.title}» за {format_points(reward.cost_points)} балів."),
                    ft.Text(f"Після обміну залишиться "
                            f"{format_points(auth_state.points - reward.cost_points)} балів.", color=MUTED),
                    dialog_error,
                ],
                tight=True, spacing=12,
            ),
            actions=[ft.TextButton(content="Скасувати", on_click=on_cancel), confirm],
        ))

    def reward_card(reward) -> ft.Control:
        button = primary_button("Обміняти", lambda e, r=reward: ctx.page.run_task(on_exchange, r))
        button.disabled = not reward.can_exchange(auth_state.points)
        missing = reward.missing_points(auth_state.points)
        hint = f"Бракує {format_points(missing)} балів" if reward.stock and missing else ""
        return ft.Container(
            Card(ft.Column(
                [
                    reward_image(reward),
                    ft.Text(reward.title, size=16, weight=ft.FontWeight.W_700, max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(f"{format_points(reward.cost_points)} балів", size=15, weight=ft.FontWeight.W_600,
                            color=PRIMARY),
                    stock_label(reward),
                    button,
                    ft.Text(hint, size=12, color=MUTED, visible=bool(hint)),
                ],
                spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ), padding=12),
            col={"xs": 6, "md": 4, "xl": 3},
        )

    def render() -> None:
        balance_text.value = f"Ваші бали: {format_points(auth_state.points)}"
        success_text.value = state["success"]
        success_text.visible = bool(state["success"])
        if state["loading"]:
            body.controls = [LoadingSpinner()]
        elif state["error"]:
            body.controls = [ft.Text(state["error"], color=NEGATIVE, size=14),
                             ft.Row([link_button("Повторити", on_retry)], alignment=ft.MainAxisAlignment.CENTER)]
        elif not state["rewards"]:
            body.controls = [Card(ft.Text("Призів поки немає", color=MUTED))]
        else:
            body.controls = [ft.ResponsiveRow([reward_card(r) for r in state["rewards"]], spacing=12, run_spacing=12)]

    render()
    ctx.page.run_task(load)
    return page_column(ctx, [
        Header("Магазин"),
        ft.Row([balance_text, link_button("Мої призи", on_my_rewards)],
               alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        success_text,
        body,
    ])
