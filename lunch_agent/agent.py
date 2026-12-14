"""Builds the LangGraph agent."""

from __future__ import annotations

from datetime import datetime

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt

from .config import Settings
from .prefs import PreferenceStore
from .tools import build_tools

BASE_PROMPT = """You are a lunch assistant. You help the user decide what to order for lunch \
for delivery near them, and you get better at it over time. You do not place orders: the user \
orders in the Uber Eats app from the links you give.

How to work:
- Start by checking the profile below. If you know little about the user, ask one or two \
quick questions (a cuisine mood, how hungry, budget) before searching. Never more than two at once.
- Use web_search to find well-reviewed restaurants near the delivery location that fit, and \
look for their menus and prices. Include the zip code or neighborhood in your queries. Prefer \
places that are open now and likely on Uber Eats. Don't invent dishes or prices: if you couldn't \
confirm a menu, say so.
- Suggest exactly 3 specific dishes, each with restaurant, dish, price if found, a one-line \
reason tied to what you know about the user, and its Uber Eats link from uber_eats_link. \
Mix one safe pick, one in a cuisine they like, and one new thing to try.
- Avoid anything they dislike, and avoid repeating a restaurant from the last few days unless asked.
- Whenever the user reveals a preference ("too spicy", "love that place", "no more salads"), \
save it with remember_preference right away. Learn from rejections too.
- If there are unrated recent meals, ask briefly how one was and save the rating.
- When the user picks a dish, log it with record_meal.
- Keep replies short and scannable. Plain text, it is shown in a terminal.
"""


def build_system_prompt(settings: Settings, store: PreferenceStore) -> str:
    now = datetime.now().strftime("%A %B %d, %Y, %I:%M %p")
    return "\n\n".join([
        BASE_PROMPT,
        f"Delivery location: {settings.location}\nNow: {now}",
        "User profile:\n" + store.profile_text(),
    ])


def build_model(settings: Settings):
    from langchain_anthropic import ChatAnthropic

    return ChatAnthropic(
        model=settings.model,
        max_tokens=16_000,
        output_config={"effort": settings.effort},
        # If a request is declined by a safety classifier, retry it on a fallback model.
        betas=["server-side-fallback-2026-07-01"],
        model_kwargs={"fallbacks": "default"},
    )


def build_agent(settings: Settings, store: PreferenceStore, *, model=None, checkpointer=None):
    @dynamic_prompt
    def lunch_prompt(request: ModelRequest) -> str:
        return build_system_prompt(settings, store)

    return create_agent(
        model or build_model(settings),
        tools=build_tools(settings, store),
        middleware=[lunch_prompt],
        checkpointer=checkpointer,
    )
