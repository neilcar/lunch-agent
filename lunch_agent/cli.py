"""Command line entry point: `lunch`, `lunch login`, `lunch prefs`, `lunch config`."""

from __future__ import annotations

import argparse
import logging
import sqlite3
import sys
from dataclasses import asdict
from datetime import date

from langchain_core.messages import AIMessage, RemoveMessage, ToolMessage
from langgraph.graph.message import REMOVE_ALL_MESSAGES
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from .agent import build_agent
from .config import load_settings
from .prefs import PreferenceStore
from .ubereats import UberEats, UberEatsError


def _text(message) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")


def _last_reply(result) -> str:
    for msg in reversed(result.get("messages", [])):
        if isinstance(msg, AIMessage) and _text(msg).strip():
            return _text(msg).strip()
    return ""


def confirm_order(payload: dict, ask=input) -> dict:
    print("\n" + "=" * 60)
    print("READY TO PLACE THIS UBER EATS ORDER")
    print("=" * 60)
    print(payload.get("summary", ""))
    print("-" * 60)
    print(f"TOTAL: ${payload['total']:.2f}")
    answer = ask("Type 'yes' to place the order, anything else to cancel: ").strip().lower()
    return {"approved": answer == "yes", "total": payload["total"]}


def repair_thread(agent, config) -> int:
    """Fixes a saved conversation left broken by a crash mid tool call.

    The API rejects a history where the assistant asked for tools and no results followed,
    so any unanswered tool calls get a result saying they were interrupted. A pending order
    confirmation from a crashed run is treated as declined. Returns how many were patched.
    """
    state = agent.get_state(config)
    if state.interrupts:
        agent.invoke(Command(resume={"approved": False}), config)
        state = agent.get_state(config)
    messages = state.values.get("messages", []) if state.values else []
    answered = {m.tool_call_id for m in messages if isinstance(m, ToolMessage)}
    fixed, missing = [], 0
    for m in messages:
        fixed.append(m)
        if isinstance(m, AIMessage):
            for call in m.tool_calls:
                if call["id"] not in answered:
                    missing += 1
                    fixed.append(ToolMessage(
                        content="Interrupted: this tool call never finished. Try again if still needed.",
                        tool_call_id=call["id"], name=call["name"]))
    if missing:
        # The results must sit right after the call, so rewrite the whole history.
        agent.update_state(config, {"messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES), *fixed]})
    return missing


def run_turn(agent, config, payload, ask=input):
    """Runs one turn, handling any order confirmation pauses. Returns the reply text."""
    repair_thread(agent, config)
    result = agent.invoke(payload, config)
    while result.get("__interrupt__"):
        request = result["__interrupt__"][0].value
        if request.get("type") == "confirm_order":
            answer = confirm_order(request, ask)
        else:
            answer = {"approved": False}
        result = agent.invoke(Command(resume=answer), config)
    return _last_reply(result)


def cmd_chat(settings) -> None:
    log_path = settings.db_path.with_name("lunch.log")
    store = PreferenceStore(settings.db_path)
    browser = UberEats(settings.browser_profile_dir, headless=not settings.show_browser)
    conn = sqlite3.connect(str(settings.db_path.with_name("conversations.db")), check_same_thread=False)
    agent = build_agent(settings, store, browser, checkpointer=SqliteSaver(conn))
    # One conversation per day: today's lunch chat picks up where it left off.
    config = {"configurable": {"thread_id": f"lunch-{date.today().isoformat()}"}, "recursion_limit": 60}

    if settings.address:
        try:
            browser.set_delivery_location(settings.address)
        except UberEatsError as exc:
            print(f"(note) {exc}")

    print(f"Lunch agent. Delivering to {settings.location}. "
          f"Ordering is {'ON' if settings.ordering_enabled else 'OFF'}. Ctrl-D to quit.\n")
    def say(text: str) -> None:
        try:
            reply = run_turn(agent, config, {"messages": [{"role": "user", "content": text}]})
            print("agent>", reply, "\n")
        except KeyboardInterrupt:
            print("\n(interrupted)\n")
        except Exception as exc:  # noqa: BLE001 - keep the chat alive
            logging.getLogger("lunch_agent").exception("Turn failed")
            print(f"(error) {type(exc).__name__}: {exc}\nFull details: {log_path}\n")

    say("Hi, it's lunch time. Help me pick something.")
    try:
        while True:
            try:
                line = input("you> ").strip()
            except EOFError:
                break
            if not line:
                continue
            if line.lower() in {"quit", "exit"}:
                break
            say(line)
    finally:
        browser.close()


def cmd_login(settings) -> None:
    browser = UberEats(settings.browser_profile_dir, headless=False)
    try:
        browser.interactive_login()
        print("A browser window is open. Sign in to Uber Eats and set your delivery address "
              f"(e.g. {settings.location}).")
        input("Press Enter here when you're done... ")
        print("Signed in." if browser.is_signed_in() else "Still looks signed out; try again.")
    finally:
        browser.close()


def cmd_prefs(settings) -> None:
    print(PreferenceStore(settings.db_path).profile_text())


def cmd_config(settings) -> None:
    for key, value in asdict(settings).items():
        print(f"{key} = {value}")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="lunch", description="Pick (and order) lunch.")
    parser.add_argument("command", nargs="?", default="chat", choices=["chat", "login", "prefs", "config"])
    parser.add_argument("--zip", dest="zip_code", help="Override the delivery zip code")
    parser.add_argument("--address", help="Override the delivery street address")
    parser.add_argument("--order", action="store_true", help="Enable ordering for this run")
    parser.add_argument("--show-browser", action="store_true", help="Show the browser window")
    args = parser.parse_args(argv)

    settings = load_settings()
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=settings.db_path.with_name("lunch.log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if args.zip_code:
        settings.zip_code = args.zip_code
    if args.address:
        settings.address = args.address
    if args.order:
        settings.ordering_enabled = True
    if args.show_browser:
        settings.show_browser = True

    {"chat": cmd_chat, "login": cmd_login, "prefs": cmd_prefs, "config": cmd_config}[args.command](settings)


if __name__ == "__main__":
    sys.exit(main())
