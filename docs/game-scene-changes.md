# Гра «Знайди предмети»: що змінилось у проєкті

Для всієї команди. Зміни зроблено в межах задачі **FE-8** (Марущак Владислав) за участі Claude, але вони зачіпають
не лише клієнт: нижче по зонах відповідальності — що додано, що видалено, що потрібно перевірити.

**Статус:** зміни лежать у робочій папці гілки `feature/FE-7` (після злиття з `main`), **не закомічені й без PR**.
Перед PR їх варто розкласти по гілках `feature/FE-N` / `GD-N` / `BE-N` і віддати на рев'ю другій людині.

## 1. Коротко

Гра на `/game` більше не карта з координатами (flet-map, GD-1). Тепер це **одна велика намальована сцена**
з 25 прихованими предметами (8 видів): сцену можна рухати й масштабувати, торкання надсилається на сервер,
сервер вирішує, чи влучив гравець у предмет. У кожного гравця свій прогрес; бали нараховуються один раз за предмет.

## 2. Що змінилось у чиїй зоні

### Backend (BE)
| Що | Файли |
|---|---|
| Нові ендпоінти `GET /api/game/scene`, `POST /api/game/scene/click` | `server/app/routers/scene.py`, `server/app/schemas/scene.py` |
| Логіка: категорії, бали, перевірка влучання | `server/app/services/scene.py` |
| Підключення роутера | `server/app/main.py` (+1 імпорт, +1 `include_router`) |
| Тести | `server/tests/test_scene.py` (16 тестів) |

- Старі `GET /game/items` і `POST /game/items/{id}/collect` (BE-6) **не змінювались**, їхні тести проходять.
- Сервер не віддає координат ненайдених предметів (захист від підглядання); `GET /game/scene` повертає лише знайдені.
- Попадання: клік у рамку предмета + запас 14 px (на оригіналі 2576×1438). Розмір картинки зашито в `services/scene.py`
  (`SCENE_WIDTH_PX`, `SCENE_HEIGHT_PX`); у клієнті ті самі значення в `services/scene_service.py` — при заміні картинки міняти в обох місцях.
- Бали за знайдений предмет залежать від категорії (монета 5, ліхтарик/терези 10, ключ/сувій/папуга 15, годинник/скринька 20;
  разом 335 на гравця). Таблиця — `CATEGORIES` у `services/scene.py`.

**Контракт API** (усі адреси з префіксом `/api`, потрібен вхід, JSON у camelCase):

```
GET /game/scene
→ { scene, totalItems, foundCount, completed,
    categories: [{ key, label, total, found }],
    found: [{ id, category, x, y, w, h, points }] }       # x, y, w, h — частки розміру картинки (0..1)

POST /game/scene/click   { "x": 0.25, "y": 0.89 }          # x, y в межах 0..1, інакше 422
→ { found, item|null, pointsEarned, totalPoints|null, foundCount, totalItems, completed }
```
Промах і повторний клік по вже знайденому предмету повертають `found: false`, бали не змінюються.

### База даних (DB)
- **Нова міграція** `server/alembic/versions/a3f1c9d2b7e4_create_scene_items_and_finds.py`, `down_revision = 2f015af6708c`
  (остання на момент змін — `create_news_table`). **Якщо хтось додав міграцію після неї — буде два head:** змініть
  `down_revision` на актуальний head (`alembic heads`).
- Нові таблиці: `scene_items` (категорія, x, y, w, h, бали, ключ сцени) і `scene_finds`
  (користувач + предмет, унікальна пара; видаляється каскадно разом із користувачем і предметом).
- Моделі: `server/app/models/scene_item.py` (`SceneItem`, `SceneFind`), реєстрація в `models/__init__.py`.
- Дані: `server/app/data/scene_world.json` (25 предметів). Завантаження — `load_scene_items()`, лише якщо таблиця для сцени порожня.
- `server/app/seed.py`: +1 рядок імпорту й виклик `load_scene_items` наприкінці `main()`. Таблиця `game_items` не змінювалась.

### Гра / DevOps (GD)
- **`game_spawner` і таймер `deploy/finpulse-spawner.*` не змінювались**, але створюють предмети лише для **старого**
  режиму (`game_items`, координати). Нова гра їх не використовує. Рішення (залишити чи вимкнути) — за вами.
- Деплой: після `alembic upgrade head` потрібно один раз виконати `python -m app.jobs.bootstrap game`
  (завантажити предмети; повторні запуски нічого не дублюють). У `deploy/README.md` цього кроку поки немає.
- Нове: `server/app/jobs/bootstrap.py` — кроки `game` (предмети) і `rates` (курси валют, крипти, металів, новини).
- CI: `ruff check .` проходить (виправлено порядок імпортів у `seed.py` і `routers/scene.py`); локально 121 серверних тестів
  (було 105). Сам CI і міграцію на **PostgreSQL** не запускали: міграцію перевірено лише як SQL-вивід і через тести на SQLite.

### Frontend (FE)
| Що | Файли |
|---|---|
| Нова сторінка гри | `client/pages/game.py` (переписано) |
| Нижня панель категорій | `client/components/item_panel.py` (новий) |
| Запити до `/game/scene`, оновлення стану | `client/services/scene_service.py` (новий) |
| Сцена й іконки | `client/assets/scenes/world.jpg` (2576×1438, ≈1 МБ), `client/assets/items/*.png` |
| Тести | `client/tests/test_game_page.py` (переписано), `client/tests/test_scene_service.py` (новий) |
| Мітка меню «Інше» | `client/pages/more.py`: «Гра «Знайди предмети»» |
| Документація | `client/README.md` (розділ про гру) |

**Видалено** (залишились в історії git, коміт GD-1 `da68d76`):
`client/components/map_marker.py`, `client/services/game_service.py`, `client/tests/test_game_service.py`,
змінні `GAME_CENTER_LAT/LNG/GAME_ZOOM` у `client/config.py`, залежність `flet-map` у `client/requirements.txt`.
Після оновлення варто перевстановити залежності клієнта. Клієнтських тестів — 312, усі проходять.

### Запуск (`run.bat` / `scripts/dev.py`)
Після міграцій скрипт тепер (1) завантажує предмети гри і (2) у фоні оновлює курси та новини. Обидва кроки не зупиняють
запуск при помилці (наприклад, без інтернету). Запуск `run.bat` повністю на чужій машині не перевірявся.

### Інструменти
`tools/game_scene/` — скрипти й спрайти, якими розставлено предмети; README всередині (як зробити іншу розстановку:
`--seed`, `--total`, `--size`, `--tint`). Для роботи гри не потрібні.

## 3. Як перевірити
1. `run.bat` → у вікні мають з'явитись «Завантажую предмети гри…» і «Оновлюю курси у фоні…».
2. Увійти → «Гра»: «Знайдено: 0 з 25», внизу 8 категорій з лічильниками.
3. Знайти предмет (наприклад, золоту монету біля парку з фонтанами): зелене коло, «+5 балів!», баланс зростає.
4. `pytest` у `server` (121) і у `client` (312); `ruff check .` у `server`.

## 4. Питання до команди
1. **ТЗ.** Пункти 4.3, 5.2, 5.4 описують гру на карті з геолокацією (збір з відстані до 50 м). Нова гра цьому не відповідає — потрібно узгодити (команда/викладач) і, за потреби, оновити ТЗ.
2. Залишати старі `/game/items`, `game_items` і `game_spawner` чи прибрати разом із таймером у `deploy/`?
3. Бали за предмети (5–20) узгодити з цінами призів у магазині (50–300).
4. Видалення клієнтської карти (GD-1) — узгодити з автором GD-1.
5. Картинка сцени й спрайти згенеровані нейромережею: перевірити, чи це прийнятно за умовами курсу/ліцензії.
6. Розмір репозиторію: `client/assets` (≈1,2 МБ) і `tools/game_scene` (≈1,2 МБ, у т. ч. оригінал сцени без предметів).

## 5. Повний перелік файлів
**Нові:** `server/app/models/scene_item.py`, `server/app/services/scene.py`, `server/app/schemas/scene.py`,
`server/app/routers/scene.py`, `server/app/jobs/bootstrap.py`, `server/app/data/scene_world.json`,
`server/alembic/versions/a3f1c9d2b7e4_create_scene_items_and_finds.py`, `server/tests/test_scene.py`,
`client/components/item_panel.py`, `client/services/scene_service.py`, `client/tests/test_scene_service.py`,
`client/assets/scenes/world.jpg`, `client/assets/items/*.png` (8), `tools/game_scene/*`, `docs/game-scene-changes.md`.

**Змінені:** `server/app/main.py`, `server/app/models/__init__.py`, `server/app/seed.py`, `client/pages/game.py`,
`client/pages/more.py`, `client/config.py`, `client/requirements.txt`, `client/tests/test_game_page.py`, `client/README.md`,
`scripts/dev.py`.

**Видалені:** `client/components/map_marker.py`, `client/services/game_service.py`, `client/tests/test_game_service.py`.
