import asyncio
import random
from src.schema.cdp_models import Action
from src.core.cdp.client import CDPClient

async def execute_action(client: CDPClient, action: Action) -> str:
    """Executes actions using raw CDP Input and DOM domains instead of JS injection."""
    
    match action.action:
        case "navigate":
            await client.navigate(action.url)
            return f"Navigated to {action.url}"

        case "click":
    
            coords = await client.get_element_coords(action.selector)
            if not coords:
                return f"ERROR: Could not find element {action.selector} or it is not visible."
            
            x, y = coords
            
      
            await client.mouse_click(x, y)
            
            try:
                await asyncio.wait_for(client.wait_for_event("Page.loadEventFired"), timeout=3)
            except asyncio.TimeoutError:
                pass
                
            return f"Clicked element '{action.selector}' at ({x}, {y})"

        case "type":
            # 1. Focus the element first (we still use a tiny JS bit to focus)
            await client.evaluate(f"document.querySelector('{action.selector}').focus()")
            
            # 2. Native CDP typing
            await client.type_text(action.text)
            
            # 3. Dispatch 'change' event so the site registers the input
            await client.evaluate(f"""
                (function() {{
                    const el = document.querySelector('{action.selector}');
                    el.dispatchEvent(new Event('input', {{bubbles: true}}));
                    el.dispatchEvent(new Event('change', {{bubbles: true}}));
                }})()
            """)
            return f"Typed into '{action.selector}': {action.text}"

        case "scroll":
            pixels = action.pixels or 400
            # CDP Page domain command
            await client.evaluate(f"window.scrollBy(0, {pixels})")
            return f"Scrolled {pixels}px"

        case "done":
            return "DONE"

        case _:
            return f"Unknown action: {action.action}"