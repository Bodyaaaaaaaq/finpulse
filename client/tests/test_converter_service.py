from decimal import Decimal

import pytest

from services import converter_service as cs
from services.api_client import ApiError
from services.converter_service import AmountError, AssetOption
from tests.helpers import run

USD, UAH, BTC, GOLD = AssetOption("USD", "Долар США"), cs.UAH, AssetOption("BTC", "Bitcoin"), AssetOption("GOLD", "Золото")


class FakeApi:
    def __init__(self, get=None, post=None, error=None):
        self.get_data, self.post_data, self.error, self.calls = get, post, error, []

    async def get(self, path, **kw):
        self.calls.append(("GET", path, kw.get("params")))
        if self.error:
            raise self.error
        return self.get_data[path]

    async def post(self, path, **kw):
        self.calls.append(("POST", path, kw.get("json")))
        if self.error:
            raise self.error
        return self.post_data


def test_convert_sends_camel_case_body_and_parses_result():
    api = FakeApi(post={"amountTo": 4123.45, "rate": 41.2345, "updatedAt": "2026-12-06T10:00:00Z"})
    result = run(cs.convert("CURRENCY", "USD", "CURRENCY", "UAH", Decimal("100"), client=api))
    assert api.calls == [("POST", "/converter", {"fromType": "CURRENCY", "fromCode": "USD",
                                                 "toType": "CURRENCY", "toCode": "UAH", "amount": "100"})]
    assert (result.amount_to, result.rate) == (4123.45, 41.2345)
    assert result.updated_at is not None and result.updated_at.hour == 10


def test_convert_keeps_small_amounts_exact_and_allows_missing_time():
    api = FakeApi(post={"amountTo": 5, "rate": 1, "updatedAt": None})
    result = run(cs.convert("CRYPTO", "BTC", "CURRENCY", "UAH", Decimal("0.00000001"), client=api))
    assert api.calls[0][2]["amount"] == "0.00000001"  # не 1e-08
    assert result.updated_at is None


def test_convert_propagates_server_error():
    api = FakeApi(error=ApiError("Курс BTC поки недоступний", 503))
    with pytest.raises(ApiError) as info:
        run(cs.convert("CRYPTO", "BTC", "CURRENCY", "UAH", Decimal(1), client=api))
    assert info.value.message == "Курс BTC поки недоступний"


def test_currency_options_start_with_uah_and_do_not_duplicate_it():
    api = FakeApi(get={"/currency": [
        {"code": "USD", "name": "Долар США", "rate": 41.2},
        {"code": "UAH", "name": "Гривня", "rate": 1}]})
    assert run(cs.fetch_options(cs.CURRENCY, client=api)) == [UAH, USD]


def test_crypto_and_metal_options():
    api = FakeApi(get={
        "/crypto": [{"symbol": "BTC", "name": "Bitcoin", "priceUsd": 81000}],
        "/metals": [{"metal": "GOLD", "name": "Золото", "pricePerGramUsd": 90}]})
    assert run(cs.fetch_options(cs.CRYPTO, client=api)) == [BTC]
    assert api.calls[0] == ("GET", "/crypto", {"limit": 100})
    assert run(cs.fetch_options(cs.METAL, client=api)) == [GOLD]  # код — GOLD, як чекає сервер


def test_unknown_type_is_rejected():
    with pytest.raises(ValueError):
        run(cs.fetch_options("STOCK", client=FakeApi()))


@pytest.mark.parametrize("text,expected", [
    ("100", Decimal("100")), ("1 234,5", Decimal("1234.5")), ("0.001", Decimal("0.001")),
    (" 7,25 ", Decimal("7.25")), ("0,0000000001", Decimal("0.0000000001")),
])
def test_parse_amount_accepts_comma_spaces_and_small_values(text, expected):
    assert cs.parse_amount(text) == expected


@pytest.mark.parametrize("text,message", [
    ("", ""), ("   ", ""), (None, ""),
    ("abc", "Введіть суму цифрами"), ("1,2,3", "Введіть суму цифрами"), ("NaN", "Введіть суму цифрами"),
    ("Infinity", "Введіть суму цифрами"),
    ("0", "Сума має бути більшою за нуль"), ("-5", "Сума має бути більшою за нуль"),
    ("1000000000001", "Занадто велика сума"),
    ("0,00000000001", "Не більше 10 знаків після коми"),
])
def test_parse_amount_rejects_bad_input(text, message):
    with pytest.raises(AmountError) as info:
        cs.parse_amount(text)
    assert info.value.args[0] == message


def test_format_amount_per_type():
    assert cs.format_amount(1234.5, cs.CURRENCY) == "1 234,50"
    assert cs.format_amount(0.00123456, cs.CRYPTO) == "0,00123456"
    assert cs.format_amount(2.5, cs.CRYPTO) == "2,5"
    assert cs.format_amount(12.5, cs.METAL) == "12,5"
    assert cs.format_amount(3, cs.METAL) == "3"


def test_format_with_unit_and_rate():
    assert cs.format_with_unit(4123.456, cs.CURRENCY, UAH) == "4 123,46 UAH"
    assert cs.format_with_unit(3.5, cs.METAL, GOLD) == "3,5 г (Золото)"
    assert cs.format_rate(41.2345, cs.CURRENCY, USD, cs.CURRENCY, UAH) == "1 USD = 41,2345 UAH"
    assert cs.format_rate(3_340_000.0, cs.CRYPTO, BTC, cs.CURRENCY, UAH) == "1 BTC = 3 340 000 UAH"
    assert cs.format_rate(0.00001234, cs.CURRENCY, UAH, cs.CRYPTO, BTC) == "1 UAH = 0,00001234 BTC"
    assert cs.format_rate(3700.0, cs.METAL, GOLD, cs.CURRENCY, UAH) == "1 г (Золото) = 3 700 UAH"


HISTORY_ROW = {"id": "11111111-1111-1111-1111-111111111111", "fromType": "CURRENCY", "fromCode": "USD",
               "toType": "CRYPTO", "toCode": "BTC", "amountFrom": 100.0, "amountTo": 0.00123456,
               "createdAt": "2026-12-06T20:50:00Z"}


def test_fetch_history_parses_rows_and_sends_limit():
    api = FakeApi(get={"/converter/history": [HISTORY_ROW]})
    items = run(cs.fetch_history(client=api))
    assert api.calls == [("GET", "/converter/history", {"limit": 10})]
    item = items[0]
    assert (item.from_code, item.to_type, item.amount_from, item.amount_to) == ("USD", "CRYPTO", 100.0, 0.00123456)
    assert item.created_at is not None and item.created_at.minute == 50


def test_fetch_history_propagates_error():
    with pytest.raises(ApiError):
        run(cs.fetch_history(client=FakeApi(error=ApiError("Потрібен вхід", 401))))


def test_format_history_line_and_time():
    item = run(cs.fetch_history(client=FakeApi(get={"/converter/history": [HISTORY_ROW]})))[0]
    assert cs.format_history_line(item) == "100,00 USD → 0,00123456 BTC"
    metal = cs.HistoryItem("m", "METAL", "GOLD", "CURRENCY", "UAH", 2.5, 9000.0, None)
    assert cs.format_history_line(metal) == "2,5 г (GOLD) → 9 000,00 UAH"
    assert cs.format_history_line(metal, {"METAL": [GOLD]}) == "2,5 г (Золото) → 9 000,00 UAH"
    assert cs.format_history_time(None) == ""
    assert cs.format_history_time(item.created_at) == item.created_at.astimezone().strftime("%d.%m %H:%M")
