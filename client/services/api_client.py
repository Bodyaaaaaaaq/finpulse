"""Тонка обгортка над httpx для запитів до backend. Розширюється в FE-3…FE-9."""
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from config import API_URL
from state.auth_state import auth_state

TOKEN_COOKIE = "token"  # назва cookie, яку ставить сервер (BE-2)


class ApiError(Exception):
    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


class ApiClient:
    def __init__(self, base_url: str = API_URL, timeout: float = 10.0) -> None:
        self.base_url = base_url
        self.timeout = timeout
        # Викликається, коли сервер відповів 401 для вже залогіненого (токен прострочений) — router веде на /login.
        self.on_unauthorized: Callable[[], Awaitable[None]] | None = None

    async def request(self, method: str, path: str, *, json: Any = None,
                      params: dict | None = None) -> Any:
        headers = {}
        if auth_state.token:
            # Сервер читає токен із cookie (ТЗ 5.1), а не з Authorization.
            headers["Cookie"] = f"{TOKEN_COOKIE}={auth_state.token}"
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout) as client:
                response = await client.request(method, path, json=json, params=params, headers=headers)
        except httpx.HTTPError:
            raise ApiError("Не вдалося звʼязатися із сервером") from None

        new_token = response.cookies.get(TOKEN_COOKIE)
        if new_token:  # вхід або реєстрація: сервер видав токен
            auth_state.token = new_token

        if response.status_code >= 400:
            if response.status_code == 401 and auth_state.token and self.on_unauthorized:
                auth_state.clear()
                await self.on_unauthorized()
            message = "Сталася помилка"
            try:
                body = response.json()
                message = body.get("detail") or body.get("message") or message
            except ValueError:
                pass
            raise ApiError(str(message), response.status_code)
        return response.json() if response.content else None

    async def get(self, path: str, **kw: Any) -> Any:
        return await self.request("GET", path, **kw)

    async def post(self, path: str, **kw: Any) -> Any:
        return await self.request("POST", path, **kw)

    async def patch(self, path: str, **kw: Any) -> Any:
        return await self.request("PATCH", path, **kw)

    async def delete(self, path: str, **kw: Any) -> Any:
        return await self.request("DELETE", path, **kw)


api = ApiClient()
