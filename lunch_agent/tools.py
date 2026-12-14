"""Tools the agent can call."""

from __future__ import annotations

import logging
from typing import Callable, Literal

from langchain_core.tools import tool
from langgraph.types import interrupt

from .config import Settings
from .prefs import PreferenceStore
from .ubereats import UberEatsError

log = logging.getLogger("lunch_agent")


def _error_text(exc: Exception) -> str:
    if isinstance(exc, UberEatsError):
        return f"Error: {exc}"
    log.error("Uber Eats browser step failed", exc_info=exc)
    return (f"Error talking to Uber Eats: {type(exc).__name__}: {str(exc)[:500]}. "
            "Tell the user briefly; details are in ~/.lunch-agent/lunch.log.")


def _browse(action: Callable[[], str]) -> str:
    """Runs a browser step. Failures go back to the agent as text instead of crashing the chat."""
    try:
        return action()
    except Exception as exc:  # noqa: BLE001 - Playwright raises many types
        return _error_text(exc)


def build_tools(settings: Settings, store: PreferenceStore, browser) -> list:
    def _fmt_cards(cards: list[dict]) -> str:
        if not cards:
            return "No restaurants found. You may not be signed in, or the location isn't set (run `lunch login`)."
        return "\n".join(f"- {c['text']}\n  url: {c['url']}" for c in cards)

    # -- memory -------------------------------------------------------------
    @tool
    def remember_preference(
        subject: str,
        category: Literal["cuisine", "ingredient", "restaurant", "dish", "price", "other"],
        sentiment: int,
        note: str = "",
    ) -> str:
        """Save something the user likes or dislikes so future suggestions use it.

        sentiment: 2 love, 1 like, 0 neutral, -1 dislike, -2 hate / never suggest.
        Call this whenever the user states or clearly implies a preference.
        """
        store.set_preference(subject, category, sentiment, note)
        return f"Saved: {category} '{subject}' = {sentiment}."

    @tool
    def forget_preference(subject: str, category: str) -> str:
        """Remove a saved preference that the user says is wrong or outdated."""
        return "Removed." if store.forget_preference(subject, category) else "No such preference."

    @tool
    def record_meal(restaurant: str, dish: str, cuisine: str = "", price: float | None = None,
                    ordered_via: Literal["agent", "manual"] = "manual") -> str:
        """Log a meal the user ordered or ate, so the agent avoids repeats and can ask how it was."""
        meal_id = store.record_meal(restaurant, dish, cuisine, price, ordered_via)
        return f"Logged meal #{meal_id}."

    @tool
    def rate_meal(meal_id: int, rating: int) -> str:
        """Record the user's 1-5 rating for a logged meal."""
        return "Rated." if store.rate_meal(meal_id, rating) else f"No meal #{meal_id}."

    # -- browsing -----------------------------------------------------------
    @tool
    def nearby_restaurants() -> str:
        """List restaurants Uber Eats shows for the current delivery location."""
        return _browse(lambda: _fmt_cards(browser.nearby()))

    @tool
    def search_restaurants(query: str) -> str:
        """Search Uber Eats near the delivery location, e.g. 'ramen', 'salad', 'Joe's Pizza'."""
        return _browse(lambda: _fmt_cards(browser.search(query)))

    @tool
    def get_menu(store_url: str) -> str:
        """Read a restaurant's menu page. store_url must come from a search result."""
        return _browse(lambda: browser.menu(store_url))

    tools = [remember_preference, forget_preference, record_meal, rate_meal,
             nearby_restaurants, search_restaurants, get_menu]

    if not settings.ordering_enabled:
        return tools

    # -- ordering (only when enabled) ----------------------------------------
    @tool
    def add_to_cart(store_url: str, item_name: str, quantity: int = 1) -> str:
        """Add a menu item to the Uber Eats cart. Use the item name exactly as the menu shows it.

        Only do this after the user has picked the dish.
        """
        return _browse(lambda: browser.add_to_cart(store_url, item_name, quantity))

    @tool
    def review_cart() -> str:
        """Open checkout and return the cart, fees and total without ordering."""
        try:
            summary = browser.checkout_summary()
        except Exception as exc:  # noqa: BLE001
            return _error_text(exc)
        total = summary["total"]
        head = f"Total: ${total:.2f}" if total is not None else "Total: (couldn't read)"
        return f"{head}\n\n{summary['text']}"

    @tool
    def place_order() -> str:
        """Place the order in the cart. The user is shown the total and must type yes first.

        Call review_cart first so you can tell the user what's in it.
        """
        try:
            summary = browser.checkout_summary()
        except Exception as exc:  # noqa: BLE001
            return _error_text(exc)
        total = summary["total"]
        if total is None:
            return "Couldn't read the total on the checkout page, so no order was placed."
        if total > settings.max_order_total:
            return (f"Total ${total:.2f} is over the ${settings.max_order_total:.2f} limit in settings. "
                    "No order was placed.")

        # Pauses the agent. The CLI shows this to the user and resumes with their answer.
        decision = interrupt({"type": "confirm_order", "total": total, "summary": summary["text"][:2000]})

        approved = isinstance(decision, dict) and decision.get("approved") is True
        if not approved:
            return "The user declined. No order was placed."
        if abs(float(decision.get("total", -1)) - total) > 0.005:
            return (f"The total changed to ${total:.2f} after the user approved "
                    f"${decision.get('total')}. No order was placed; ask again.")
        result = _browse(browser.place_order)
        if result.startswith("Error"):
            return result + "\nThe order may or may not have gone through: check the Uber Eats app."
        page_text = result
        return f"Order placed for ${total:.2f}. Confirmation page:\n{page_text}"

    return tools + [add_to_cart, review_cart, place_order]
