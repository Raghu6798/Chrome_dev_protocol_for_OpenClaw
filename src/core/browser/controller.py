from src.core.cdp.client import TabManager, CDPClient
from typing import Optional

class BrowserController:
    def __init__(self):
        self.tab_manager = TabManager()
        self.client: Optional[CDPClient] = None

    async def init(self):
        # 1. Get the list of tabs
        tabs = await self.tab_manager.list_tabs()
        if not tabs:
            raise Exception("No active browser tabs found! Make sure Brave is running with --remote-debugging-port=9222")
            
        # 2. Connect to the first tab (or choose specifically)
        self.client = await self.tab_manager.connect(tabs[0])
        
        # 3. Enable required domains
        await self.client.enable_domain("DOM")
        await self.client.enable_domain("Page")
        await self.client.enable_domain("Network")
        await self.client.enable_domain("Input") # NEW: Needed for mouse/keyboard
        await self.client.enable_domain("Runtime")
        
        # 4. Inject stealth
        await self.client.init_stealth()
        print("Connected to Brave via pure CDP.")