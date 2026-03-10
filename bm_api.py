import aiohttp
import asyncio
from datetime import datetime, timezone
from dateutil.parser import isoparse

API = "https://api.battlemetrics.com"

class BattleMetrics:
    def __init__(self, token: str):
        self.headers = {
            "Authorization": f"Bearer {token}",
            "User-Agent": "RustWatch/3.0"
        }

    async def _get(self, url):
        for attempt in range(3):  # retry 3 раза
            try:
                async with aiohttp.ClientSession() as s:
                    async with s.get(url, headers=self.headers) as r:

                        # API умер / cloudflare / html
                        if r.status >= 500:
                            await asyncio.sleep(1)
                            continue

                        content = await r.text()

                        # battlemetrics иногда отдаёт html
                        if "application/json" not in r.headers.get("Content-Type", ""):
                            return {"data": [], "included": []}

                        data = await r.json()

                        # API вернул errors
                        if isinstance(data, dict) and "errors" in data:
                            return {"data": [], "included": []}

                        return data if data else {"data": [], "included": []}

            except Exception:
                await asyncio.sleep(1)

        # если совсем умерло
        return {"data": [], "included": []}

    async def search_servers(self, name, cursor=None):
        url = f"{API}/servers?filter[search]={name}&filter[game]=rust&page[size]=5"
        if cursor:
            url += f"&page[key]={cursor}"
        print(url)
        return await self._get(url)

    async def server(self, sid):
        return await self._get(f"{API}/servers/{sid}")

    async def search_players(self, name, server_id):
        url = f"{API}/players?filter[search]={name}&filter[servers]={server_id}&include=server&page[size]=5"
        print(url)

        return await self._get(url)

    from datetime import datetime, timezone
    from dateutil.parser import isoparse

    async def player_status(self, pid: str):
        data = await self._get(f"{API}/players/{pid}?include=server")

        included = data.get("included", [])
        if not included:
            return False, "Нет данных", None

        # онлайн
        for srv in included:
            if srv.get("meta", {}).get("online"):
                return True, srv.get("attributes", {}).get("name", "Неизвестно"), None

        # последний сервер
        latest_server = None
        latest_time = None

        for srv in included:
            last_seen = srv.get("meta", {}).get("lastSeen")
            if last_seen and (latest_time is None or last_seen > latest_time):
                latest_time = last_seen
                latest_server = srv

        if latest_server and latest_time:
            try:
                dt = isoparse(latest_time)
                minutes = int((datetime.now(timezone.utc) - dt).total_seconds() // 60)
            except Exception:
                minutes = None

            return False, latest_server.get("attributes", {}).get("name", "Неизвестно"), minutes

        return False, "Не найден", None