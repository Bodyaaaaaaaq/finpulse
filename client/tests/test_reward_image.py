"""Картинка призу: посилання з сервера має перевагу, інакше ілюстрація за назвою."""
import flet as ft

from components.reward_image import picture_src, reward_picture


def test_server_url_wins_over_illustration():
    assert picture_src("Кружка", "https://example.com/a.png") == "https://example.com/a.png"


def test_illustration_by_title():
    assert picture_src("Брендована кружка", None) == "/rewards/mug.jpg"
    assert picture_src("Чашка FinPulse", "") == "/rewards/mug.jpg"
    assert picture_src("Стікерпак FinPulse", None) == "/rewards/stickers.jpg"
    assert picture_src("Футболка FinPulse", None) == "/rewards/tshirt.jpg"
    assert picture_src("Кепка", None) == "/rewards/cap.jpg"


def test_unknown_prize_gets_gift_icon():
    assert picture_src("Сертифікат", None) is None
    tile = reward_picture("Сертифікат", None, height=100)
    assert isinstance(tile, ft.Container) and tile.height == 100
