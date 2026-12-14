"""Tools the agent can call."""

from __future__ import annotations

from typing import Literal
from urllib.parse import quote_plus

from langchain_core.tools import tool

from .config import Settings
from .prefs import PreferenceStore


def ubereats_link(restaurant: str) -> str:
    """A link that opens an Uber Eats search for the restaurant (app or site)."""
    return f"https://www.ubereats.com/search?q={quote_plus(restaurant)}"


def web_search_tool(settings: Settings) -> dict:
    """Claude's built-in web search. It runs on Anthropic's side, not on your machine."""
    return {"type": "web_search_20260318", "name": "web_search", "max_uses": settings.max_searches}


def build_tools(settings: Settings, store: PreferenceStore) -> list:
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
    def record_meal(restaurant: str, dish: str, cuisine: str = "", price: float | None = None) -> str:
        """Log the meal the user decided on, so the agent avoids repeats and can ask how it was."""
        meal_id = store.record_meal(restaurant, dish, cuisine, price, "manual")
        return f"Logged meal #{meal_id}."

    @tool
    def rate_meal(meal_id: int, rating: int) -> str:
        """Record the user's 1-5 rating for a logged meal."""
        return "Rated." if store.rate_meal(meal_id, rating) else f"No meal #{meal_id}."

    @tool
    def uber_eats_link(restaurant: str) -> str:
        """Get the Uber Eats link to give the user for a restaurant you suggest."""
        return ubereats_link(restaurant)

    return [remember_preference, forget_preference, record_meal, rate_meal, uber_eats_link,
            web_search_tool(settings)]
