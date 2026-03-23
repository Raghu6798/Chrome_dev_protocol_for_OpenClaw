# cdp_client.py  — drop-in replacement for your manual tools block

import asyncio
import json
import aiohttp
import websockets
from pydantic import BaseModel
from typing import Any

# ─────────────────────────────────────────────
# Data structures
# ─────────────────────────────────────────────

class TabInfo(BaseModel):
    title: str
    url: str
    ws: str
    id: str

class PageState(BaseModel):
    """Compact, LLM-friendly snapshot of the page."""
    url: str
    title: str
    inputs: list[dict]       # {"id", "name", "type", "placeholder", "value", "selector"}
    buttons: list[dict]      # {"text", "selector"}
    links: list[dict]        # {"text", "href", "selector"}
    headings: list[str]      # h1–h3 visible text
    body_preview: str        # first 800 chars of visible text

    def to_prompt(self) -> str:
        """Serialize to a compact string for the LLM context."""
        lines = [
            f"URL: {self.url}",
            f"Title: {self.title}",
            "",
            "=== INPUTS ===",
        ]
        for el in self.inputs:
            lines.append(
                f"  [{el['selector']}] type={el['type']} "
                f"placeholder=\"{el['placeholder']}\" value=\"{el['value']}\""
            )
        lines.append("\n=== BUTTONS ===")
        for el in self.buttons:
            lines.append(f"  [{el['selector']}] \"{el['text']}\"")
        lines.append("\n=== LINKS ===")
        for el in self.links[:20]:   # cap at 20 to save tokens
            lines.append(f"  [{el['selector']}] \"{el['text']}\" → {el['href']}")
        lines.append("\n=== HEADINGS ===")
        lines.extend(f"  {h}" for h in self.headings)
        lines.append(f"\n=== BODY PREVIEW ===\n{self.body_preview}")
        return "\n".join(lines)


class Action(BaseModel):
    """
    Structured action emitted by the LLM.
    Example JSON the LLM should produce:
        {"action": "click",    "selector": "button#submit", "reason": "Submit the form"}
        {"action": "type",     "selector": "input#q",       "text": "python asyncio", "reason": "..."}
        {"action": "navigate", "url": "https://...",         "reason": "..."}
        {"action": "scroll",   "pixels": 400,               "reason": "..."}
        {"action": "done",     "reason": "Goal achieved"}
    """
    action: str
    reason: str
    selector: str | None = None
    text: str | None = None
    url: str | None = None
    pixels: int = 300

    @staticmethod
    def from_dict(d: dict) -> "Action":
        return Action.model_validate(d)


# ─────────────────────────────────────────────
# CDP Client — the core abstraction
# ─────────────────────────────────────────────

class CDPClient:
    """
    Low-level Chrome DevTools Protocol client.

    Responsibilities:
      - Maintain a single WebSocket connection to one tab.
      - Route incoming messages: responses go to pending Futures,
        events go to registered listeners.
      - Provide a clean async API: send(), wait_for_event(), enable_domain().
    """

    def __init__(self, ws_url: str):
        self._ws_url = ws_url
        self._ws: websockets.WebSocketClientProtocol | None = None
        self._pending: dict[int, asyncio.Future] = {}
        self._listeners: dict[str, list[asyncio.Queue]] = {}
        self._msg_id = 0
        self._recv_task: asyncio.Task | None = None

    # ── Lifecycle ──────────────────────────────

    async def connect(self):
        self._ws = await websockets.connect(self._ws_url)
        self._recv_task = asyncio.create_task(self._recv_loop())

    async def close(self):
        if self._recv_task:
            self._recv_task.cancel()
        if self._ws:
            await self._ws.close()

    # ── Core send / receive ────────────────────

    async def send(self, method: str, params: dict | None = None) -> dict:
        """Send a CDP command and await its response."""
        self._msg_id += 1
        msg_id = self._msg_id
        fut: asyncio.Future = asyncio.get_event_loop().create_future()
        self._pending[msg_id] = fut
        payload = json.dumps({"id": msg_id, "method": method, "params": params or {}})
        await self._ws.send(payload)
        return await asyncio.wait_for(fut, timeout=15)

    async def _recv_loop(self):
        """Background task: route every incoming WebSocket message."""
        async for raw in self._ws:
            msg: dict = json.loads(raw)
            if "id" in msg:
                # It's a response — resolve the waiting Future
                fut = self._pending.pop(msg["id"], None)
                if fut and not fut.done():
                    if "error" in msg:
                        fut.set_exception(RuntimeError(msg["error"]["message"]))
                    else:
                        fut.set_result(msg.get("result", {}))
            elif "method" in msg:
                # It's an event — fan-out to all registered queues
                for q in self._listeners.get(msg["method"], []):
                    await q.put(msg.get("params", {}))

    async def wait_for_event(self, event: str, timeout: float = 15) -> dict:
        """Block until a specific CDP event fires, then return its params."""
        q: asyncio.Queue = asyncio.Queue()
        self._listeners.setdefault(event, []).append(q)
        try:
            return await asyncio.wait_for(q.get(), timeout=timeout)
        finally:
            self._listeners[event].remove(q)

    # Add to CDPClient — handles SPAs and dynamic content

    async def wait_for_dom_stable(self, timeout: float = 3.0) -> None:
        """
        Wait until no DOM mutations fire for 300ms.
        Essential for React/Vue SPAs where loadEventFired fires before
        the JS framework has rendered the actual content.
        """
        js = """
        new Promise(resolve => {
        let timer;
        const obs = new MutationObserver(() => {
            clearTimeout(timer);
            timer = setTimeout(() => { obs.disconnect(); resolve('stable'); }, 300);
        });
        obs.observe(document.body, { childList: true, subtree: true, attributes: true });
        // Fallback: resolve after timeout even if mutations keep firing
        setTimeout(() => { obs.disconnect(); resolve('timeout'); }, %d);
    })
    """ % int(timeout * 1000) 
        await self.evaluate(js) 

    async def screenshot_b64(self) -> str:
        """Capture a base64 PNG — useful as vision model fallback."""
        result = await self.send("Page.captureScreenshot", {"format": "png", "quality": 80})
        return result["data"]   # base64 string, pass directly to a vision model

    # ── Convenience helpers ────────────────────

    async def enable_domain(self, domain: str):
        await self.send(f"{domain}.enable")

    async def navigate(self, url: str):
        """Navigate and wait for the page to fully load."""
        await self.send("Page.navigate", {"url": url})
        await self.wait_for_event("Page.loadEventFired")

    async def evaluate(self, expression: str) -> Any:
        result = await self.send(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True}
        )
        return result.get("result", {}).get("value")


# ─────────────────────────────────────────────
# Tab manager
# ─────────────────────────────────────────────

class TabManager:
    """Discover and connect to Chrome tabs via the HTTP debug endpoint."""

    BASE = "http://localhost:9222"

    async def list_tabs(self) -> list[TabInfo]:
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
        """Open a fresh tab — never hijack the user's active tab for risky actions."""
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



# ─────────────────────────────────────────────
# Perception — observe_page()
# ─────────────────────────────────────────────

# The JS we inject via Runtime.evaluate — returns structured data, not raw HTML.
_OBSERVE_JS = """
(function() {
  function sel(el) {
    if (el.id) return '#' + el.id;
    let path = el.tagName.toLowerCase();
    if (el.className) path += '.' + [...el.classList].slice(0,2).join('.');
    return path;
  }
  function visible(el) {
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && r.top < window.innerHeight;
  }

  const inputs = [...document.querySelectorAll('input,textarea,select')]
    .filter(visible)
    .map(el => ({
      selector: sel(el), type: el.type || el.tagName.toLowerCase(),
      placeholder: [...(el.placeholder || '')].slice(0, 40).join(''),
      value: [...(el.value || '')].slice(0, 40).join(''),
      name: el.name || el.id || ''
    }));

  const buttons = [...document.querySelectorAll('button,[role=button]')]
    .filter(el => visible(el) && el.innerText.trim())
    .map(el => ({ text: [...el.innerText.trim()].slice(0, 60).join(''), selector: sel(el) }));

  const links = [...document.querySelectorAll('a[href]')]
    .filter(el => visible(el) && el.innerText.trim())
    .map(el => ({
      text: [...el.innerText.trim()].slice(0, 60).join(''),
      href: el.href.slice(0, 500),
      selector: sel(el)
    }));

  const headings = [...document.querySelectorAll('h1,h2,h3')]
    .filter(visible)
    .map(el => [...el.innerText.trim()].slice(0, 80).join(''));

  const bodyText = [...(document.body.innerText || '').replace(/\s+/g,' ').trim()]
    .slice(0, 800).join('');

  return JSON.stringify({ inputs, buttons, links, headings, bodyText });
})()
"""

async def observe_page(client: CDPClient) -> PageState:
    """
    Extract a compact, structured view of the page.
    Unicode-safe extraction ensured by JS-side [...str].slice() and Python-side cleanup.
    """
    def clean(s: Any) -> Any:
        if isinstance(s, str):
            return s.encode('utf-16', 'surrogatepass').decode('utf-16', 'ignore')
        if isinstance(s, list):
            return [clean(x) for x in s]
        if isinstance(s, dict):
            return {k: clean(v) for k, v in s.items()}
        return s

    raw = await client.evaluate(_OBSERVE_JS)
    data = clean(json.loads(raw))
    url_result = clean(await client.evaluate("location.href"))
    title_result = clean(await client.evaluate("document.title"))

    return PageState(
        url=url_result,
        title=title_result,
        inputs=data["inputs"],
        buttons=data["buttons"],
        links=data["links"],
        headings=data["headings"],
        body_preview=data["bodyText"],
    )


# ─────────────────────────────────────────────
# Action executor
# ─────────────────────────────────────────────

async def execute_action(client: CDPClient, action: Action) -> str:
    """
    Execute a structured action via CDP.
    Returns a human-readable result string for the agent's context.
    """
    match action.action:

        case "navigate":
            await client.navigate(action.url)
            return f"Navigated to {action.url}"

        case "click":
            # Resolve selector → node id, then dispatch click via Runtime
            js = f"""
            (function() {{
                const el = document.querySelector({json.dumps(action.selector)});
                if (!el) return 'ERROR: element not found';
                el.scrollIntoView({{block:'center'}});
                el.click();
                return 'clicked';
            }})()
            """
            result = await client.evaluate(js)
            if result == "clicked":
                # Give the page a moment to react, then wait for any navigation
                try:
                    await asyncio.wait_for(
                        client.wait_for_event("Page.loadEventFired"), timeout=3
                    )
                except asyncio.TimeoutError:
                    pass  # no navigation happened — that's fine
            return f"Click result on '{action.selector}': {result}"

        case "type":
            js = f"""
            (function() {{
                const el = document.querySelector({json.dumps(action.selector)});
                if (!el) return 'ERROR: element not found';
                el.focus();
                el.value = {json.dumps(action.text)};
                el.dispatchEvent(new Event('input', {{bubbles: true}}));
                el.dispatchEvent(new Event('change', {{bubbles: true}}));
                return 'typed';
            }})()
            """
            result = await client.evaluate(js)
            return f"Type result into '{action.selector}': {result}"

        case "scroll":
            await client.evaluate(f"window.scrollBy(0, {action.pixels})")
            return f"Scrolled {action.pixels}px"

        case "done":
            return "DONE"

        case _:
            return f"Unknown action: {action.action}"

async def switch_tabs(tab_id: str) -> str:
    """Switch to a different tab"""
    page = await _get_browser().get_page()
    await page.bring_to_front()
    return f"Switched to tab {tab_id}"


__all__ = [
    "TabInfo",
    "PageState", 
    "Action",
    "CDPClient",
    "TabManager",
    "observe_page",
    "execute_action",
]
# ─────────────────────────────────────────────
# Quick smoke test (replaces your __main__ block)
# ─────────────────────────────────────────────

async def smoke_test():
    manager = TabManager()
    tabs = await manager.list_tabs()
    print("Open tabs:")
    for i, t in enumerate(tabs):
        print(f"  [{i}] {t.title[:50]} — {t.url[:60]}")

    client = await manager.connect(tabs[0])
    try:
        await client.navigate("https://exa.ai")
        await client.wait_for_dom_stable(3.0)
        state = await observe_page(client)
        print("\n--- Page state ---")
        print(state.to_prompt())
    finally:
        await client.close()

if __name__ == "__main__":
    asyncio.run(smoke_test())