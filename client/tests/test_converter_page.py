"""Конвертер: списки «тип + актив», сума, swap, результат, помилки, застарілі відповіді."""
import asyncio
from datetime import UTC, datetime
from decimal import Decimal

import flet as ft
from pages import converter
from services.api_client import ApiError
from services.converter_service import (
    CRYPTO,
    CURRENCY,
    METAL,
    AssetOption,
    ConversionResult,
    HistoryItem,
)
from tests.helpers import Ctx, find, run, texts

USD, EUR = AssetOption("USD", "Долар США"), AssetOption("EUR", "Євро")
OPTIONS = {
    CURRENCY: [AssetOption("UAH", "Українська гривня"), USD, EUR],
    CRYPTO: [AssetOption("BTC", "Bitcoin"), AssetOption("ETH", "Ethereum")],
    METAL: [AssetOption("GOLD", "Золото"), AssetOption("SILVER", "Срібло")],
}
STAMP = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)


def hist(n, amount_from=100.0, amount_to=4150.0):
    return HistoryItem(f"h{n}", CURRENCY, "USD", CURRENCY, "UAH", amount_from, amount_to, STAMP)


def install(monkeypatch, rate=41.5, fail_options=None, fail_convert=None, history=None, fail_history=False):
    """Підміняє мережу. Повертає список запитів на конвертацію й лічильник завантажень списків.

    history — що віддає сервер: список або функція від кількості вже зроблених конвертацій."""
    calls, loads = [], []

    async def fake_history(limit=10, client=None):
        if fail_history:
            raise ApiError("Не вдалося звʼязатися із сервером")
        rows = history(len(calls)) if callable(history) else (history or [])
        return rows

    monkeypatch.setattr(converter, "fetch_history", fake_history)

    async def fake_options(asset_type, client=None):
        loads.append(asset_type)
        if fail_options and asset_type in fail_options:
            raise ApiError("Не вдалося звʼязатися із сервером")
        return OPTIONS[asset_type]

    async def fake_convert(from_type, from_code, to_type, to_code, amount, client=None):
        calls.append((from_type, from_code, to_type, to_code, amount))
        if fail_convert:
            raise fail_convert
        return ConversionResult(round(float(amount) * rate, 2), rate, STAMP)

    monkeypatch.setattr(converter, "fetch_options", fake_options)
    monkeypatch.setattr(converter, "convert", fake_convert)
    monkeypatch.setattr(converter, "AMOUNT_DELAY", 0)
    return calls, loads


def open_page(monkeypatch, **kw):
    calls, loads = install(monkeypatch, **kw)
    ctx = Ctx()
    page = converter.build(ctx)
    ctx.page.run_pending()
    return ctx, page, calls, loads


def dropdowns(page):
    """[тип «З», актив «З», тип «У», актив «У»]"""
    return find(page, ft.Dropdown)


def amount_field(page):
    return next(f for f in find(page, ft.TextField))


def select(dropdown, value):
    dropdown.value = value
    run(dropdown.on_select(None))


def test_layout_and_defaults(monkeypatch):
    _, page, calls, loads = open_page(monkeypatch)
    shown = texts(page)
    assert "Конвертер" in shown and "З" in shown and "У" in shown and "Сума (USD)" in shown
    from_type, from_code, to_type, to_code = dropdowns(page)
    assert [from_type.value, from_code.value, to_type.value, to_code.value] == [CURRENCY, "USD", CURRENCY, "UAH"]
    assert [o.text for o in from_type.options] == ["Валюта", "Криптовалюта", "Метал"]
    assert [o.key for o in from_code.options] == ["UAH", "USD", "EUR"]
    assert from_code.options[1].text == "USD · Долар США"
    assert amount_field(page).value == "1"
    assert loads == [CURRENCY] and calls == [(CURRENCY, "USD", CURRENCY, "UAH", Decimal(1))]
    assert find(page, ft.IconButton)[0].tooltip == "Поміняти місцями"


def test_initial_conversion_shows_result_rate_and_time(monkeypatch):
    _, page, _, _ = open_page(monkeypatch)
    shown = texts(page)
    assert "41,50 UAH" in shown and "1 USD = 41,5 UAH" in shown
    assert any(t.startswith("Дані станом на ") for t in shown)


def test_changing_amount_recalculates(monkeypatch):
    ctx, page, calls, _ = open_page(monkeypatch)
    field = amount_field(page)
    field.value = "1 000,5"
    run(field.on_change(None))
    assert calls[-1][4] == Decimal("1000.5")
    assert "41 520,75 UAH" in texts(page)


def test_invalid_amount_shows_message_and_no_request(monkeypatch):
    _, page, calls, _ = open_page(monkeypatch)
    before = len(calls)
    field = amount_field(page)
    for value, message in (("abc", "Введіть суму цифрами"), ("0", "Сума має бути більшою за нуль")):
        field.value = value
        run(field.on_change(None))
        shown = texts(page)
        assert message in shown and "Результат" not in shown
    assert len(calls) == before


def test_empty_amount_clears_result_without_error(monkeypatch):
    _, page, calls, _ = open_page(monkeypatch)
    field = amount_field(page)
    field.value = ""
    run(field.on_change(None))
    shown = texts(page)
    assert "Результат" not in shown and len(calls) == 1
    assert not [t for t in shown if "Введіть" in t or "більшою" in t]


def test_swap_exchanges_both_sides_and_recalculates(monkeypatch):
    _, page, calls, _ = open_page(monkeypatch)
    run(find(page, ft.IconButton)[0].on_click(None))
    from_type, from_code, to_type, to_code = dropdowns(page)
    assert (from_code.value, to_code.value) == ("UAH", "USD")
    assert calls[-1][:4] == (CURRENCY, "UAH", CURRENCY, "USD")
    assert "Сума (UAH)" in texts(page)


def test_changing_type_loads_options_and_picks_first_asset(monkeypatch):
    _, page, calls, loads = open_page(monkeypatch)
    from_type, from_code, _, _ = dropdowns(page)
    select(from_type, CRYPTO)
    assert loads == [CURRENCY, CRYPTO]
    assert from_code.value == "BTC" and [o.key for o in from_code.options] == ["BTC", "ETH"]
    assert calls[-1][:4] == (CRYPTO, "BTC", CURRENCY, "UAH")
    select(from_type, CURRENCY)  # вже завантажено — вдруге до сервера не ходимо
    select(from_type, CRYPTO)
    assert loads == [CURRENCY, CRYPTO]


def test_metal_amount_is_in_grams(monkeypatch):
    _, page, calls, _ = open_page(monkeypatch)
    from_type, from_code, _, to_code = dropdowns(page)
    select(from_type, METAL)
    assert "Сума (г (Золото))" in texts(page)
    select(to_code, "EUR")
    assert calls[-1][:4] == (METAL, "GOLD", CURRENCY, "EUR")
    assert "41,50 EUR" in texts(page)


def test_result_for_metal_target_is_shown_in_grams(monkeypatch):
    _, page, _, _ = open_page(monkeypatch)
    _, _, to_type, _ = dropdowns(page)
    select(to_type, METAL)
    assert "41,5 г (Золото)" in texts(page)


def test_changing_asset_recalculates(monkeypatch):
    _, page, calls, _ = open_page(monkeypatch)
    _, from_code, _, _ = dropdowns(page)
    select(from_code, "EUR")
    assert calls[-1][:4] == (CURRENCY, "EUR", CURRENCY, "UAH")
    select(from_code, "EUR")  # той самий вибір — без нового запиту
    assert len(calls) == 2


def test_server_error_is_shown_and_result_cleared(monkeypatch):
    _, page, _, _ = open_page(monkeypatch, fail_convert=ApiError("Курс EUR поки недоступний", 503))
    shown = texts(page)
    assert "Курс EUR поки недоступний" in shown and "Результат" not in shown


def test_options_error_shows_retry_and_recovers(monkeypatch):
    ctx, page, calls, loads = open_page(monkeypatch, fail_options={CURRENCY})
    assert "Не вдалося звʼязатися із сервером" in texts(page) and not calls
    install(monkeypatch)  # мережа повернулася
    retry = next(b for b in find(page, ft.TextButton) if b.content.value == "Повторити")
    run(retry.on_click(None))
    assert "Результат" in texts(page) and "Не вдалося звʼязатися із сервером" not in texts(page)


def test_failed_type_switch_keeps_previous_selection(monkeypatch):
    _, page, _, _ = open_page(monkeypatch, fail_options={CRYPTO})
    from_type, from_code, _, _ = dropdowns(page)
    select(from_type, CRYPTO)
    assert from_type.value == CURRENCY and from_code.value == "USD"
    assert "Не вдалося звʼязатися із сервером" in texts(page)


def test_stale_response_is_dropped(monkeypatch):
    """Повільна відповідь на стару суму не перезаписує результат нової."""
    install(monkeypatch)
    ctx = Ctx()

    async def scenario():
        gate = asyncio.Event()

        async def slow_convert(from_type, from_code, to_type, to_code, amount, client=None):
            if amount == 5:
                await gate.wait()
            return ConversionResult(float(amount) * 10, 10, STAMP)

        monkeypatch.setattr(converter, "convert", slow_convert)
        page = converter.build(ctx)
        for handler, args in ctx.page.tasks:  # початкове завантаження списків і першу конвертацію
            await handler(*args)
        field = amount_field(page)
        field.value = "5"
        first = asyncio.create_task(field.on_change(None))
        await asyncio.sleep(0.01)
        field.value = "7"
        await field.on_change(None)
        gate.set()
        await first
        return page

    shown = texts(run(scenario()))
    assert "70,00 UAH" in shown and "50,00 UAH" not in shown


def test_history_lists_server_items_newest_first(monkeypatch):
    items = [HistoryItem("a", CURRENCY, "USD", CURRENCY, "UAH", 100.0, 4150.0, STAMP),
             HistoryItem("b", CRYPTO, "BTC", CURRENCY, "USD", 0.5, 40500.0, STAMP),
             HistoryItem("c", METAL, "GOLD", CURRENCY, "UAH", 2.5, 9000.0, STAMP)]
    _, page, _, _ = open_page(monkeypatch, history=items)
    shown = texts(page)
    assert "Історія" in shown
    lines = [t for t in shown if "→" in t]
    # метали ще не завантажені, тож замість назви показується код
    assert lines == ["100,00 USD → 4 150,00 UAH", "0,5 BTC → 40 500,00 USD", "2,5 г (GOLD) → 9 000,00 UAH"]
    assert shown.index("100,00 USD → 4 150,00 UAH") < shown.index("0,5 BTC → 40 500,00 USD")
    assert any(len(t) == 11 and t[2] == "." and t[5] == " " for t in shown)  # 06.12 12:00


def test_empty_history_message(monkeypatch):
    _, page, _, _ = open_page(monkeypatch, history=[])
    assert "Історія" in texts(page) and "Конвертацій ще не було" in texts(page)


def test_history_is_reloaded_after_each_conversion(monkeypatch):
    ctx, page, calls, _ = open_page(monkeypatch, history=lambda n: [hist(i, 100.0 + i) for i in range(n)][::-1])
    assert "Конвертацій ще не було" not in texts(page)   # одна конвертація вже є після відкриття сторінки
    count = len([t for t in texts(page) if "→" in t])
    field = amount_field(page)
    field.value = "5"
    run(field.on_change(None))
    assert len([t for t in texts(page) if "→" in t]) == count + 1


def test_history_error_does_not_block_conversion(monkeypatch):
    _, page, calls, _ = open_page(monkeypatch, fail_history=True)
    shown = texts(page)
    assert "41,50 UAH" in shown and "Конвертацій ще не було" in shown
    assert not [t for t in shown if "звʼязатися" in t]


def test_history_uses_metal_names_when_options_are_loaded(monkeypatch):
    items = [HistoryItem("c", METAL, "GOLD", CURRENCY, "UAH", 2.5, 9000.0, STAMP)]
    _, page, _, _ = open_page(monkeypatch, history=items)
    from_type, _, _, _ = dropdowns(page)
    select(from_type, METAL)  # завантажує метали -> назва «Золото» з'являється в історії
    assert "2,5 г (Золото) → 9 000,00 UAH" in texts(page)
