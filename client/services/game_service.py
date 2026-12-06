"""Гра «Пошук предметів на карті» (GD-1, GD-2, сервер — BE-6).

- visible_bbox: яку область показує карта (flet-map повідомляє лише центр і масштаб, тому межі рахуємо самі);
- fetch_items: активні предмети в цій області (GET /game/items, ТЗ 5.2, 5.4);
- distance_m / COLLECT_RADIUS_M: чи можна зібрати предмет (ТЗ 4.3: не далі 50 м);
- collect_item: збір предмета (POST /game/items/:id/collect).
"""
import math
from dataclasses import dataclass

from services.api_client import ApiClient
from services.api_client import api as default_api

COLLECT_RADIUS_M = 50  # ТЗ 4.3; остаточно перевіряє сервер, клієнт лише підказує
EARTH_RADIUS_M = 6_371_000
TILE_SIZE = 256        # розмір плитки карти в пікселях (стандарт OpenStreetMap / Web Mercator)
MAX_LATITUDE = 85.05   # далі до полюсів проєкція Web Mercator не малює


@dataclass(frozen=True)
class GameItem:
    id: str
    latitude: float
    longitude: float
    points: int


@dataclass(frozen=True)
class CollectResult:
    points_earned: int
    total_points: int


@dataclass(frozen=True)
class BBox:
    min_lat: float
    min_lng: float
    max_lat: float
    max_lng: float

    def as_params(self) -> dict:
        """Параметри запиту GET /game/items (ТЗ 5.4)."""
        return {"minLat": round(self.min_lat, 6), "minLng": round(self.min_lng, 6),
                "maxLat": round(self.max_lat, 6), "maxLng": round(self.max_lng, 6)}

    def contains(self, lat: float, lng: float) -> bool:
        return self.min_lat <= lat <= self.max_lat and self.min_lng <= lng <= self.max_lng


def _to_pixels(lat: float, lng: float, world: float) -> tuple[float, float]:
    """Координати -> пікселі на "плоскій" карті світу розміром world x world (проєкція Web Mercator)."""
    lat = max(-MAX_LATITUDE, min(MAX_LATITUDE, lat))
    x = (lng + 180) / 360 * world
    sin_lat = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + sin_lat) / (1 - sin_lat)) / (4 * math.pi)) * world
    return x, y


def _to_coords(x: float, y: float, world: float) -> tuple[float, float]:
    lng = x / world * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / world))))
    return lat, lng


def visible_bbox(center_lat: float, center_lng: float, zoom: float,
                 width_px: float, height_px: float, margin: float = 1.25) -> BBox:
    """Область, яку видно на карті, з невеликим запасом (margin), щоб мітки біля краю не "вистрибували"."""
    world = TILE_SIZE * 2 ** zoom
    cx, cy = _to_pixels(center_lat, center_lng, world)
    half_w, half_h = width_px * margin / 2, height_px * margin / 2
    top_lat, left_lng = _to_coords(cx - half_w, cy - half_h, world)
    bottom_lat, right_lng = _to_coords(cx + half_w, cy + half_h, world)
    return BBox(
        min_lat=max(-90.0, bottom_lat), min_lng=max(-180.0, left_lng),
        max_lat=min(90.0, top_lat), max_lng=min(180.0, right_lng),
    )


def _item(row: dict) -> GameItem:
    return GameItem(id=str(row["id"]), latitude=float(row["latitude"]),
                    longitude=float(row["longitude"]), points=int(row["points"]))


async def fetch_items(bbox: BBox, client: ApiClient = default_api) -> list[GameItem]:
    data = await client.get("/game/items", params=bbox.as_params())
    return [_item(row) for row in data]


def distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Відстань у метрах за формулою гаверсинуса - та сама формула, що й на сервері (BE-6)."""
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (math.sin(d_lat / 2) ** 2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lng / 2) ** 2)
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


async def collect_item(item_id: str, lat: float, lng: float,
                       client: ApiClient = default_api) -> CollectResult:
    data = await client.post(f"/game/items/{item_id}/collect", json={"lat": lat, "lng": lng})
    return CollectResult(points_earned=int(data["pointsEarned"]), total_points=int(data["totalPoints"]))
