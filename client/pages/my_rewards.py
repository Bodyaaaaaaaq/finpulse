"""Мої призи (GD-5, ТЗ 7.8): заявки на обмін балів і їх статус.

REQUESTED - «Очікує видачі» (заявку створено), ISSUED - «Видано» (адміністратор позначив видачу).
"""
import flet as ft

from components.balance import format_points
from components.card import Card
from components.form import link_button, page_column
from components.header import Header
from components.loading_spinner import LoadingSpinner
from services.api_client import ApiError
from services.shop_service import fetch_my_rewards
from theme import MUTED, NEGATIVE, POSITIVE, PRIMARY

PENDING = "#E08A00"  # помаранчевий: заявка ще не видана


def format_date(moment) -> str:
    return moment.astimezone().strftime("%d.%m.%Y %H:%M") if moment else ""


def status_badge(request) -> ft.Control:
    color = POSITIVE if request.issued else PENDING
    return ft.Container(
        ft.Text(request.status_label, size=12, weight=ft.FontWeight.W_700, color="white"),
        bgcolor=color, border_radius=12, padding=ft.Padding(left=10, top=4, right=10, bottom=4),
    )


def request_card(request) -> ft.Control:
    icon = ft.Container(
        ft.Icon(ft.Icons.CARD_GIFTCARD, color="white", size=26),
        width=52, height=52, bgcolor=PRIMARY, border_radius=10, alignment=ft.Alignment.CENTER,
    )
    picture = (ft.Image(src=request.image_url, width=52, height=52, fit=ft.BoxFit.COVER, border_radius=10,
                        error_content=icon) if request.image_url else icon)
    return Card(ft.Row(
        [
            picture,
            ft.Column(
                [
                    ft.Text(request.title, size=16, weight=ft.FontWeight.W_700, max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(f"{format_points(request.cost_points)} балів · {format_date(request.created_at)}",
                            size=12, color=MUTED),
                ],
                spacing=2, expand=True,
            ),
            status_badge(request),
        ],
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    ), padding=12)


def build(ctx) -> ft.Control:
    state = {"requests": [], "loading": True, "error": ""}
    body = ft.Column(spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def refresh() -> None:
        render()
        ctx.page.update()

    async def load() -> None:
        state.update(loading=True, error="")
        refresh()
        try:
            state["requests"] = await fetch_my_rewards()
        except ApiError as e:
            state["error"] = e.message
        except Exception:
            state["error"] = "Сталася помилка"
        state["loading"] = False
        refresh()

    async def on_retry(e=None) -> None:
        await load()

    async def on_shop(e=None) -> None:
        await ctx.go("/shop")

    def render() -> None:
        if state["loading"]:
            body.controls = [LoadingSpinner()]
        elif state["error"]:
            body.controls = [ft.Text(state["error"], color=NEGATIVE, size=14),
                             ft.Row([link_button("Повторити", on_retry)], alignment=ft.MainAxisAlignment.CENTER)]
        elif not state["requests"]:
            body.controls = [Card(ft.Column(
                [ft.Text("Ви ще нічого не обміняли", color=MUTED), link_button("Перейти до магазину", on_shop)],
                spacing=4,
            ))]
        else:
            waiting = sum(1 for r in state["requests"] if not r.issued)
            summary = f"Заявок: {len(state['requests'])}, очікують видачі: {waiting}"
            body.controls = [ft.Text(summary, size=13, color=MUTED)] + [request_card(r) for r in state["requests"]]

    render()
    ctx.page.run_task(load)
    # Стрілка - іконкою, а не символом "←": у шрифті Flutter його може не бути (замість нього - квадратик)
    back = ft.TextButton(
        content=ft.Row([ft.Icon(ft.Icons.ARROW_BACK, color=PRIMARY, size=18),
                        ft.Text("До магазину", color=PRIMARY, weight=ft.FontWeight.W_600)], tight=True, spacing=6),
        on_click=on_shop,
    )
    return page_column(ctx, [
        Header("Мої призи"),
        ft.Row([back]),
        body,
    ])
