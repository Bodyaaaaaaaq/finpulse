import flet as ft

from components.balance import balance_card
from components.card import Card
from components.header import Header
from state.auth_state import auth_state
from theme import NEGATIVE

# (маршрут, назва, іконка) — розділи, які на мобільному ховаються під вкладку «Інше».
MENU = [
    ("/profile", "Профіль", ft.Icons.PERSON_OUTLINE),
    ("/game", "Гра «Знайди предмети»", ft.Icons.SPORTS_ESPORTS_OUTLINED),
    ("/shop", "Магазин", ft.Icons.STOREFRONT_OUTLINED),
    ("/shop/my-rewards", "Мої призи", ft.Icons.CARD_GIFTCARD_OUTLINED),
]

# Показується лише адміністраторам
ADMIN_ITEM = ("/admin", "Адмін-панель", ft.Icons.ADMIN_PANEL_SETTINGS_OUTLINED)


def build(ctx) -> ft.Control:
    def make_handler(route: str):
        async def handler(e: ft.Event[ft.ListTile]) -> None:
            await ctx.go(route)
        return handler

    async def on_logout(e: ft.Event[ft.Button]) -> None:
        await ctx.logout()

    items = [
        Card(
            ft.ListTile(
                leading=ft.Icon(icon),
                title=ft.Text(title, weight=ft.FontWeight.W_600),
                trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT),
                on_click=make_handler(route),
            ),
            padding=4,
        )
        for route, title, icon in MENU + ([ADMIN_ITEM] if auth_state.is_admin else [])
    ]
    return ft.Column(
        [
            Header("Інше"),
            balance_card(),
            *items,
            ft.Button(content="Вийти", color=NEGATIVE, on_click=on_logout),
        ],
        spacing=12,
    )