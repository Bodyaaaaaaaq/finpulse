"""Сервіс адмін-панелі (GD-6): запити й перевірка форм."""
from services import admin_service as ad
from services.shop_service import Reward
from tests.helpers import run

REQUEST_JSON = {"id": "ur1", "status": "REQUESTED", "createdAt": "2026-12-01T10:00:00Z", "rewardId": "r1",
                "rewardTitle": "Чашка", "costPoints": 100, "userId": "u1", "userName": "Іван",
                "userEmail": "ivan@gmail.com"}
REWARD_JSON = {"id": "r1", "title": "Чашка", "description": "", "imageUrl": None, "costPoints": 100, "stock": 3}


class FakeApi:
    def __init__(self, data):
        self.data, self.calls = data, []

    async def get(self, path, **kw):
        self.calls.append(("GET", path, kw.get("params")))
        return self.data

    async def post(self, path, **kw):
        self.calls.append(("POST", path, kw.get("json")))
        return self.data

    async def patch(self, path, **kw):
        self.calls.append(("PATCH", path, kw.get("json")))
        return self.data


def test_fetch_requests_filters_by_status():
    api = FakeApi([REQUEST_JSON])
    requests = run(ad.fetch_requests(client=api))
    assert api.calls == [("GET", "/admin/user-rewards", {"status": "REQUESTED"})]
    assert requests[0].user_email == "ivan@gmail.com" and requests[0].reward_title == "Чашка"


def test_issue_request():
    api = FakeApi({**REQUEST_JSON, "status": "ISSUED"})
    assert run(ad.issue_request("ur1", client=api)).status == "ISSUED"
    assert api.calls == [("PATCH", "/admin/user-rewards/ur1/issue", None)]


def test_save_reward_creates_or_updates():
    api = FakeApi(REWARD_JSON)
    assert run(ad.save_reward({"title": "Чашка"}, client=api)) == Reward("r1", "Чашка", "", None, 100, 3)
    run(ad.save_reward({"stock": 3}, "r1", client=api))
    assert [c[:2] for c in api.calls] == [("POST", "/admin/rewards"), ("PATCH", "/admin/rewards/r1")]


ITEM_JSON = {"id": "i1", "category": "key", "label": "Ключ", "x": 0.25, "y": 0.5, "w": 0.014, "h": 0.027,
             "points": 15, "foundCount": 2}


def test_fetch_items():
    api = FakeApi([ITEM_JSON])
    assert run(ad.fetch_items(client=api)) == [ad.AdminItem("i1", "key", "Ключ", 0.25, 0.5, 15, 2)]
    assert api.calls == [("GET", "/admin/scene/items", None)]


def test_add_item_with_and_without_points():
    api = FakeApi(ITEM_JSON)
    assert run(ad.add_item("key", 0.25, 0.5, client=api)).label == "Ключ"
    run(ad.add_item("key", 0.2500049, 0.5, 40, client=api))
    assert api.calls == [("POST", "/admin/scene/items", {"category": "key", "x": 0.25, "y": 0.5}),
                         ("POST", "/admin/scene/items", {"category": "key", "x": 0.25, "y": 0.5, "points": 40})]


def test_delete_item():
    class Deleting(FakeApi):
        async def delete(self, path, **kw):
            self.calls.append(("DELETE", path, None))

    api = Deleting(None)
    run(ad.delete_item("i1", client=api))
    assert api.calls == [("DELETE", "/admin/scene/items/i1", None)]


def test_reward_form_validation():
    assert ad.parse_reward_form(" Чашка ", " Біла ", "100", "3", "") == (
        {"title": "Чашка", "description": "Біла", "costPoints": 100, "stock": 3, "imageUrl": ""}, "")
    assert ad.parse_reward_form("", "", "100", "3", "")[1] == "Вкажіть назву призу"
    assert ad.parse_reward_form("Чашка", "", "сто", "3", "")[1] == "Вартість і залишок мають бути цілими числами"
    assert ad.parse_reward_form("Чашка", "", "0", "3", "")[1] == "Вартість має бути більше за 0"
    assert ad.parse_reward_form("Чашка", "", "10", "-1", "")[1] == "Залишок не може бути від'ємним"


def test_points_form_validation():
    assert ad.parse_points("") == (None, "")  # порожньо - бали за категорією
    assert ad.parse_points(" 40 ") == (40, "")
    assert ad.parse_points("abc")[1] == "Бали - ціле число (або залиште порожнім)"
    assert ad.parse_points("0")[1] == "Бали - від 1 до 1000"
    assert ad.parse_points("1001")[1] == "Бали - від 1 до 1000"
