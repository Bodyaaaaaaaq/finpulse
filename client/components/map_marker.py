"""Мітки на карті гри (GD-1): предмет із кількістю балів і позиція гравця."""
import flet as ft
import flet_map as fm

from theme import POSITIVE, PRIMARY

ITEM_SIZE = 44


def MapMarker(item, on_click=None, near: bool = False) -> fm.Marker:
    """Мітка предмета: кружечок із балами. Зелена - поруч (можна зібрати), синя - далеко."""
    return fm.Marker(
        coordinates=fm.MapLatitudeLongitude(item.latitude, item.longitude),
        width=ITEM_SIZE,
        height=ITEM_SIZE,
        content=ft.Container(
            ft.Text(f"+{item.points}", size=13, weight=ft.FontWeight.W_800, color="white"),
            width=ITEM_SIZE,
            height=ITEM_SIZE,
            alignment=ft.Alignment.CENTER,
            bgcolor=POSITIVE if near else PRIMARY,
            border=ft.Border.all(3, "white"),
            border_radius=ITEM_SIZE / 2,
            shadow=ft.BoxShadow(blur_radius=6, color="#55000000"),
            on_click=on_click,
            tooltip=f"Предмет: {item.points} балів",
            data=item.id,
        ),
    )


def player_marker(latitude: float, longitude: float) -> fm.Marker:
    """«Ви тут»."""
    return fm.Marker(
        coordinates=fm.MapLatitudeLongitude(latitude, longitude),
        width=28,
        height=28,
        content=ft.Container(
            width=28, height=28,
            bgcolor="#FF6D00",
            border=ft.Border.all(4, "white"),
            border_radius=14,
            shadow=ft.BoxShadow(blur_radius=6, color="#55000000"),
            tooltip="Ви тут",
        ),
    )
