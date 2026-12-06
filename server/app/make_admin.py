"""Призначити або забрати права адміністратора (GD-6).

Запуск з папки server:
    python -m app.make_admin ivan@gmail.com            # зробити адміністратором
    python -m app.make_admin ivan@gmail.com --remove   # забрати права
"""
import sys

from sqlalchemy import update

from app.database import SessionLocal
from app.models.user import User


def set_admin(email: str, value: bool = True) -> bool:
    """Повертає False, якщо користувача з таким email немає."""
    with SessionLocal() as db:
        result = db.execute(update(User).where(User.email == email.strip().lower()).values(is_admin=value))
        db.commit()
        return result.rowcount == 1


def main(argv: list[str]) -> int:
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    value = "--remove" not in argv
    if not set_admin(argv[0], value):
        print(f"Користувача {argv[0]} не знайдено. Спершу зареєструйтеся в додатку.")
        return 1
    print(f"{argv[0]}: {'тепер адміністратор' if value else 'права адміністратора забрано'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
