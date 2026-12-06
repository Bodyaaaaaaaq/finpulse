"""Місцезнаходження гравця для гри (GD-2) через flet-geolocator.

Повертає None, якщо геолокація недоступна (комп'ютер без GPS, користувач не дав дозволу,
браузер без HTTPS). Тоді сторінка гри вмикає демо-режим: гравець - у центрі карти.
"""
import asyncio
from typing import Optional

LOCATE_TIMEOUT = 10  # секунд: визначення позиції може тривати кілька секунд


async def get_player_position() -> Optional[tuple[float, float]]:
    try:
        import flet_geolocator as fg

        geo = fg.Geolocator()
        status = await asyncio.wait_for(geo.request_permission(), LOCATE_TIMEOUT)
        if status in (fg.GeolocatorPermissionStatus.DENIED, fg.GeolocatorPermissionStatus.DENIED_FOREVER):
            return None
        position = await asyncio.wait_for(geo.get_current_position(), LOCATE_TIMEOUT)
    except Exception:  # немає служби геолокації, тайм-аут, помилка платформи
        return None
    if position is None or position.latitude is None or position.longitude is None:
        return None
    return float(position.latitude), float(position.longitude)
