"""Drives ubereats.com in a real browser that keeps your sign-in.

Uber Eats has no public API for ordering as a customer, so this works the
way you would: it opens pages, reads them and clicks buttons. Expect to
fix selectors here when Uber Eats changes its site. Everything is written
to fail loudly and hand the page text back to the agent instead of guessing.
"""

from __future__ import annotations

import functools
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote_plus

BASE = "https://www.ubereats.com"
TOTAL_RE = re.compile(r"\bTotal\b[^$\d]{0,40}\$\s?([\d,]+\.\d{2})", re.IGNORECASE)

# Collects restaurant cards: every link to a /store/ page plus its card text.
_STORE_CARDS_JS = """
() => {
  const seen = new Map();
  for (const a of document.querySelectorAll('a[href*="/store/"]')) {
    const url = a.href.split('?')[0];
    if (seen.has(url)) continue;
    let card = a;
    for (let i = 0; i < 4 && card.parentElement; i++) {
      if ((card.parentElement.innerText || '').length > 400) break;
      card = card.parentElement;
    }
    const text = (card.innerText || a.innerText || '').replace(/\\s+/g, ' ').trim();
    if (text) seen.set(url, text.slice(0, 300));
  }
  return [...seen].map(([url, text]) => ({url, text}));
}
"""


class UberEatsError(RuntimeError):
    pass


def _on_browser_thread(method):
    """Playwright's sync API only works on the thread that started it, and the agent runs
    tool calls in parallel threads. So every browser step is queued onto one thread."""

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        if threading.current_thread() is self._thread:
            return method(self, *args, **kwargs)
        return self._executor.submit(method, self, *args, **kwargs).result()

    return wrapper


def parse_total(text: str) -> float | None:
    match = TOTAL_RE.search(text)
    return float(match.group(1).replace(",", "")) if match else None


class UberEats:
    def __init__(self, profile_dir: Path, headless: bool = True):
        self.profile_dir = Path(profile_dir)
        self.headless = headless
        self._pw = None
        self._ctx = None
        self._page = None
        self._thread = None
        self._executor = ThreadPoolExecutor(max_workers=1, initializer=self._remember_thread)

    def _remember_thread(self) -> None:
        self._thread = threading.current_thread()

    # -- lifecycle ---------------------------------------------------------
    @property
    def page(self):
        if self._page is None:
            from playwright.sync_api import sync_playwright

            self.profile_dir.mkdir(parents=True, exist_ok=True)
            self._pw = sync_playwright().start()
            self._ctx = self._pw.chromium.launch_persistent_context(
                str(self.profile_dir),
                headless=self.headless,
                viewport={"width": 1280, "height": 900},
                locale="en-US",
            )
            self._page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()
            self._page.set_default_timeout(20_000)
        return self._page

    @_on_browser_thread
    def close(self) -> None:
        if self._ctx:
            self._ctx.close()
        if self._pw:
            self._pw.stop()
        self._pw = self._ctx = self._page = None

    def _goto(self, url: str) -> None:
        self.page.goto(url, wait_until="domcontentloaded")
        try:
            self.page.wait_for_load_state("networkidle", timeout=8_000)
        except Exception:
            pass  # Uber Eats keeps polling; the content is usually there anyway.

    def _main_text(self, limit: int = 12_000) -> str:
        loc = self.page.locator("main")
        text = loc.first.inner_text() if loc.count() else self.page.inner_text("body")
        return re.sub(r"\n{3,}", "\n\n", text)[:limit]

    # -- account -----------------------------------------------------------
    @_on_browser_thread
    def is_signed_in(self) -> bool:
        self._goto(BASE + "/feed")
        body = self.page.inner_text("body")
        return not re.search(r"\b(Log in|Sign up)\b", body[:3000])

    @_on_browser_thread
    def interactive_login(self) -> None:
        """Opens a visible window so you can sign in yourself."""
        self._goto(BASE + "/login-redirect/")

    # -- location ----------------------------------------------------------
    @_on_browser_thread
    def set_delivery_location(self, location: str) -> str:
        """Best effort: opens the address picker and chooses the first match."""
        self._goto(BASE + "/feed")
        page = self.page
        trigger = page.get_by_role("button", name=re.compile(r"deliver|address|location", re.I)).first
        try:
            trigger.click()
            box = page.get_by_placeholder(re.compile(r"address|location", re.I)).first
            box.fill(location)
            page.get_by_role("option").first.click(timeout=8_000)
            save = page.get_by_role("button", name=re.compile(r"^(save|done|confirm)", re.I))
            if save.count():
                save.first.click()
        except Exception as exc:  # noqa: BLE001
            raise UberEatsError(
                f"Couldn't set the delivery location to {location!r} automatically ({exc}). "
                "Set it once in the browser with `lunch login`, and Uber Eats will remember it."
            ) from exc
        self._goto(BASE + "/feed")
        return f"Delivery location set to {location}."

    # -- browsing ----------------------------------------------------------
    @_on_browser_thread
    def search(self, query: str, limit: int = 15) -> list[dict]:
        self._goto(f"{BASE}/search?q={quote_plus(query)}")
        return self.page.evaluate(_STORE_CARDS_JS)[:limit]

    @_on_browser_thread
    def nearby(self, limit: int = 20) -> list[dict]:
        self._goto(BASE + "/feed")
        return self.page.evaluate(_STORE_CARDS_JS)[:limit]

    @_on_browser_thread
    def menu(self, store_url: str) -> str:
        if "/store/" not in store_url:
            raise UberEatsError("store_url must be an Uber Eats /store/ link from search results.")
        self._goto(store_url)
        return self._main_text()

    # -- cart ----------------------------------------------------------------
    @_on_browser_thread
    def add_to_cart(self, store_url: str, item_name: str, quantity: int = 1) -> str:
        page = self.page
        if not page.url.startswith(store_url.split("?")[0]):
            self._goto(store_url)
        for _ in range(max(1, quantity)):
            page.get_by_text(item_name, exact=False).first.click()
            add = page.get_by_role("button", name=re.compile(r"add .*to (order|cart)", re.I)).first
            try:
                add.wait_for(state="visible", timeout=8_000)
            except Exception:
                dialog = page.get_by_role("dialog")
                text = dialog.first.inner_text() if dialog.count() else self._main_text(3000)
                raise UberEatsError(
                    "Couldn't find the Add button. The item may need options chosen first. "
                    f"Item window says:\n{text[:2000]}"
                )
            if add.is_disabled():
                text = page.get_by_role("dialog").first.inner_text()
                page.keyboard.press("Escape")
                raise UberEatsError(
                    "This item needs required choices (size, sides, etc.) before it can be added. "
                    f"Options shown:\n{text[:2000]}"
                )
            add.click()
            page.wait_for_timeout(1_200)
        return f"Added {quantity} x {item_name} to the cart."

    @_on_browser_thread
    def checkout_summary(self) -> dict:
        self._goto(BASE + "/checkout")
        text = self._main_text(8_000)
        return {"total": parse_total(text), "text": text}

    @_on_browser_thread
    def place_order(self) -> str:
        page = self.page
        if "/checkout" not in page.url:
            raise UberEatsError("Not on the checkout page; refusing to place the order.")
        button = page.get_by_role("button", name=re.compile(r"place order", re.I)).first
        button.click()
        page.wait_for_timeout(6_000)
        return self._main_text(3_000)
