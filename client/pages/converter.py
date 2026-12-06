"""Конвертер (FE-7): два списки «тип + актив» (валюта / криптовалюта / метал), сума, кнопка swap, результат.

Результат рахується сервером (POST /converter, BE-5) автоматично: після паузи у введенні суми
і після будь-якої зміни типу чи активу. Відповідь на застарілий запит відкидається.
"""
import asyncio
from typing import Optional

import flet as ft

from components.card import Card
from components.form import FIELD_BG, labeled, link_button, page_column, text_field
from components.header import Header
from components.loading_spinner import LoadingSpinner
from services.api_client import ApiError
from services.converter_service import (ASSET_TYPES, CURRENCY, AmountError, AssetOption, convert, fetch_history,
                                        fetch_options, format_history_line, format_history_time,
                                        format_rate, format_with_unit, parse_amount, unit_label)
from services.rates_service import format_time
from theme import MUTED, NEGATIVE, PRIMARY

AMOUNT_DELAY = 0.4      # пауза після останнього символу, щоб не слати запит на кожну цифру
DEFAULT_AMOUNT = "1"
SIDES = ("from", "to")


def _dropdown(hint: str) -> ft.Dropdown:
    return ft.Dropdown(
        hint_text=hint, filled=True, bgcolor=FIELD_BG, text_size=16, menu_height=320,
        border=ft.OutlineInputBorder(border_radius=ft.BorderRadius.all(15),
                                     side=ft.BorderSide(0, ft.Colors.TRANSPARENT)),
        content_padding=ft.Padding(left=16, top=12, right=12, bottom=12),
    )


def build(ctx) -> ft.Control:
    state = {
        "from_type": CURRENCY, "from_code": "USD", "to_type": CURRENCY, "to_code": "UAH",
        "options": {},            # тип -> список AssetOption (вантажимо з сервера при першому виборі типу)
        "result": None,           # {"amount": "...", "rate": "...", "time": "..."} — уже відформатоване
        "error": "", "loading": False, "request": 0,
        "history": [],            # останні конвертації з сервера, найновіші першими
    }
    type_dd = {side: _dropdown("Тип") for side in SIDES}
    code_dd = {side: _dropdown("Актив") for side in SIDES}
    for side in SIDES:
        type_dd[side].options = [ft.DropdownOption(key=code, text=label) for code, label in ASSET_TYPES]
    amount = text_field("Сума", keyboard_type=ft.KeyboardType.NUMBER)
    amount.value = DEFAULT_AMOUNT
    amount_label = ft.Text("", size=13, weight=ft.FontWeight.W_600, color=MUTED)
    body = ft.Column(spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    history_box = ft.Column(spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def option(asset_type: str, code: str) -> Optional[AssetOption]:
        return next((o for o in state["options"].get(asset_type, []) if o.code == code), None)

    def sync() -> None:
        """Переносить стан у списки й підпис суми."""
        for side in SIDES:
            asset_type, code = state[f"{side}_type"], state[f"{side}_code"]
            items = state["options"].get(asset_type, [])
            type_dd[side].value = asset_type
            code_dd[side].options = [ft.DropdownOption(key=o.code, text=o.label) for o in items]
            code_dd[side].value = code if option(asset_type, code) else None
            code_dd[side].disabled = not items
        unit = unit_label(state["from_type"], option(state["from_type"], state["from_code"]))
        amount_label.value = f"Сума ({unit})" if unit else "Сума"

    def render() -> None:
        controls: list[ft.Control] = []
        if state["error"]:
            controls.append(ft.Text(state["error"], color=NEGATIVE, size=14, weight=ft.FontWeight.W_500))
            if not option(state["from_type"], state["from_code"]):  # список так і не завантажився
                controls.append(ft.Row([link_button("Повторити", on_retry)], alignment=ft.MainAxisAlignment.CENTER))
        if state["loading"]:
            controls.append(LoadingSpinner())
        elif state["result"]:
            result = state["result"]
            lines: list[ft.Control] = [
                ft.Text("Результат", size=13, weight=ft.FontWeight.W_600, color=MUTED),
                ft.Text(result["amount"], size=30, weight=ft.FontWeight.W_800, selectable=True),
                ft.Text(result["rate"], size=14, weight=ft.FontWeight.W_600, color=MUTED),
            ]
            if result["time"]:
                lines.append(ft.Text(f"Дані станом на {result['time']}", size=13, color=MUTED))
            controls.append(Card(ft.Column(lines, spacing=4, horizontal_alignment=ft.CrossAxisAlignment.START),
                                 padding=16))
        body.controls = controls
        history_box.controls = [ft.Text("Історія", size=20, weight=ft.FontWeight.W_700)] + (
            [history_row(i) for i in state["history"]] if state["history"]
            else [Card(ft.Text("Конвертацій ще не було", color=MUTED))])

    def history_row(item) -> ft.Control:
        return Card(ft.Row([
            ft.Text(format_history_line(item, state["options"]), size=15, weight=ft.FontWeight.W_600, expand=True),
            ft.Text(format_history_time(item.created_at), size=13, color=MUTED),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER), padding=12)

    async def load_history() -> None:
        try:
            state["history"] = await fetch_history()
        except Exception:
            pass  # історія — другорядне: збій не заважає конвертувати, лишається попередній список

    def refresh() -> None:
        sync()
        render()
        ctx.page.update()

    async def ensure_options(asset_type: str) -> bool:
        if asset_type in state["options"]:
            return True
        try:
            items = await fetch_options(asset_type)
        except ApiError as e:
            state["error"] = e.message
            return False
        except Exception:
            state["error"] = "Сталася помилка"
            return False
        if not items:  # порожній список не кешуємо: наступна спроба спитає сервер знову
            state["error"] = "Курси поки недоступні"
            return False
        state["options"][asset_type] = items
        return True

    async def recalc() -> None:
        state["request"] += 1
        mine = state["request"]
        try:
            value = parse_amount(amount.value)
        except AmountError as e:
            state.update(error=e.args[0], result=None, loading=False)
            refresh()
            return
        from_type, from_code = state["from_type"], state["from_code"]
        to_type, to_code = state["to_type"], state["to_code"]
        if not (option(from_type, from_code) and option(to_type, to_code)):
            return  # актив ще не вибрано (скажімо, список не завантажився)
        state.update(error="", loading=True)
        refresh()
        try:
            data = await convert(from_type, from_code, to_type, to_code, value)
        except ApiError as e:
            data, error = None, e.message
        except Exception:
            data, error = None, "Сталася помилка"
        else:
            error = ""
        if mine != state["request"]:
            return  # користувач змінив суму чи актив — ця відповідь застаріла
        from_option, to_option = option(from_type, from_code), option(to_type, to_code)
        state.update(loading=False, error=error, result=None)
        if data is not None:
            state["result"] = {
                "amount": format_with_unit(data.amount_to, to_type, to_option),
                "rate": format_rate(data.rate, from_type, from_option, to_type, to_option),
                "time": format_time(data.updated_at),
            }
            await load_history()  # сервер щойно додав цю конвертацію в історію
            if mine != state["request"]:
                return
        refresh()

    async def on_amount(e=None) -> None:
        typed = amount.value or ""
        await asyncio.sleep(AMOUNT_DELAY)
        if (amount.value or "") == typed:
            await recalc()

    async def on_type(side: str, e=None) -> None:
        new_type = type_dd[side].value
        if not new_type or new_type == state[f"{side}_type"]:
            return
        if not await ensure_options(new_type):
            refresh()  # повертає список на попередній тип і показує помилку
            return
        state[f"{side}_type"] = new_type
        state[f"{side}_code"] = state["options"][new_type][0].code
        state["error"] = ""
        await recalc()
        refresh()

    async def on_code(side: str, e=None) -> None:
        code = code_dd[side].value
        if not code or code == state[f"{side}_code"]:
            return
        state[f"{side}_code"] = code
        await recalc()

    async def on_swap(e=None) -> None:
        state.update(from_type=state["to_type"], to_type=state["from_type"],
                     from_code=state["to_code"], to_code=state["from_code"])
        await recalc()
        refresh()

    async def on_retry(e=None) -> None:
        state["error"] = ""
        await init()

    async def init() -> None:
        state.update(loading=True, error="")
        refresh()
        ok = await ensure_options(CURRENCY)
        await load_history()
        state["loading"] = False
        if ok:
            await recalc()
        refresh()

    for side in SIDES:
        type_dd[side].on_select = lambda e, s=side: on_type(s, e)
        code_dd[side].on_select = lambda e, s=side: on_code(s, e)
    amount.on_change = on_amount
    amount.on_submit = lambda e: recalc()

    swap = ft.IconButton(icon=ft.Icons.SWAP_VERT, icon_color="white", bgcolor=PRIMARY, icon_size=26,
                         tooltip="Поміняти місцями", on_click=on_swap)

    def pair(label: str, side: str) -> ft.Control:
        return labeled(label, ft.Row([ft.Container(type_dd[side], expand=2), ft.Container(code_dd[side], expand=3)],
                                     spacing=8))

    form = ft.Column([
        pair("З", "from"),
        ft.Row([swap], alignment=ft.MainAxisAlignment.CENTER),
        pair("У", "to"),
        ft.Column([amount_label, amount], spacing=6, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
    ], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    sync()
    render()
    ctx.page.run_task(init)
    return page_column(ctx, [Header("Конвертер"), form, body, history_box])
