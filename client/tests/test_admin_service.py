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


def test_place_item():
    api = FakeApi({"id": "g1"})
    run(ad.place_item(49.84, 24.02, 10, client=api))
    assert api.calls == [("POST", "/admin/game/items", {"latitude": 49.84, "longitude": 24.02, "points": 10})]


def test_reward_form_validation():
    assert ad.parse_reward_form(" Чашка ", " Біла ", "100", "3", "") == (
        {"title": "Чашка", "description": "Біла", "costPoints": 100, "stock": 3, "imageUrl": ""}, "")
    assert ad.parse_reward_form("", "", "100", "3", "")[1] == "Вкажіть назву призу"
    assert ad.parse_reward_form("Чашка", "", "сто", "3", "")[1] == "Вартість і залишок мають бути цілими числами"
    assert ad.parse_reward_form("Чашка", "", "0", "3", "")[1] == "Вартість має бути більше за 0"
    assert ad.parse_reward_form("Чашка", "", "10", "-1", "")[1] == "Залишок не може бути від'ємним"


def test_item_form_validation():
    assert ad.parse_item_form("49,842", "24.03", "10") == ((49.842, 24.03, 10), "")  # кома теж підходить
    assert ad.parse_item_form("abc", "24", "10")[1].startswith("Координати - числа")
    assert ad.parse_item_form("95", "24", "10")[1] == "Широта від -90 до 90, довгота від -180 до 180"
    assert ad.parse_item_form("49", "24", "0")[1] == "Бали - від 1 до 1000"
