import json
import asyncio
from src.schema.cdp_models import Action
from src.core.cdp.client import CDPClient

async def execute_action(client: CDPClient, action: Action) -> str:
    match action.action:
        case "navigate":
            await client.navigate(action.url)
            return f"Navigated to {action.url}"

        case "click":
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
                try:
                    await asyncio.wait_for(client.wait_for_event("Page.loadEventFired"), timeout=3)
                except asyncio.TimeoutError:
                    pass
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
            pixels = action.pixels or 400
            await client.evaluate(f"window.scrollBy(0, {pixels})")
            return f"Scrolled {pixels}px"

        case "done":
            return "DONE"

        case _:
            return f"Unknown action: {action.action}"
