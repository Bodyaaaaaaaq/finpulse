"""Гра «Знайди предмети» на великій картинці (GD-8). Обидві адреси вимагають входу.

GET  /game/scene        - прогрес гравця: категорії, лічильники, уже знайдені предмети.
POST /game/scene/click  - клік по картинці; сервер сам перевіряє, чи влучив гравець у предмет.
"""
from fastapi import APIRouter
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.dependencies import DbSession
from app.middleware.auth import CurrentUser
from app.models.scene_item import SceneFind, SceneItem
from app.models.user import User
from app.schemas.scene import CategoryOut, ClickRequest, ClickResult, FoundItemOut, OverlayOut, SceneOut
from app.services.scene import CATEGORIES, SCENE_KEY, find_hit

router = APIRouter(prefix="/game/scene", tags=["game"])


def _item_out(item: SceneItem) -> FoundItemOut:
    return FoundItemOut(id=item.id, category=item.category, x=item.x, y=item.y, w=item.w, h=item.h,
                        points=item.points)


def _items(db) -> list[SceneItem]:
    return list(db.scalars(select(SceneItem).where(SceneItem.scene == SCENE_KEY).order_by(SceneItem.id)))


def _found_ids(db, user_id) -> set:
    return set(db.scalars(select(SceneFind.item_id).where(SceneFind.user_id == user_id)))


@router.get("", response_model=SceneOut)
def get_scene(user: CurrentUser, db: DbSession):
    items = _items(db)
    found_ids = _found_ids(db, user.id)
    found = [item for item in items if item.id in found_ids]
    categories = []
    for key, (label, _points) in CATEGORIES.items():
        total = sum(1 for item in items if item.category == key)
        if total:
            categories.append(CategoryOut(key=key, label=label, total=total,
                                          found=sum(1 for item in found if item.category == key)))
    return SceneOut(
        scene=SCENE_KEY,
        total_items=len(items),
        found_count=len(found),
        completed=bool(items) and len(found) == len(items),
        categories=categories,
        found=[_item_out(item) for item in found],
        overlays=[OverlayOut(id=i.id, category=i.category, x=i.x, y=i.y, w=i.w, h=i.h) for i in items if i.overlay],
    )


@router.post("/click", response_model=ClickResult)
def click(data: ClickRequest, user: CurrentUser, db: DbSession):
    items = _items(db)
    found_ids = _found_ids(db, user.id)
    hit = find_hit([item for item in items if item.id not in found_ids], data.x, data.y)

    def result(**kw) -> ClickResult:
        count = len(found_ids) + (1 if kw.get("found") else 0)
        return ClickResult(found_count=count, total_items=len(items),
                           completed=bool(items) and count == len(items), **kw)

    if hit is None:
        return result(found=False)

    try:
        db.add(SceneFind(user_id=user.id, item_id=hit.id))
        db.flush()  # уникальність (користувач, предмет) спрацює тут, якщо запит повторили одночасно
    except IntegrityError:
        db.rollback()
        return result(found=False)

    db.execute(update(User).where(User.id == user.id).values(points=User.points + hit.points))
    db.commit()
    total = db.scalar(select(User.points).where(User.id == user.id))
    return result(found=True, item=_item_out(hit), points_earned=hit.points, total_points=total)
