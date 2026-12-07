"""Дані, які потрібні одразу після запуску (викликається з run.bat через scripts/dev.py).

    python -m app.jobs.bootstrap game    # предмети гри «Знайди предмети» (лише якщо їх ще немає)
    python -m app.jobs.bootstrap rates   # свіжі курси валют, крипти, металів і новини
    python -m app.jobs.bootstrap         # обидва кроки

Помилки не зупиняють запуск: якщо інтернету немає, сервер працює зі старими даними.
"""
import logging
import sys

from app.database import SessionLocal
from app.jobs.rates_updater import update_all_rates
from app.services.scene import load_scene_items

logger = logging.getLogger(__name__)


def load_game() -> None:
    try:
        with SessionLocal() as db:
            added = load_scene_items(db)
        logger.info("game scene items: %s", f"{added} added" if added else "already loaded")
    except Exception:
        logger.exception("game scene items load failed")


def update_rates() -> None:
    update_all_rates()  # кожен крок усередині сам ловить свої помилки


def main(argv: list) -> None:
    logging.basicConfig(level=logging.INFO, format="[%(name)s] %(message)s")
    step = argv[0] if argv else "all"
    if step not in ("game", "rates", "all"):
        raise SystemExit("Використання: python -m app.jobs.bootstrap [game|rates]")
    if step in ("game", "all"):
        load_game()
    if step in ("rates", "all"):
        update_rates()


if __name__ == "__main__":
    main(sys.argv[1:])
