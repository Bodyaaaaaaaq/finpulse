# finpulse

## Швидкий запуск (Windows)

```powershell
run.bat            # база даних -> міграції -> сервер -> клієнт (веб)
run.bat desktop    # те саме, але клієнт у вікні Flet
run.bat server     # лише база + сервер
```

Перед першим запуском потрібні Python 3.12+ і PostgreSQL (служба запущена або Docker).
Скрипт сам створить `server/.env` і `JWT_SECRET`; у `server/.env` залишається вказати
пароль у `DATABASE_URL`:

```
DATABASE_URL=postgresql+psycopg://postgres:ВАШ_ПАРОЛЬ@localhost:5432/finpulse
```

Що робить `run.bat`: перевіряє, чи відповідає PostgreSQL (`localhost:5432`), при потребі
запускає службу або Docker-контейнер `finpulse-db`, створює базу `finpulse`, застосовує
міграції, запускає сервер в окремому вікні (`http://127.0.0.1:8000/api/docs`) і клієнт.
Службу PostgreSQL запускає лише якщо в тебе є права адміністратора; зазвичай вона вже
працює після встановлення.
