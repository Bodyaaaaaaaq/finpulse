"""Адмін-панель (GD-6): доступ, видача заявок, призи (діалог), розміщення предмета, пункт меню."""
from datetime import datetime, timezone

import flet as ft

from components.navbar import ADMIN, desktop_index, desktop_items
from pages import admin, more
from services.admin_service import AdminRequest
from services.api_client import ApiError
from services.shop_service import Reward
from state.auth_state import auth_state
from tests.helpers import Ctx, FakePage, find, run, texts

WHEN = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
REQUEST = AdminRequest("ur1", "REQUESTED", WHEN, "Чашка FinPulse", 100, "Іван", "ivan@gmail.com")
MUG = Reward("r1", "Чашка FinPulse", "Біла", None, 100, 3)
CAP = Reward("r2", "Кепка", "", None, 50, 0)


class DialogPage(FakePage):
    def __init__(self):
        super().__init__()
        self.dialogs = []

    def show_dialog(self, dialog):
        self.dialogs.append(dialog)

    def pop_dialog(self):
        return self.dialogs.pop() if self.dialogs else None


def login(is_admin=True):
    auth_state.set_session("t", {"name": "Юрій", "email": "y@x.com", "points": 0, "isAdmin": is_admin})


def teardown_function():
    auth_state.clear()


def open_page(monkeypatch, requests=(REQUEST,), rewards=(MUG, CAP), issue=None, save=None, place=None):
    calls = {"issue": [], "save": [], "place": [], "requests": 0, "rewards": 0}

    async def fake_requests(status="REQUESTED", client=None):
        calls["requests"] += 1
        return list(requests)

    async def fake_rewards(client=None):
        calls["rewards"] += 1
        return list(rewards)

    async def fake_issue(request_id, client=None):
        calls["issue"].append(request_id)
        if issue:
            issue()

    async def fake_save(fields, reward_id=None, client=None):
        calls["save"].append((fields, reward_id))
        if save:
            save()
        return Reward(reward_id or "new", fields.get("title", "?"), "", None, fields.get("costPoints", 1), 1)

    async def fake_place(lat, lng, points, client=None):
        calls["place"].append((lat, lng, points))
        if place:
            place()

    monkeypatch.setattr(admin, "fetch_requests", fake_requests)
    monkeypatch.setattr(admin, "fetch_rewards", fake_rewards)
    monkeypatch.setattr(admin, "issue_request", fake_issue)
    monkeypatch.setattr(admin, "save_reward", fake_save)
    monkeypatch.setattr(admin, "place_item", fake_place)
    ctx = Ctx()
    ctx.page = DialogPage()
    page = admin.build(ctx)
    ctx.page.run_pending()
    return ctx, page, calls


def button(control, label):
    def label_of(b):
        c = b.content
        return c if isinstance(c, str) else getattr(c, "value", None)
    return next(b for b in find(control, (ft.Button, ft.TextButton)) if label_of(b) == label)


def click(ctx, control, label, index=0):
    buttons = [b for b in find(control, (ft.Button, ft.TextButton))
               if (b.content if isinstance(b.content, str) else getattr(b.content, "value", None)) == label]
    result = buttons[index].on_click(None)
    if result is not None:
        run(result)
    ctx.page.run_pending()


# --- Доступ і меню ---

def test_regular_user_sees_no_access(monkeypatch):
    login(is_admin=False)
    ctx = Ctx()
    page = admin.build(ctx)
    assert "Немає доступу: сторінка лише для адміністраторів" in texts(page)
    assert ctx.page.tasks == []  # жодних запитів до /admin


def menu_titles(page) -> list[str]:
    return [tile.title.value for tile in find(page, ft.ListTile)]


def test_menu_item_only_for_admins():
    login(is_admin=False)
    assert "Адмін-панель" not in menu_titles(more.build(Ctx()))
    assert "Профіль" in menu_titles(more.build(Ctx()))
    assert ADMIN not in desktop_items()

    login(is_admin=True)
    assert menu_titles(more.build(Ctx()))[-1] == "Адмін-панель"
    assert desktop_items()[-1] == ADMIN and desktop_index("/admin") == len(desktop_items()) - 1


# --- Заявки ---

def test_lists_waiting_requests_and_rewards(monkeypatch):
    login()
    _, page, _ = open_page(monkeypatch)
    shown = texts(page)
    for expected in ("Заявки на видачу", "Іван", "ivan@gmail.com", "Призи", "100 балів · залишок 3",
                     "50 балів · залишок 0", "Розмістити предмет гри"):
        assert expected in shown


def test_issue_request(monkeypatch):
    login()
    ctx, page, calls = open_page(monkeypatch)
    click(ctx, page, "Видати")

    assert calls["issue"] == ["ur1"]
    shown = texts(page)
    assert "Видано «Чашка FinPulse»: Іван" in shown
    assert "Нових заявок немає" in shown


def test_issue_already_issued_reloads_list(monkeypatch):
    login()

    def already():
        raise ApiError("Приз за цією заявкою вже видано", 409)

    ctx, page, calls = open_page(monkeypatch, issue=already)
    click(ctx, page, "Видати")
    assert "Приз за цією заявкою вже видано" in texts(page)
    assert calls["requests"] == 2


def test_no_requests(monkeypatch):
    login()
    _, page, _ = open_page(monkeypatch, requests=())
    assert "Нових заявок немає" in texts(page)


# --- Призи ---

def test_add_reward_validates_then_saves(monkeypatch):
    login()
    ctx, page, calls = open_page(monkeypatch)
    click(ctx, page, "Додати приз")
    dialog = ctx.page.dialogs[-1]
    assert dialog.title.value == "Новий приз"

    run(dialog.actions[-1].on_click(None))  # порожня форма
    assert "Вкажіть назву призу" in texts(dialog) and calls["save"] == []

    title, description, cost, stock, image = find(dialog, ft.TextField)
    title.value, cost.value, stock.value = "Блокнот", "40", "10"
    run(dialog.actions[-1].on_click(None))
    ctx.page.run_pending()

    assert calls["save"] == [({"title": "Блокнот", "description": "", "costPoints": 40, "stock": 10,
                               "imageUrl": ""}, None)]
    assert ctx.page.dialogs == []
    assert "Приз «Блокнот» додано" in texts(page)
    assert calls["rewards"] == 2  # список оновлено


def test_edit_reward_prefills_and_patches(monkeypatch):
    login()
    ctx, page, calls = open_page(monkeypatch)
    click(ctx, page, "Змінити", index=1)  # Кепка
    dialog = ctx.page.dialogs[-1]
    fields = find(dialog, ft.TextField)
    assert [f.value for f in fields] == ["Кепка", "", "50", "0", ""]

    fields[3].value = "5"
    run(dialog.actions[-1].on_click(None))
    assert calls["save"][0][1] == "r2" and calls["save"][0][0]["stock"] == 5


def test_save_error_stays_in_dialog(monkeypatch):
    login()

    def rejected():
        raise ApiError("Поле costPoints має бути більше за 0", 400)

    ctx, page, _ = open_page(monkeypatch, save=rejected)
    click(ctx, page, "Змінити")
    dialog = ctx.page.dialogs[-1]
    run(dialog.actions[-1].on_click(None))
    assert ctx.page.dialogs == [dialog]
    assert "Поле costPoints має бути більше за 0" in texts(dialog)


# --- Предмети гри ---

def test_place_item_with_defaults(monkeypatch):
    login()
    ctx, page, calls = open_page(monkeypatch)
    click(ctx, page, "Розмістити")
    assert calls["place"] == [(round(admin.GAME_CENTER_LAT, 6), round(admin.GAME_CENTER_LNG, 6), 10)]
    assert any(t.startswith("Предмет на 10 балів розміщено") for t in texts(page))


def test_place_item_validation(monkeypatch):
    login()
    ctx, page, calls = open_page(monkeypatch)
    lat = next(f for f in find(page, ft.TextField) if f.hint_text == "Широта")
    lat.value = "200"
    click(ctx, page, "Розмістити")
    assert calls["place"] == []
    assert "Широта від -90 до 90, довгота від -180 до 180" in texts(page)
