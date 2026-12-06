"""Сторінка «Мої призи» (GD-5): заявки зі статусами, порожній стан, помилки."""
from datetime import datetime, timezone

import flet as ft

from pages import my_rewards
from services.api_client import ApiError
from services.shop_service import UserReward
from tests.helpers import Ctx, find, run, texts

WHEN = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
ISSUED = UserReward("ur2", "r2", "Футболка", None, 300, "ISSUED", WHEN)
WAITING = UserReward("ur1", "r1", "Чашка FinPulse", None, 100, "REQUESTED", WHEN)


def open_page(monkeypatch, result=(ISSUED, WAITING)):
    async def fake(client=None):
        if isinstance(result, Exception):
            raise result
        return list(result)

    monkeypatch.setattr(my_rewards, "fetch_my_rewards", fake)
    ctx = Ctx()
    page = my_rewards.build(ctx)
    ctx.page.run_pending()
    return ctx, page


def button(page, label) -> ft.TextButton:
    """Кнопка за текстом - і проста (content - Text), і з іконкою (content - Row)."""
    def label_of(b):
        return b.content.value if isinstance(b.content, ft.Text) else " ".join(texts(b.content))
    return next(b for b in find(page, ft.TextButton) if label in label_of(b))


def badge(page, label):
    return next(c for c in find(page, ft.Container) if isinstance(c.content, ft.Text) and c.content.value == label)


def test_lists_requests_with_status_badges(monkeypatch):
    _, page = open_page(monkeypatch)
    shown = texts(page)
    for expected in ("Мої призи", "Футболка", "Чашка FinPulse", "Видано", "Очікує видачі",
                     "Заявок: 2, очікують видачі: 1"):
        assert expected in shown
    assert badge(page, "Видано").bgcolor == my_rewards.POSITIVE
    assert badge(page, "Очікує видачі").bgcolor == my_rewards.PENDING


def test_shows_cost_and_local_date(monkeypatch):
    _, page = open_page(monkeypatch)
    expected = f"100 балів · {WHEN.astimezone().strftime('%d.%m.%Y %H:%M')}"
    assert expected in texts(page)


def test_empty_state_links_to_shop(monkeypatch):
    ctx, page = open_page(monkeypatch, result=())
    assert "Ви ще нічого не обміняли" in texts(page)
    link = button(page, "Перейти до магазину")
    run(link.on_click(None))
    assert ctx.went == ["/shop"]


def test_back_to_shop(monkeypatch):
    ctx, page = open_page(monkeypatch)
    link = button(page, "До магазину")
    assert find(link, ft.Icon)[0].icon == ft.Icons.ARROW_BACK
    run(link.on_click(None))
    assert ctx.went == ["/shop"]


def test_error_and_retry(monkeypatch):
    _, page = open_page(monkeypatch, result=ApiError("Не вдалося звʼязатися із сервером"))
    assert "Не вдалося звʼязатися із сервером" in texts(page)

    async def ok(client=None):
        return [WAITING]

    monkeypatch.setattr(my_rewards, "fetch_my_rewards", ok)
    retry = button(page, "Повторити")
    run(retry.on_click(None))
    assert "Чашка FinPulse" in texts(page)
