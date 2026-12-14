"""Tests that run without the network: a scripted model and a fake Uber Eats."""

from __future__ import annotations

from pathlib import Path

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver

from lunch_agent.agent import build_agent, build_system_prompt
from lunch_agent.cli import run_turn
from lunch_agent.config import Settings, load_settings
from lunch_agent.prefs import PreferenceStore
from lunch_agent.ubereats import parse_total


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


class FakeUberEats:
    def __init__(self, total=18.50):
        self.total = total
        self.placed = False
        self.cart = []

    def nearby(self):
        return [{"url": "https://www.ubereats.com/store/thai-place/abc", "text": "Thai Place 4.7 25 min"}]

    def search(self, query):
        return self.nearby()

    def menu(self, url):
        return "Pad See Ew $15.95\nGreen Curry $16.95"

    def add_to_cart(self, url, item, quantity=1):
        self.cart.append(item)
        return f"Added {quantity} x {item} to the cart."

    def checkout_summary(self):
        return {"total": self.total, "text": f"Pad See Ew\nTotal ${self.total:.2f}"}

    def place_order(self):
        self.placed = True
        return "Order confirmed"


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
    cfg.write_text('zip_code = "10001"\nordering_enabled = true\nmax_order_total = 25\n')
    monkeypatch.delenv("LUNCH_ZIP_CODE", raising=False)
    s = load_settings(cfg)
    assert s.zip_code == "10001" and s.ordering_enabled is True and s.max_order_total == 25.0
    monkeypatch.setenv("LUNCH_ZIP_CODE", "94103")
    assert load_settings(cfg).location == "94103"
    assert Settings().zip_code == "11210"


def test_parse_total():
    assert parse_total("Subtotal $15.95\nDelivery Fee $0.99\nTotal\n$21.43") == 21.43
    assert parse_total("Total $1,021.00") == 1021.00
    assert parse_total("nothing here") is None


def test_prompt_includes_profile_and_location(store):
    store.set_preference("sushi", "cuisine", 1)
    prompt = build_system_prompt(Settings(zip_code="11210"), store)
    assert "11210" in prompt and "likes cuisine: sushi" in prompt and "Ordering is OFF" in prompt


def test_agent_learns_preference(store):
    model = ScriptedModel(script=[
        call("remember_preference", {"subject": "spicy food", "category": "other", "sentiment": -1}, "c1"),
        AIMessage(content="Got it, nothing spicy."),
    ])
    agent = build_agent(Settings(), store, FakeUberEats(), model=model, checkpointer=InMemorySaver())
    reply = run_turn(agent, {"configurable": {"thread_id": "t"}},
                     {"messages": [{"role": "user", "content": "I don't like spicy"}]})
    assert reply == "Got it, nothing spicy."
    assert store.preferences()[0]["subject"] == "spicy food"


def test_ordering_tools_absent_when_disabled(store):
    model = ScriptedModel(script=[call("place_order", {}, "c1"), AIMessage(content="ok")])
    browser = FakeUberEats()
    agent = build_agent(Settings(ordering_enabled=False), store, browser, model=model,
                        checkpointer=InMemorySaver())
    run_turn(agent, {"configurable": {"thread_id": "t"}}, {"messages": [{"role": "user", "content": "order"}]})
    assert not browser.placed


def _order_agent(store, browser, answers):
    model = ScriptedModel(script=[call("place_order", {}, "c1"), AIMessage(content="done")])
    agent = build_agent(Settings(ordering_enabled=True, max_order_total=40), store, browser,
                        model=model, checkpointer=InMemorySaver())
    replies = iter(answers)
    run_turn(agent, {"configurable": {"thread_id": "t"}},
             {"messages": [{"role": "user", "content": "order it"}]}, ask=lambda _: next(replies))
    return model


def test_order_placed_only_after_yes(store):
    browser = FakeUberEats()
    model = _order_agent(store, browser, ["yes"])
    assert browser.placed
    assert "Order placed for $18.50" in model.seen[-1][-1].content


def test_order_cancelled_on_no(store):
    browser = FakeUberEats()
    model = _order_agent(store, browser, ["no"])
    assert not browser.placed
    assert "declined" in model.seen[-1][-1].content


def test_order_over_limit_refused_without_asking(store):
    browser = FakeUberEats(total=55.00)
    model = _order_agent(store, browser, [])  # would raise StopIteration if it asked
    assert not browser.placed
    assert "over the $40.00 limit" in model.seen[-1][-1].content


def test_order_refused_if_total_changes_after_yes(store):
    browser = FakeUberEats(total=18.50)

    def answer(_):
        browser.total = 24.00  # price changes while the user is deciding
        return "yes"

    model = ScriptedModel(script=[call("place_order", {}, "c1"), AIMessage(content="done")])
    agent = build_agent(Settings(ordering_enabled=True), store, browser, model=model,
                        checkpointer=InMemorySaver())
    run_turn(agent, {"configurable": {"thread_id": "t"}},
             {"messages": [{"role": "user", "content": "order"}]}, ask=answer)
    assert not browser.placed
    assert "total changed" in model.seen[-1][-1].content


def test_browser_crash_is_reported_to_agent_not_raised(store):
    class BrokenUberEats(FakeUberEats):
        def search(self, query):
            raise TimeoutError("Timeout 20000ms exceeded")

    model = ScriptedModel(script=[call("search_restaurants", {"query": "soup"}, "c1"),
                                  AIMessage(content="Uber Eats isn't responding.")])
    agent = build_agent(Settings(), store, BrokenUberEats(), model=model, checkpointer=InMemorySaver())
    reply = run_turn(agent, {"configurable": {"thread_id": "t"}},
                     {"messages": [{"role": "user", "content": "I want soup"}]})
    assert reply == "Uber Eats isn't responding."
    assert "TimeoutError" in model.seen[-1][-1].content


def test_broken_saved_thread_is_repaired(store):
    """A crash mid tool call leaves calls without results; the next turn must still work."""
    from langchain_core.messages import HumanMessage
    from lunch_agent.cli import repair_thread

    model = ScriptedModel(script=[AIMessage(content="Here are some soups.")])
    agent = build_agent(Settings(), store, FakeUberEats(), model=model, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "t"}}
    calls = [{"name": "search_restaurants", "args": {"query": q}, "id": f"c{i}"}
             for i, q in enumerate(["soup", "ramen", "pho", "chowder"])]
    agent.update_state(config, {"messages": [
        HumanMessage("I want soup"), AIMessage(content="", tool_calls=calls), HumanMessage("hello?")]})

    reply = run_turn(agent, config, {"messages": [{"role": "user", "content": "soup please"}]})
    assert reply == "Here are some soups."
    history = agent.get_state(config).values["messages"]
    kinds = [type(m).__name__ for m in history]
    assert kinds[:7] == ["HumanMessage", "AIMessage"] + ["ToolMessage"] * 4 + ["HumanMessage"]
    assert repair_thread(agent, config) == 0


def test_parallel_browser_calls_share_one_thread():
    import threading
    from lunch_agent.ubereats import UberEats

    class Probe(UberEats):
        threads = set()

        @property
        def page(self):
            return None

        def _goto(self, url):
            Probe.threads.add(threading.get_ident())

        def menu(self, store_url):  # undecorated override to reach _goto directly
            return super().menu(store_url)

    from concurrent.futures import ThreadPoolExecutor as Pool
    probe = Probe(Path("/tmp/unused"))
    probe._main_text = lambda limit=0: "menu"
    with Pool(4) as pool:
        list(pool.map(lambda i: probe.menu(f"https://www.ubereats.com/store/x{i}"), range(8)))
    assert len(Probe.threads) == 1
