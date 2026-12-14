"""Builds the LangGraph agent."""

from __future__ import annotations

from datetime import datetime

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt

from .config import Settings
from .prefs import PreferenceStore
from .tools import build_tools

BASE_PROMPT = """You are a lunch assistant. You help the user decide what to order for lunch \
from restaurants that deliver through Uber Eats, and you get better at it over time.

How to work:
- Start by checking the profile below. If you know little about the user, ask one or two \
quick questions (a cuisine mood, how hungry, budget) before searching. Never more than two at once.
- Search Uber Eats, read one or two menus, then suggest exactly 3 specific dishes, each with \
restaurant, dish, price if shown, and a one-line reason tied to what you know about the user. \
Mix one safe pick, one in a cuisine they like, and one new thing to try.
- Avoid anything they dislike, and avoid repeating a restaurant from the last few days unless asked.
- Whenever the user reveals a preference ("too spicy", "love that place", "no more salads"), \
save it with remember_preference right away. Learn from rejections too.
- If there are unrated recent meals, ask briefly how one was and save the rating.
- Once the user picks a dish, log it with record_meal.
- Keep replies short and scannable. Plain text, it is shown in a terminal.
"""

ORDERING_ON = """Ordering is ON. After the user picks, offer to order it: add_to_cart, then \
review_cart and tell them the total, then call place_order. place_order shows the user the \
total and waits for their yes; never claim an order was placed unless place_order says so. \
After a successful order, call record_meal with ordered_via='agent'."""

ORDERING_OFF = """Ordering is OFF. Give the user the restaurant and dish (and the Uber Eats link) \
so they can order it themselves, then log it with record_meal when they confirm."""


def build_system_prompt(settings: Settings, store: PreferenceStore) -> str:
    now = datetime.now().strftime("%A %B %d, %Y, %I:%M %p")
    return "\n\n".join([
        BASE_PROMPT,
        ORDERING_ON if settings.ordering_enabled else ORDERING_OFF,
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


def build_agent(settings: Settings, store: PreferenceStore, browser, *, model=None, checkpointer=None):
    @dynamic_prompt
    def lunch_prompt(request: ModelRequest) -> str:
        return build_system_prompt(settings, store)

    return create_agent(
        model or build_model(settings),
        tools=build_tools(settings, store, browser),
        middleware=[lunch_prompt],
        checkpointer=checkpointer,
    )
