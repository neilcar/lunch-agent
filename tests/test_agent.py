"""Tests that run without the network or an API key, using a scripted model."""

from __future__ import annotations

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver

from lunch_agent.agent import build_agent, build_system_prompt
from lunch_agent.cli import repair_thread, run_turn
from lunch_agent.config import Settings, load_settings
from lunch_agent.prefs import PreferenceStore
from lunch_agent.tools import build_tools, ubereats_link

CONFIG = {"configurable": {"thread_id": "t"}}


class ScriptedModel(BaseChatModel):
    """Returns pre-written AI messages in order, and records the prompts it saw."""

    script: list
    seen: list = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(messages)
        return ChatResult(generations=[ChatGeneration(message=self.script.pop(0))])


def call(name, args, id_):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": id_}])


def user(text):
    return {"messages": [{"role": "user", "content": text}]}


@pytest.fixture
def store():
    return PreferenceStore(":memory:")


def test_preferences_round_trip(store):
    store.set_preference("Thai", "cuisine", 2, "loves pad see ew")
    store.set_preference("cilantro", "ingredient", -5)
    store.record_meal("Thai Place", "Pad See Ew", "thai", 15.95)
    text = store.profile_text()
    assert "loves cuisine: thai (loves pad see ew)" in text
    assert "hates ingredient: cilantro" in text  # clamped to -2
    assert "Pad See Ew from Thai Place" in text
    assert "not yet rated" in text


def test_settings_location_is_configurable(tmp_path, monkeypatch):
    cfg = tmp_path / "config.toml"
    cfg.write_text('zip_code = "10001"\nmax_searches = 3\n')
    monkeypatch.delenv("LUNCH_ZIP_CODE", raising=False)
    s = load_settings(cfg)
    assert s.zip_code == "10001" and s.max_searches == 3
    monkeypatch.setenv("LUNCH_ZIP_CODE", "94103")
    assert load_settings(cfg).location == "94103"
    assert Settings().zip_code == "11210"


def test_prompt_includes_profile_and_location(store):
    store.set_preference("sushi", "cuisine", 1)
    prompt = build_system_prompt(Settings(zip_code="11210"), store)
    assert "11210" in prompt and "likes cuisine: sushi" in prompt


def test_tools_include_web_search_and_no_ordering(store):
    tools = build_tools(Settings(max_searches=4), store)
    search = [t for t in tools if isinstance(t, dict)]
    assert search == [{"type": "web_search_20260318", "name": "web_search", "max_uses": 4}]
    names = {getattr(t, "name", None) for t in tools}
    assert not names & {"place_order", "add_to_cart"}


def test_ubereats_link():
    assert ubereats_link("Joe's Soup & Co") == "https://www.ubereats.com/search?q=Joe%27s+Soup+%26+Co"


def test_agent_learns_preference(store):
    model = ScriptedModel(script=[
        call("remember_preference", {"subject": "spicy food", "category": "other", "sentiment": -1}, "c1"),
        AIMessage(content="Got it, nothing spicy."),
    ])
    agent = build_agent(Settings(), store, model=model, checkpointer=InMemorySaver())
    assert run_turn(agent, CONFIG, user("I don't like spicy")) == "Got it, nothing spicy."
    assert store.preferences()[0]["subject"] == "spicy food"


def test_paused_turn_is_continued(store):
    paused = AIMessage(content=[{"type": "text", "text": "Searching..."}],
                       response_metadata={"stop_reason": "pause_turn"})
    model = ScriptedModel(script=[paused, AIMessage(content="Here are 3 soups.")])
    agent = build_agent(Settings(), store, model=model, checkpointer=InMemorySaver())
    assert run_turn(agent, CONFIG, user("soup")) == "Here are 3 soups."


def test_broken_saved_thread_is_repaired(store):
    """A crash mid tool call leaves calls without results; the next turn must still work."""
    model = ScriptedModel(script=[AIMessage(content="Here are some soups.")])
    agent = build_agent(Settings(), store, model=model, checkpointer=InMemorySaver())
    calls = [{"name": "uber_eats_link", "args": {"restaurant": q}, "id": f"c{i}"}
             for i, q in enumerate(["a", "b", "c", "d"])]
    agent.update_state(CONFIG, {"messages": [
        HumanMessage("I want soup"), AIMessage(content="", tool_calls=calls), HumanMessage("hello?")]})

    assert run_turn(agent, CONFIG, user("soup please")) == "Here are some soups."
    kinds = [type(m).__name__ for m in agent.get_state(CONFIG).values["messages"]]
    assert kinds[:7] == ["HumanMessage", "AIMessage"] + ["ToolMessage"] * 4 + ["HumanMessage"]
    assert repair_thread(agent, CONFIG) == 0
