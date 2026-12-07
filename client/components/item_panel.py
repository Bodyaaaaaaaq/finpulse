"""Нижня панель гри (GD-8): які предмети шукати й скільки з них знайдено (як у макеті гри)."""
import flet as ft

PANEL_BG = "#26324A"
DONE_COLOR = "#7CE08F"


def _cell(category) -> ft.Control:
    done = category.found >= category.total
    return ft.Container(
        ft.Column(
            [
                ft.Image(src=f"/items/{category.key}.png", height=34, fit=ft.BoxFit.CONTAIN, opacity=0.5 if done else 1),
                ft.Text(f"{category.found}/{category.total}", size=12, weight=ft.FontWeight.W_700,
                        color=DONE_COLOR if done else "white"),
            ],
            spacing=2,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        expand=True,
        tooltip=category.label,
        data=category.key,
    )


def ItemPanel(categories) -> ft.Control:
    """Ряд із рівних комірок: іконка предмета й «знайдено/усього». Виконана категорія світиться зеленим."""
    return ft.Container(
        ft.Row([_cell(c) for c in categories], spacing=0, vertical_alignment=ft.CrossAxisAlignment.START),
        bgcolor=PANEL_BG,
        border_radius=ft.BorderRadius.all(15),
        padding=ft.Padding(left=6, top=10, right=6, bottom=8),
    )
