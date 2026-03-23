import asyncio
import json
import aiohttp
import websockets
from typing import Any, List, Optional
from src.schema.cdp_models import TabInfo

class CDPClient:
    """Low-level Chrome DevTools Protocol client."""
    def __init__(self, ws_url: str):
        self._ws_url = ws_url
        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._pending: dict[int, asyncio.Future] = {}
        self._listeners: dict[str, list[asyncio.Queue]] = {}
        self._msg_id = 0
        self._recv_task: Optional[asyncio.Task] = None

    async def connect(self):
        self._ws = await websockets.connect(self._ws_url)
        self._recv_task = asyncio.create_task(self._recv_loop())

    async def close(self):
        if self._recv_task:
            self._recv_task.cancel()
        if self._ws:
            await self._ws.close()

    async def send(self, method: str, params: dict | None = None) -> dict:
        self._msg_id += 1
        msg_id = self._msg_id
        fut: asyncio.Future = asyncio.get_event_loop().create_future()
        self._pending[msg_id] = fut
        payload = json.dumps({"id": msg_id, "method": method, "params": params or {}})
        await self._ws.send(payload)
        return await asyncio.wait_for(fut, timeout=15)

    async def _recv_loop(self):
        async for raw in self._ws:
            msg: dict = json.loads(raw)
            if "id" in msg:
                fut = self._pending.pop(msg["id"], None)
                if fut and not fut.done():
                    if "error" in msg:
                        fut.set_exception(RuntimeError(msg["error"]["message"]))
                    else:
                        fut.set_result(msg.get("result", {}))
            elif "method" in msg:
                for q in self._listeners.get(msg["method"], []):
                    await q.put(msg.get("params", {}))

    async def wait_for_event(self, event: str, timeout: float = 15) -> dict:
        q: asyncio.Queue = asyncio.Queue()
        self._listeners.setdefault(event, []).append(q)
        try:
            return await asyncio.wait_for(q.get(), timeout=timeout)
        finally:
            self._listeners[event].remove(q)

    async def wait_for_dom_stable(self, timeout: float = 3.0) -> None:
        js = """
        new Promise(resolve => {
        let timer;
        const obs = new MutationObserver(() => {
            clearTimeout(timer);
            timer = setTimeout(() => { obs.disconnect(); resolve('stable'); }, 300);
        });
        obs.observe(document.body, { childList: true, subtree: true, attributes: true });
        setTimeout(() => { obs.disconnect(); resolve('timeout'); }, %d);
    })
    """ % int(timeout * 1000) 
        await self.evaluate(js) 

    async def screenshot_b64(self) -> str:
        result = await self.send("Page.captureScreenshot", {"format": "png", "quality": 80})
        return result["data"]

    async def enable_domain(self, domain: str):
        await self.send(f"{domain}.enable")

    async def navigate(self, url: str):
        await self.send("Page.navigate", {"url": url})
        await self.wait_for_event("Page.loadEventFired")

    async def evaluate(self, expression: str) -> Any:
        result = await self.send(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True}
        )
        return result.get("result", {}).get("value")

class TabManager:
    """Discover and connect to Chrome tabs via the HTTP debug endpoint."""
    BASE = "http://localhost:9222"

    async def list_tabs(self) -> List[TabInfo]:
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{self.BASE}/json") as r:
                data = await r.json()
        return [
            TabInfo(
                title=t["title"],
                url=t["url"],
                ws=t["webSocketDebuggerUrl"],
                id=t["id"],
            )
            for t in data
            if t.get("type") == "page"
            and not t.get("url", "").startswith("chrome://")
        ]

    async def new_tab(self, url: str = "about:blank") -> TabInfo:
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{self.BASE}/json/new?{url}") as r:
                t = await r.json()
        return TabInfo(title=t["title"], url=t["url"], ws=t["webSocketDebuggerUrl"], id=t["id"])

    async def connect(self, tab: TabInfo) -> CDPClient:
        client = CDPClient(tab.ws)
        await client.connect()
        await client.enable_domain("Page")
        await client.enable_domain("Runtime")
        await client.enable_domain("DOM")
        return client
