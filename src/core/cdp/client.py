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
    async def mouse_click(self, x: int, y: int):
        # Move
        await self.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
        # Down
        await self.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1})
        # Up
        await self.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1})

    async def type_text(self, text: str):
        for char in text:
            await self.send("Input.dispatchKeyEvent", {"type": "keyDown", "text": char})
            await self.send("Input.dispatchKeyEvent", {"type": "keyUp", "text": char})

    # Inside CDPClient in client.py
    async def init_stealth(self):
        await self.send("Page.addScriptToEvaluateOnNewDocument", {
            "source": """
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                window.chrome = { runtime: {} };
            """
        })
        
    async def get_element_coords(self, selector: str) -> Optional[tuple[float, float]]:
    """
    Finds the center (x, y) coordinates of an element by its CSS selector.
    """
    try:
        # 1. Get the Document root (needed to perform a query)
        doc = await self.send("DOM.getDocument", {"depth": 1})
        root_id = doc["root"]["nodeId"]

        # 2. Query for the element
        result = await self.send("DOM.querySelector", {
            "nodeId": root_id,
            "selector": selector
        })
        node_id = result.get("nodeId")
        
        if not node_id or node_id == 0:
            return None

        # 3. Get the Box Model (returns coordinates of content/padding/border/margin)
        model = await self.send("DOM.getBoxModel", {"nodeId": node_id})
        content = model["model"]["content"] # Returns a list [x1, y1, x2, y2, x3, y3, x4, y4]

        # 4. Calculate the center (simple average of the 4 corners of the quad)
        # content is [x1, y1, x2, y2, x3, y3, x4, y4]
        x = sum(content[0::2]) / 4
        y = sum(content[1::2]) / 4

        return (x, y)
    
    except Exception as e:
        print(f"Error finding element {selector}: {e}")
        return None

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
