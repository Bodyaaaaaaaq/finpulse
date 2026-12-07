"""Гра «Знайди предмети» (GD-8, сервер — /game/scene).

- fetch_scene: прогрес гравця (категорії, лічильники, уже знайдені предмети);
- send_click: клік по картинці; чи влучив гравець у предмет, вирішує сервер;
- apply_find / hits_found: чисті функції для оновлення стану на клієнті без повторного запиту.
"""
from dataclasses import dataclass, replace

from services.api_client import ApiClient, api as default_api

SCENE_SRC = "/scenes/world.jpg"  # файл у client/assets
SCENE_WIDTH_PX = 2576            # розмір оригіналу картинки; потрібен, щоб відступи не залежали від масштабу
SCENE_HEIGHT_PX = 1438
SCENE_ASPECT = SCENE_WIDTH_PX / SCENE_HEIGHT_PX
HIT_PADDING_PX = 14              # як на сервері (app/services/scene.py)


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    total: int
    found: int


@dataclass(frozen=True)
class FoundItem:
    id: str
    category: str
    x: float  # центр, частка ширини картинки 0..1
    y: float
    w: float
    h: float
    points: int


@dataclass(frozen=True)
class Overlay:
    """Предмет, доданий адміном: його немає на картинці сцени, тому значок малюється поверх неї."""

    id: str
    category: str
    x: float
    y: float
    w: float
    h: float


@dataclass(frozen=True)
class SceneState:
    total_items: int
    found_count: int
    completed: bool
    categories: tuple
    found: tuple
    overlays: tuple = ()


@dataclass(frozen=True)
class ClickResult:
    found: bool
    item: FoundItem | None
    points_earned: int
    total_points: int | None
    found_count: int
    total_items: int
    completed: bool


def _item(row: dict) -> FoundItem:
    return FoundItem(id=str(row["id"]), category=row["category"], x=float(row["x"]), y=float(row["y"]),
                     w=float(row["w"]), h=float(row["h"]), points=int(row["points"]))


def _scene(data: dict) -> SceneState:
    return SceneState(
        total_items=int(data["totalItems"]),
        found_count=int(data["foundCount"]),
        completed=bool(data["completed"]),
        categories=tuple(Category(c["key"], c["label"], int(c["total"]), int(c["found"])) for c in data["categories"]),
        found=tuple(_item(row) for row in data["found"]),
        overlays=tuple(Overlay(id=str(o["id"]), category=o["category"], x=float(o["x"]), y=float(o["y"]),
                               w=float(o["w"]), h=float(o["h"])) for o in data.get("overlays") or []),
    )


def _click(data: dict) -> ClickResult:
    total = data.get("totalPoints")
    return ClickResult(
        found=bool(data["found"]),
        item=_item(data["item"]) if data.get("item") else None,
        points_earned=int(data.get("pointsEarned") or 0),
        total_points=None if total is None else int(total),
        found_count=int(data["foundCount"]),
        total_items=int(data["totalItems"]),
        completed=bool(data["completed"]),
    )


async def fetch_scene(client: ApiClient = default_api) -> SceneState:
    return _scene(await client.get("/game/scene"))


async def send_click(x: float, y: float, client: ApiClient = default_api) -> ClickResult:
    return _click(await client.post("/game/scene/click", json={"x": round(x, 5), "y": round(y, 5)}))


def apply_find(state: SceneState, result: ClickResult) -> SceneState:
    """Стан після успішного кліку: предмет додається до знайдених, лічильник його категорії росте."""
    if not result.found or result.item is None or any(i.id == result.item.id for i in state.found):
        return state
    categories = tuple(replace(c, found=c.found + 1) if c.key == result.item.category else c
                       for c in state.categories)
    return replace(state, found_count=result.found_count, total_items=result.total_items,
                   completed=result.completed, categories=categories, found=state.found + (result.item,))


def hits_found(state: SceneState, x: float, y: float) -> bool:
    """Клік потрапив у вже знайдений предмет: запит на сервер не потрібен."""
    for item in state.found:
        dx = abs(x - item.x) * SCENE_WIDTH_PX
        dy = abs(y - item.y) * SCENE_HEIGHT_PX
        if dx <= item.w * SCENE_WIDTH_PX / 2 + HIT_PADDING_PX and dy <= item.h * SCENE_HEIGHT_PX / 2 + HIT_PADDING_PX:
            return True
    return False
