from typing import Optional

from src.core.cdp.client import TabManager, CDPClient
from src.core.browser.controller import BrowserController

tab_manager = TabManager()
cdp_client: Optional[CDPClient] = None
browser_controller: Optional[BrowserController] = None

async def get_cdp() -> CDPClient:
    global cdp_client
    if cdp_client is None:
        tabs = await tab_manager.list_tabs()
        cdp_client = await tab_manager.connect(tabs[0])
    return cdp_client

async def init_browser():
    global browser_controller
    browser_controller = BrowserController()
    await browser_controller.launch()