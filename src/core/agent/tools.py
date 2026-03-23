import asyncio
import random
import requests
from langchain_core.tools import tool

from src.utils.logger import get_logger
from src.core.cdp.perception import observe_page
from src.core.cdp.actions import execute_action
from src.schema.cdp_models import Action, PageState

from src.core.agent.state import get_cdp, tab_manager
from src.core.browser.controller import get_browser, human_mouse_move
from src.core.agent import state


log = get_logger()

@tool
async def open_url_tool(url: str) -> str:
    """Open a webpage in the browser"""
    client = await get_cdp()
    await client.navigate(url)
    return f"Opened {url}"

@tool
async def open_url(url: str) -> str:
    """Open a webpage in the browser using Playwright."""
    page = await get_browser().get_page()
    await page.goto(url)
    return f"Opened {url}"

@tool
async def search_google(query: str) -> str:
    """Search Google for a query and return the results page title."""
    page = await get_browser().get_page()
    log.info(f"Searching Google for {query}")
        
    await page.goto("https://www.google.com", wait_until="domcontentloaded")
    await page.wait_for_timeout(random.randint(2000, 4000)) 

    box = await page.query_selector("textarea[name='q']")
    if not box: box = await page.query_selector("input[name='q']") # Fallback
    if not box: return "Could not find Google search box."
        
    bbox = await box.bounding_box()
    await human_mouse_move(page, bbox["x"] + bbox["width"]/2, bbox["y"] + bbox["height"]/2)
    await page.wait_for_timeout(random.randint(150, 400))
    await box.click()

    for char in query:
        await page.keyboard.press(char)
        await asyncio.sleep(random.uniform(0.1, 0.3)) 

    await page.wait_for_timeout(random.randint(1000, 2000))

    async with page.expect_navigation(url="**google.com/search?**", wait_until="domcontentloaded", timeout=30000):
        await page.keyboard.press("Enter")

    await page.wait_for_timeout(random.randint(1000, 2000))
        
    if "sorry/index" in page.url or await page.query_selector("#captcha-form"):
        log.warning("Google CAPTCHA detected!")
        return "CRITICAL: Triggered Google CAPTCHA. Retrying with different timing might be needed."

    log.success(f"Google search completed: {await page.title()}")
    return await page.title()

@tool
async def get_page_text() -> str:
    """Extract visible text from the webpage using Playwright."""
    page = await get_browser().get_page()
    content = await page.inner_text("body")
    log.info(f"Retrieved {len(content)} chars of text from page.")
    return content

@tool
async def open_new_tab(url: str) -> str:
    """Open a new tab in the browser and navigate to the given URL."""
    page = await get_browser().init()
    results = requests.put(f"http://localhost:9222/json/new?{url}")
    return f"Opened {url}"

@tool
async def get_interactive_elements() -> str:
    """Returns a list of clean, meaningful interactive elements using Playwright."""
    page = await get_browser().get_page()
    elements = await page.eval_on_selector_all(
            "button, a", 
            "elements => elements.filter(e => e.innerText.trim().length > 0).map(e => ({text: e.innerText.trim(), selector: e.tagName + (e.id ? '#' + e.id : '')}))"
        )
    return "\\n".join([f"Text: {e['text']} | Selector: {e['selector']}" for e in elements])

@tool
async def observe_page_tool() -> str:
    """
    Observe the current browser page.
    Returns a structured snapshot: URL, title, inputs, buttons, links,
    headings, and a body text preview. Always call this before deciding
    what action to take on a page.
    """
    client = await get_cdp()
    await client.wait_for_dom_stable()
    state_obj: PageState = await observe_page(client)
    return state_obj.to_prompt()

@tool
async def navigate_to(url: str) -> str:
    """
    Navigate the browser to a given URL and wait for the page to load.
    Use this when you need to open a new website or go to a specific page.
    """
    client = await get_cdp()
    await client.navigate(url)
    await client.wait_for_dom_stable()
    state_obj = await observe_page(client)
    return f"Navigated to {url}. Page title: {state_obj.title}"

@tool
async def click_element(selector: str, reason: str) -> str:
    """
    Click an element on the page using its CSS selector.
    Always use selectors returned by observe_page_tool.
    Args:
        selector: CSS selector from observe_page_tool output.
        reason: Why you are clicking this element
    """
    client = await get_cdp()
    action = Action(action="click", selector=selector, reason=reason)
    result = await execute_action(client, action)
    await client.wait_for_dom_stable()
    state_obj = await observe_page(client)
    return f"{result} | Now on: {state_obj.url} — {state_obj.title}"

@tool
async def type_into_element(selector: str, text: str, reason: str) -> str:
    """
    Type text into an input field on the page.
    Always use selectors returned by observe_page_tool.
    Args:
        selector: CSS selector of the input element
        text: The text to type
        reason: Why you are typing this
    """
    client = await get_cdp()
    action = Action(action="type", selector=selector, text=text, reason=reason)
    result = await execute_action(client, action)
    return result

@tool 
async def fetch_all_active_tabs() -> str:
    """
    Fetch all active tabs in the browser. 
    Use this to see what pages you have open and their IDs for switching.
    """
    tabs = await tab_manager.list_tabs()
    lines = []
    for tab in tabs:
        lines.append(f"ID: {tab.id} | Title: {tab.title} | URL: {tab.url}")
    return "\\n".join(lines) if lines else "No active tabs found."

@tool
async def switch_tab(tab_id: str) -> str:
    """
    Switch the agent's focus to a different browser tab.
    Args:
        tab_id: The ID of the tab to switch to (from fetch_all_active_tabs)
    """
    tabs = await tab_manager.list_tabs()
    target_tab = next((t for t in tabs if t.id == tab_id), None)
    if not target_tab:
        return f"Error: Tab with ID {tab_id} not found."
    
    if state.cdp_client:
        await state.cdp_client.close()
        
    state.cdp_client = await tab_manager.connect(target_tab)
    await state.cdp_client.send("Page.bringToFront")
    await state.cdp_client.wait_for_dom_stable()
    state_obj = await observe_page(state.cdp_client)
    return f"Switched focus to tab: {state_obj.title} — {state_obj.url}"

@tool
async def scroll_page(pixels: int = 400) -> str:
    """
    Scroll the current page down by a number of pixels.
    Use this when buttons or links are not visible yet.
    Args:
        pixels: How many pixels to scroll (default 400, use 800 for more)
    """
    client = await get_cdp()
    action = Action(action="scroll", pixels=pixels, reason="scroll to reveal content")
    return await execute_action(client, action)


__all__ = [
    "open_url_tool",
    "open_url",
    "search_google",
    "get_page_text",
    "get_interactive_elements",
    "observe_page_tool",
    "navigate_to",
    "click_element",
    "type_into_element",
    "fetch_all_active_tabs",
    "switch_tab",
    "scroll_page",
    "open_new_tab"
]
