"""Картинка призу: посилання з сервера, а якщо його немає - ілюстрація за назвою (assets/rewards)."""
import flet as ft

from theme import PRIMARY

# (частина назви малими літерами, файл у client/assets)
ILLUSTRATIONS = (
    ("стікер", "/rewards/stickers.jpg"),
    ("кружк", "/rewards/mug.jpg"),
    ("чашк", "/rewards/mug.jpg"),
    ("футболк", "/rewards/tshirt.jpg"),
    ("кепк", "/rewards/cap.jpg"),
)


def picture_src(title: str, image_url: str | None) -> str | None:
    """Адреса картинки: власна з сервера, інакше ілюстрація за назвою, інакше None (буде значок подарунка)."""
    if image_url:
        return image_url
    name = (title or "").lower()
    return next((src for key, src in ILLUSTRATIONS if key in name), None)


def reward_picture(title: str, image_url: str | None, *, width: float | None = None, height: float,
                   radius: float = 12, icon_size: float = 40) -> ft.Control:
    tile = ft.Container(
        ft.Icon(ft.Icons.CARD_GIFTCARD, size=icon_size, color="white"),
        width=width, height=height, bgcolor=PRIMARY, border_radius=radius, alignment=ft.Alignment.CENTER,
    )
    src = picture_src(title, image_url)
    if not src:
        return tile
    return ft.Image(src=src, width=width, height=height, fit=ft.BoxFit.COVER, border_radius=radius,
                    error_content=tile)
