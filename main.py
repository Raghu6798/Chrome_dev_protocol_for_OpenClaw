import asyncio
import subprocess
import requests
from src.core.agent.tools import open_new_tab
from src.core.browser.controller import get_browser
from langchain_core.tools import tool

@tool
async def open_new_tab(url: str) -> str:
    """Open a new tab in the browser and navigate to the given URL."""
    page = await get_browser().init()
    results = requests.put(f"http://localhost:9222/json/new?{url}")
    return f"Opened {url}"

if __name__ == "__main__":
    brave_path = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"
    subprocess.Popen([brave_path, "--remote-debugging-port=9222 --disable-blink-features=AutomationControlled"])
    asyncio.run(asyncio.sleep(2))
    results = asyncio.run(open_new_tab.ainvoke({"url": "https://www.google.com"}))
    print(results)