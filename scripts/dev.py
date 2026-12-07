"""Локальний запуск FinPulse одним кроком: база даних -> міграції -> сервер -> клієнт.

Запускається через run.bat у корені репозиторію (використовує server/.venv).
Лише стандартна бібліотека, щоб працювати до встановлення залежностей.

Режими:
    run.bat             база + міграції + сервер (окреме вікно) + клієнт (веб)
    run.bat desktop     те саме, але клієнт у вікні Flet
    run.bat server      без клієнта (база + міграції + сервер у цьому вікні)

Після міграцій скрипт завантажує предмети гри (якщо їх ще немає) і у фоні оновлює курси валют,
крипти, металів та новини (server/app/jobs/bootstrap.py).
"""
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "server"
CLIENT = ROOT / "client"
ENV_FILE = SERVER / ".env"
ENV_EXAMPLE = SERVER / ".env.example"
IS_WINDOWS = os.name == "nt"

DOCKER_CONTAINER = "finpulse-db"
PLACEHOLDER_URL_PARTS = ("user:password@",)


def say(message: str) -> None:
    print(f"[FinPulse] {message}", flush=True)


def fail(message: str) -> "NoReturn":  # noqa: F821
    print(f"\n[FinPulse] ПОМИЛКА: {message}\n", flush=True)
    sys.exit(1)


# ---------- .env ----------
def read_env(path: Path) -> dict:
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    return values


def ensure_env(path: Path = ENV_FILE, example: Path = ENV_EXAMPLE) -> dict:
    """Створює server/.env з прикладу, сам генерує JWT_SECRET і перевіряє DATABASE_URL."""
    if not path.exists():
        shutil.copyfile(example, path)
        say("Створено server/.env із .env.example")

    text = path.read_text(encoding="utf-8")
    values = read_env(path)

    if not values.get("JWT_SECRET"):
        secret = secrets.token_hex(32)
        lines, replaced = [], False
        for line in text.splitlines():
            if line.strip().startswith("JWT_SECRET=") and not replaced:
                line, replaced = f"JWT_SECRET={secret}", True
            lines.append(line)
        if not replaced:
            lines.append(f"JWT_SECRET={secret}")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        say("Згенеровано JWT_SECRET у server/.env")
        values = read_env(path)

    url = values.get("DATABASE_URL", "")
    if not url or any(part in url for part in PLACEHOLDER_URL_PARTS):
        fail(
            "у server/.env у DATABASE_URL залишилися значення з шаблону.\n"
            "Вкажіть свій пароль PostgreSQL, наприклад:\n"
            "  DATABASE_URL=postgresql+psycopg://postgres:ВАШ_ПАРОЛЬ@localhost:5432/finpulse"
        )
    return values


# ---------- база даних ----------
def db_endpoint(url: str) -> tuple:
    parsed = urlparse(url)
    return parsed.hostname or "localhost", parsed.port or 5432


def port_open(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_port(host: str, port: int, seconds: float = 30.0) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if port_open(host, port):
            return True
        time.sleep(1)
    return False


def start_windows_service() -> bool:
    """Запускає службу PostgreSQL (потрібні права адміністратора, якщо служба зупинена)."""
    if not IS_WINDOWS:
        return False
    command = "Get-Service '*postgres*' -ErrorAction SilentlyContinue | Start-Service -ErrorAction SilentlyContinue"
    result = subprocess.run(["powershell", "-NoProfile", "-Command", command],
                            capture_output=True, text=True)
    return result.returncode == 0


def start_docker_container(url: str) -> bool:
    """Запасний варіант: PostgreSQL у Docker (контейнер finpulse-db)."""
    if shutil.which("docker") is None:
        return False
    if subprocess.run(["docker", "start", DOCKER_CONTAINER], capture_output=True).returncode == 0:
        return True
    parsed = urlparse(url)
    created = subprocess.run(
        ["docker", "run", "-d", "--name", DOCKER_CONTAINER,
         "-e", f"POSTGRES_PASSWORD={parsed.password or 'postgres'}",
         "-e", f"POSTGRES_DB={(parsed.path or '/finpulse').lstrip('/')}",
         "-p", f"{parsed.port or 5432}:5432",
         "-v", "finpulse-data:/var/lib/postgresql/data", "postgres:16"],
        capture_output=True,
    )
    return created.returncode == 0


def ensure_database(url: str) -> None:
    host, port = db_endpoint(url)
    if port_open(host, port):
        say(f"PostgreSQL уже працює ({host}:{port})")
        return
    if host not in ("localhost", "127.0.0.1", "::1"):
        fail(f"база {host}:{port} недоступна. Перевірте мережу або DATABASE_URL.")

    say("PostgreSQL не відповідає, запускаю...")
    if start_windows_service() and wait_port(host, port, 20):
        say("Службу PostgreSQL запущено")
        return
    if start_docker_container(url) and wait_port(host, port, 40):
        say(f"PostgreSQL запущено в Docker (контейнер {DOCKER_CONTAINER})")
        return
    fail(
        f"не вдалося запустити PostgreSQL на {host}:{port}.\n"
        "  1) Запустіть run.bat від імені адміністратора (щоб стартувала служба PostgreSQL), або\n"
        "  2) запустіть службу вручну (services.msc -> postgresql-x64-...), або\n"
        "  3) встановіть Docker Desktop: скрипт сам створить контейнер finpulse-db."
    )


def ensure_database_exists(url: str) -> None:
    """Створює порожню базу (finpulse), якщо її ще немає. Потрібен psycopg з server/.venv."""
    import psycopg  # встановлено з server/requirements.txt

    parsed = urlparse(url)
    name = (parsed.path or "/finpulse").lstrip("/")
    conninfo = dict(host=parsed.hostname or "localhost", port=parsed.port or 5432,
                    user=parsed.username, password=parsed.password, dbname="postgres",
                    connect_timeout=5)
    try:
        with psycopg.connect(**conninfo, autocommit=True) as conn:
            exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
            if not exists:
                conn.execute(f'CREATE DATABASE "{name}"')
                say(f"Створено базу даних {name}")
    except psycopg.OperationalError as e:
        fail(f"не вдалося підключитися до PostgreSQL: {str(e).strip()}\n"
             "Перевірте користувача й пароль у DATABASE_URL (server/.env).")


# ---------- сервер і клієнт ----------
def run_migrations() -> None:
    say("Застосовую міграції (alembic upgrade head)...")
    result = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=SERVER)
    if result.returncode != 0:
        fail("міграції не застосувалися (дивіться повідомлення вище).")


def load_game_data() -> None:
    """Предмети гри «Знайди предмети» (додаються лише якщо їх ще немає). Помилка не зупиняє запуск."""
    say("Завантажую предмети гри...")
    result = subprocess.run([sys.executable, "-m", "app.jobs.bootstrap", "game"], cwd=SERVER)
    if result.returncode != 0:
        say("Не вдалося завантажити предмети гри (дивіться повідомлення вище), продовжую без цього.")


def start_rates_update() -> subprocess.Popen:
    """Курси валют, крипти, металів і новини оновлюються у фоні, поки стартує сервер."""
    say("Оновлюю курси у фоні (може тривати кілька секунд)...")
    return subprocess.Popen([sys.executable, "-m", "app.jobs.bootstrap", "rates"], cwd=SERVER)


def server_port(values: dict) -> int:
    return int(values.get("PORT") or os.getenv("PORT") or 8000)


def start_server(port: int, own_window: bool) -> subprocess.Popen:
    say(f"Запускаю сервер на http://127.0.0.1:{port} ...")
    kwargs = {}
    if IS_WINDOWS and own_window:
        kwargs["creationflags"] = subprocess.CREATE_NEW_CONSOLE  # окреме вікно з логами сервера
    return subprocess.Popen([sys.executable, "run.py"], cwd=SERVER,
                            env={**os.environ, "PORT": str(port)}, **kwargs)


def wait_health(port: int, seconds: float = 30.0) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
                if r.status == 200:
                    return True
        except OSError:
            pass
        time.sleep(1)
    return False


def main(argv: list) -> int:
    mode = argv[0].lower() if argv else "web"
    values = ensure_env()
    url = values["DATABASE_URL"]

    ensure_database(url)
    ensure_database_exists(url)
    run_migrations()
    load_game_data()
    rates = start_rates_update()

    port = server_port(values)
    server = start_server(port, own_window=(mode != "server"))
    try:
        if not wait_health(port):
            fail("сервер не відповів на /api/health. Перегляньте його вікно/лог.")
        say(f"Сервер працює: http://127.0.0.1:{port}/api/docs")

        if mode == "server":
            say("Режим «server»: клієнт не запускається. Ctrl+C — зупинити сервер.")
            server.wait()
            return 0

        client_args = ["desktop"] if mode == "desktop" else []
        say("Запускаю клієнт...")
        client = CLIENT / ("run.bat" if IS_WINDOWS else "run.sh")
        if not client.exists():
            fail(f"не знайдено {client.name} у client/.")
        return subprocess.call([str(client), *client_args], cwd=CLIENT)
    finally:
        if rates.poll() is None:
            rates.terminate()
        if server.poll() is None:
            server.terminate()
            say("Сервер зупинено")


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(0)
