import aiohttp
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
        async with aiohttp.ClientSession() as s:
            async with s.get(url, headers=self.headers) as r:
                return await r.json()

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

        if not data or "errors" in data:
            return False, "Неизвестно", None

        servers = data.get("included", [])
        if not servers:
            return False, "Нет данных", None

        for srv in servers:
            meta = srv.get("meta", {})
            if meta.get("online"):
                return True, srv["attributes"]["name"], None

        latest_server = None
        latest_time = None

        for srv in servers:
            meta = srv.get("meta", {})
            last_seen = meta.get("lastSeen")

            if last_seen:
                if latest_time is None or last_seen > latest_time:
                    latest_time = last_seen
                    latest_server = srv

        if latest_server and latest_time:
            try:
                dt = isoparse(latest_time)
                minutes = int((datetime.now(timezone.utc) - dt).total_seconds() // 60)
            except Exception:
                minutes = None

            return False, latest_server["attributes"]["name"], minutes

        return False, "Не найден", None
