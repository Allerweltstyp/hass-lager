"""Kleiner Client für die Schnittstelle des Lager-Add-ons."""
from __future__ import annotations

from typing import Any
from urllib.parse import quote

import aiohttp


class LagerError(Exception):
    """Allgemeiner Fehler."""


class LagerAuthError(LagerError):
    """Token falsch."""


class LagerConnectionError(LagerError):
    """Add-on nicht erreichbar."""


class LagerApi:
    def __init__(self, session: aiohttp.ClientSession, url: str, token: str) -> None:
        self._session = session
        self._url = url.rstrip("/")
        self._headers = {
            "Authorization": f"Bearer {token}",
            "X-Remote-User-Display-Name": "Home Assistant",
        }

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            async with self._session.request(
                method, f"{self._url}/api/{path}", headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=15), **kwargs,
            ) as res:
                if res.status in (401, 403):
                    raise LagerAuthError("Zugriff verweigert")
                if res.status >= 400:
                    try:
                        detail = (await res.json()).get("detail")
                    except (aiohttp.ContentTypeError, ValueError):
                        detail = None
                    raise LagerError(detail if isinstance(detail, str) else f"Fehler {res.status}")
                if res.status == 204:
                    return None
                return await res.json()
        except (aiohttp.ClientError, TimeoutError) as exc:
            raise LagerConnectionError(str(exc) or "Verbindung fehlgeschlagen") from exc

    async def summary(self, warranty_days: int) -> dict:
        return await self._request("GET", "ha/summary", params={"warranty_days": warranty_days})

    async def search(self, query: str, limit: int = 5) -> dict:
        return await self._request("GET", "items", params={"q": query, "limit": limit})

    async def scan(self, code: str) -> dict:
        return await self._request("GET", "scan/" + quote(code.strip(), safe=""))

    async def tag(self, code: str) -> dict:
        return await self._request("GET", "ha/tag/" + quote(code.strip(), safe=""))

    async def change_quantity(self, item_id: int, delta: int) -> dict:
        return await self._request("POST", f"items/{item_id}/quantity", json={"delta": delta})
