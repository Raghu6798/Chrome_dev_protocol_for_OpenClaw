import asyncio
import random
from playwright.async_api import async_playwright

from src.utils.logger import get_logger
from src.core.agent import state

log = get_logger()

_STEALTH_JS = """
// Mask navigator.webdriver
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
// Mask prototype chain
if (Object.getOwnPropertyDescriptor(Navigator.prototype, 'webdriver')) {
    const descriptor = Object.getOwnPropertyDescriptor(Navigator.prototype, 'webdriver');
    Object.defineProperty(Navigator.prototype, 'webdriver', { ...descriptor, get: () => undefined });
}

// Spoof modern features
Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
Object.defineProperty(navigator, 'platform',  { get: () => 'Win32' });
Object.defineProperty(navigator, 'plugins',   { get: () => [1, 2, 3, 4, 5] });

// Patch Chrome.runtime (bots often have it missing)
window.chrome = { runtime: {} };

// Pixel-level noise for canvas fingerprinting
const origToDataURL = HTMLCanvasElement.prototype.toDataURL;
HTMLCanvasElement.prototype.toDataURL = function(type) {
    if (type === 'image/png' && this.width === 220 && this.height === 30) {
        return origToDataURL.apply(this, arguments);
    }
    const ctx = this.getContext('2d');
    const imageData = ctx.getImageData(0, 0, this.width, this.height);
    for (let i = 0; i < imageData.data.length; i += 100) {
        imageData.data[i] ^= Math.floor(Math.random() * 5);
    }
    ctx.putImageData(imageData, 0, 0);
    return origToDataURL.apply(this, arguments);
};
"""

async def human_mouse_move(page, target_x, target_y):
    """Moves mouse in a curved (cubic-Bezier) path like a human."""
    start_pos = await page.evaluate("() => ({x: window.outerWidth/2, y: window.outerHeight/2})")
    curr_x, curr_y = start_pos["x"], start_pos["y"]
        
    cp1_x, cp1_y = (curr_x + target_x)/2 + random.randint(-100, 100), (curr_y + target_y)/2 + random.randint(-100, 100)
    cp2_x, cp2_y = (curr_x + target_x)/2 + random.randint(-100, 100), (curr_y + target_y)/2 + random.randint(-100, 100)
        
    steps = random.randint(20, 35)
    for i in range(steps + 1):
        t = i / steps
        inv_t = 1 - t
        x = (inv_t**3 * curr_x + 3 * inv_t**2 * t * cp1_x + 3 * inv_t * t**2 * cp2_x + t**3 * target_x)
        y = (inv_t**3 * curr_y + 3 * inv_t**2 * t * cp1_y + 3 * inv_t * t**2 * cp2_y + t**3 * target_y)
        await page.mouse.move(x, y)
        await asyncio.sleep(random.uniform(0.005, 0.015))

class BrowserController:
    def __init__(self):
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None

    async def get_page(self):
        """Lazy-load the browser ONLY when a tool is called."""
        if not self.context:
            log.info("Lazy-initializing browser...")
            await self.init()
        return self.page

    async def init(self):
        log.info("Initializing Browser connection...")
        self.playwright = await async_playwright().start()
            
        try:
            self.browser = await self.playwright.chromium.connect_over_cdp("http://localhost:9222")
            self.context = self.browser.contexts[0]
            self.page = self.context.pages[0] if len(self.context.pages) > 0 else await self.context.new_page()
            await self.context.add_init_script(_STEALTH_JS)
            log.success("Successfully hijacked Brave session via CDP!")
        except Exception as e:
            log.error(f"Failed to connect to Brave (Port 9222): {e}")
            log.info("HINT: Close Brave and restart it with: --remote-debugging-port=9222")
            if self.playwright:
                await self.playwright.stop()
            raise e

    async def close(self):
        log.info("Disconnecting from browser...")
        if self.playwright:
            await self.playwright.stop()
            log.success("Disconnected safely.")

def get_browser() -> BrowserController:
    if state.browser_controller is None:
        state.browser_controller = BrowserController()
    return state.browser_controller
