"""Усі метали — кнопка «Усі» в секції «Метали» на головній."""
from services.rates_service import fetch_metals

from pages.rates_list import build_list


def build(ctx):
    return build_list(ctx, "Метали", fetch_metals, caption="ціна за грам")
