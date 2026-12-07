"""Логіка гри «Знайди предмети» (GD-8): категорії, влучання кліком, завантаження предметів із JSON."""
import json
from pathlib import Path

from sqlalchemy import func, select

from app.models.scene_item import SceneItem

SCENE_KEY = "world"
# Розмір картинки сцени в пікселях: потрібен, щоб відступ при кліку не залежав від пропорцій
SCENE_WIDTH_PX = 2576
SCENE_HEIGHT_PX = 1438
# Розмір рамки предмета, доданого вручну (середній серед розставлених): частки ширини й висоти картинки
DEFAULT_ITEM_W = 0.014
DEFAULT_ITEM_H = 0.027
# Запас навколо предмета: пальцем у дрібний предмет складно потрапити точно
HIT_PADDING_PX = 14

# ключ -> (назва для гравця, бали за знайдений предмет); порядок = порядок у нижній панелі
CATEGORIES: dict[str, tuple[str, int]] = {
    "coin": ("Монета", 5),
    "lantern": ("Ліхтарик", 10),
    "scales": ("Терези", 10),
    "key": ("Ключ", 15),
    "scroll": ("Сувій", 15),
    "parrot": ("Папуга", 15),
    "watch": ("Годинник", 20),
    "chest": ("Скринька", 20),
}

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "scene_world.json"


def find_hit(items, x: float, y: float):
    """Предмет, у рамку (з запасом) якого потрапив клік; якщо таких кілька — найближчий до центру."""
    best, best_dist = None, None
    for item in items:
        dx = abs(x - item.x) * SCENE_WIDTH_PX
        dy = abs(y - item.y) * SCENE_HEIGHT_PX
        if dx <= item.w * SCENE_WIDTH_PX / 2 + HIT_PADDING_PX and dy <= item.h * SCENE_HEIGHT_PX / 2 + HIT_PADDING_PX:
            dist = dx * dx + dy * dy
            if best is None or dist < best_dist:
                best, best_dist = item, dist
    return best


def load_scene_items(db, path: Path = DATA_FILE, scene: str = SCENE_KEY) -> int:
    """Додає предмети з JSON (формат tools/game_scene/place_items.py), якщо для сцени їх ще немає."""
    if db.scalar(select(func.count()).select_from(SceneItem).where(SceneItem.scene == scene)):
        return 0
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = [
        SceneItem(scene=scene, category=row["category"], x=row["x"], y=row["y"], w=row["w"], h=row["h"],
                  points=CATEGORIES[row["category"]][1])
        for row in data["items"]
    ]
    db.add_all(rows)
    db.commit()
    return len(rows)
