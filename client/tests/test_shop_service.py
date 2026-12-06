"""Сервіс магазину (GD-4): список призів і обмін."""
from services import shop_service as ss
from tests.helpers import run

REWARDS_JSON = [
    {"id": "r1", "title": "Чашка", "description": "Біла", "imageUrl": None, "costPoints": 100, "stock": 3},
    {"id": "r2", "title": "Футболка", "description": "", "imageUrl": "https://x/i.png", "costPoints": 300, "stock": 0},
]


class FakeApi:
    def __init__(self, data):
        self.data, self.calls = data, []

    async def get(self, path, **kw):
        self.calls.append(("GET", path))
        return self.data

    async def post(self, path, **kw):
        self.calls.append(("POST", path))
        return self.data


def test_fetch_rewards_parses_response():
    rewards = run(ss.fetch_rewards(client=FakeApi(REWARDS_JSON)))
    assert rewards == [ss.Reward("r1", "Чашка", "Біла", None, 100, 3),
                       ss.Reward("r2", "Футболка", "", "https://x/i.png", 300, 0)]


def test_exchange_calls_right_address():
    api = FakeApi({"userRewardId": "ur1", "totalPoints": 50})
    assert run(ss.exchange_reward("r1", client=api)) == ss.ExchangeResult("ur1", 50)
    assert api.calls == [("POST", "/shop/rewards/r1/exchange")]


def test_can_exchange_needs_points_and_stock():
    mug = ss.Reward("r1", "Чашка", "", None, 100, 3)
    assert mug.can_exchange(100) and mug.can_exchange(150)
    assert not mug.can_exchange(99) and mug.missing_points(99) == 1
    assert not ss.Reward("r2", "Футболка", "", None, 10, 0).can_exchange(1000)


# ---------- GD-5 ----------

MY_REWARDS_JSON = [
    {"id": "ur2", "rewardId": "r2", "title": "Футболка", "imageUrl": None, "costPoints": 300, "status": "ISSUED",
     "createdAt": "2026-12-01T10:00:00Z"},
    {"id": "ur1", "rewardId": "r1", "title": "Чашка", "imageUrl": None, "costPoints": 100, "status": "REQUESTED",
     "createdAt": "2026-11-30T09:00:00+00:00"},
]


def test_fetch_my_rewards_parses_status_and_time():
    api = FakeApi(MY_REWARDS_JSON)
    requests = run(ss.fetch_my_rewards(client=api))

    assert api.calls == [("GET", "/shop/my-rewards")]
    assert [(r.title, r.status_label, r.issued) for r in requests] == [("Футболка", "Видано", True),
                                                                       ("Чашка", "Очікує видачі", False)]
    assert requests[0].created_at.isoformat() == "2026-12-01T10:00:00+00:00"
