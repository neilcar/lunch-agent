"""Command line entry point: `lunch`, `lunch prefs`, `lunch config`."""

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

from .agent import build_agent
from .config import load_settings
from .prefs import PreferenceStore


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


def repair_thread(agent, config) -> int:
    """Fixes a saved conversation left broken by a crash mid tool call.

    The API rejects a history where the assistant asked for tools and no results followed,
    so any unanswered tool calls get a result saying they were interrupted.
    Returns how many were patched.
    """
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


def run_turn(agent, config, payload) -> str:
    """Runs one turn and returns the reply text."""
    repair_thread(agent, config)
    result = agent.invoke(payload, config)
    # A long web search can pause mid-turn; sending the conversation back lets Claude continue.
    for _ in range(3):
        last = result["messages"][-1]
        if not (isinstance(last, AIMessage) and last.response_metadata.get("stop_reason") == "pause_turn"):
            break
        result = agent.invoke({"messages": []}, config)
    return _last_reply(result)


def cmd_chat(settings) -> None:
    log_path = settings.db_path.with_name("lunch.log")
    store = PreferenceStore(settings.db_path)
    conn = sqlite3.connect(str(settings.db_path.with_name("conversations.db")), check_same_thread=False)
    agent = build_agent(settings, store, checkpointer=SqliteSaver(conn))
    # One conversation per day: today's lunch chat picks up where it left off.
    config = {"configurable": {"thread_id": f"lunch-{date.today().isoformat()}"}, "recursion_limit": 60}

    print(f"Lunch agent. Delivering to {settings.location}. Ctrl-D to quit.\n")

    def say(text: str) -> None:
        try:
            print("agent>", run_turn(agent, config, {"messages": [{"role": "user", "content": text}]}), "\n")
        except KeyboardInterrupt:
            print("\n(interrupted)\n")
        except Exception as exc:  # noqa: BLE001 - keep the chat alive
            logging.getLogger("lunch_agent").exception("Turn failed")
            print(f"(error) {type(exc).__name__}: {exc}\nFull details: {log_path}\n")

    say("Hi, it's lunch time. Help me pick something.")
    while True:
        try:
            line = input("you> ").strip()
        except EOFError:
            break
        if line.lower() in {"quit", "exit"}:
            break
        if line:
            say(line)


def cmd_prefs(settings) -> None:
    print(PreferenceStore(settings.db_path).profile_text())


def cmd_config(settings) -> None:
    for key, value in asdict(settings).items():
        print(f"{key} = {value}")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="lunch", description="Pick lunch.")
    parser.add_argument("command", nargs="?", default="chat", choices=["chat", "prefs", "config"])
    parser.add_argument("--zip", dest="zip_code", help="Override the delivery zip code")
    parser.add_argument("--address", help="Override the delivery address or neighborhood")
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

    {"chat": cmd_chat, "prefs": cmd_prefs, "config": cmd_config}[args.command](settings)


if __name__ == "__main__":
    sys.exit(main())
