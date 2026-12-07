"""Сторінка магазину (GD-4): сітка призів, неактивна кнопка, підтвердження, обмін, помилки."""
import flet as ft

from pages import shop
from services.api_client import ApiError
from services.shop_service import ExchangeResult, Reward
from state.auth_state import auth_state
from tests.helpers import Ctx, FakePage, find, run, texts

MUG = Reward("r1", "Чашка FinPulse", "Біла", None, 100, 3)
SHIRT = Reward("r2", "Футболка", "", "https://example.com/t.png", 300, 2)
CAP = Reward("r3", "Кепка", "", None, 50, 0)


class DialogPage(FakePage):
    def __init__(self):
        super().__init__()
        self.dialogs = []

    def show_dialog(self, dialog):
        self.dialogs.append(dialog)

    def pop_dialog(self):
        return self.dialogs.pop() if self.dialogs else None


def open_page(monkeypatch, rewards=(MUG, SHIRT, CAP), points=150, exchange=None):
    calls = {"fetch": 0, "exchange": []}

    async def fake_fetch(client=None):
        calls["fetch"] += 1
        if isinstance(rewards, Exception):
            raise rewards
        return list(rewards)

    async def fake_exchange(reward_id, client=None):
        calls["exchange"].append(reward_id)
        if exchange:
            return exchange(reward_id)
        return ExchangeResult("ur1", auth_state.points - 100)

    monkeypatch.setattr(shop, "fetch_rewards", fake_fetch)
    monkeypatch.setattr(shop, "exchange_reward", fake_exchange)
    auth_state.set_session("t", {"name": "Юрій", "email": "y@x.com", "points": points})
    ctx = Ctx()
    ctx.page = DialogPage()
    page = shop.build(ctx)
    ctx.page.run_pending()
    return ctx, page, calls


def teardown_function():
    auth_state.clear()


def card_of(page, title):
    return next(c for c in find(page, ft.Container)
                if isinstance(c.content, ft.Container) and title in texts(c.content))


def exchange_button(page, title) -> ft.Button:
    return next(b for b in find(card_of(page, title), ft.Button) if b.content == "Обміняти")


def press_exchange(ctx, page, title):
    exchange_button(page, title).on_click(None)
    ctx.page.run_pending()
    return ctx.page.dialogs[-1]


def confirm(ctx, dialog):
    run(dialog.actions[-1].on_click(None))
    ctx.page.run_pending()


def test_shows_cards_with_price_and_stock(monkeypatch):
    _, page, _ = open_page(monkeypatch)
    shown = texts(page)
    for expected in ("Магазин", "Ваші бали: 150", "Чашка FinPulse", "100 балів", "Залишилось: 3",
                     "Футболка", "300 балів", "Кепка", "Немає в наявності"):
        assert expected in shown
    # власна картинка з сервера лишається, а для призів без неї береться ілюстрація за назвою
    assert [i.src for i in find(page, ft.Image)] == ["/rewards/mug.jpg", "https://example.com/t.png", "/rewards/cap.jpg"]


def test_button_state_depends_on_points_and_stock(monkeypatch):
    _, page, _ = open_page(monkeypatch, points=150)
    assert exchange_button(page, "Чашка FinPulse").disabled is False
    assert exchange_button(page, "Футболка").disabled is True
    assert "Бракує 150 балів" in texts(page)
    assert exchange_button(page, "Кепка").disabled is True  # закінчився, хоч балів і вистачає


def test_exchange_asks_for_confirmation_first(monkeypatch):
    ctx, page, calls = open_page(monkeypatch)
    dialog = press_exchange(ctx, page, "Чашка FinPulse")

    assert calls["exchange"] == []  # без підтвердження нічого не відправлено
    assert dialog.modal is True
    assert "«Чашка FinPulse» за 100 балів." in texts(dialog)
    assert "Після обміну залишиться 50 балів." in texts(dialog)


def test_cancel_closes_dialog_without_request(monkeypatch):
    ctx, page, calls = open_page(monkeypatch)
    dialog = press_exchange(ctx, page, "Чашка FinPulse")
    run(dialog.actions[0].on_click(None))
    assert ctx.page.dialogs == [] and calls["exchange"] == []


def test_confirmed_exchange_updates_balance_and_stock(monkeypatch):
    ctx, page, calls = open_page(monkeypatch)
    confirm(ctx, press_exchange(ctx, page, "Чашка FinPulse"))

    assert calls["exchange"] == ["r1"]
    assert ctx.page.dialogs == []
    assert auth_state.points == 50
    shown = texts(page)
    assert "Ваші бали: 50" in shown
    assert "Залишилось: 2" in shown
    assert "Заявку на «Чашка FinPulse» створено. Статус — у «Мої призи»" in shown
    assert exchange_button(page, "Чашка FinPulse").disabled is True  # на другу чашку вже не вистачає


def test_server_error_stays_in_dialog_and_refreshes_list(monkeypatch):
    def sold_out(reward_id):
        raise ApiError("Приз закінчився", 400)

    ctx, page, calls = open_page(monkeypatch, exchange=sold_out)
    dialog = press_exchange(ctx, page, "Чашка FinPulse")
    confirm(ctx, dialog)

    assert ctx.page.dialogs == [dialog]  # діалог лишився, щоб людина побачила причину
    assert "Приз закінчився" in texts(dialog)
    assert dialog.actions[-1].disabled is False
    assert auth_state.points == 150
    assert calls["fetch"] == 2  # список перезавантажено: залишок змінився


def test_link_to_my_rewards(monkeypatch):
    ctx, page, _ = open_page(monkeypatch)
    link = next(b for b in find(page, ft.TextButton) if b.content.value == "Мої призи")
    run(link.on_click(None))
    assert ctx.went == ["/shop/my-rewards"]


def test_empty_shop(monkeypatch):
    _, page, _ = open_page(monkeypatch, rewards=())
    assert "Призів поки немає" in texts(page)


def test_load_error_and_retry(monkeypatch):
    ctx, page, calls = open_page(monkeypatch, rewards=ApiError("Не вдалося звʼязатися із сервером"))
    assert "Не вдалося звʼязатися із сервером" in texts(page)

    async def ok(client=None):
        return [MUG]

    monkeypatch.setattr(shop, "fetch_rewards", ok)
    retry = next(b for b in find(page, ft.TextButton) if b.content.value == "Повторити")
    run(retry.on_click(None))
    assert "Чашка FinPulse" in texts(page)
