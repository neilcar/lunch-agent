# lunch-agent

A terminal chat agent that helps you pick lunch for delivery near you. It learns what you
like as you go, suggests 3 specific dishes, and gives you an Uber Eats link for each so you
can order in the app.

Built with LangGraph (`langchain.agents.create_agent`) and Claude through the Anthropic API.

Want it in Teams or Microsoft 365 Copilot instead? [`copilot-studio/`](copilot-studio/README.md)
has a no-code rebuild in Microsoft Copilot Studio.

## How it works

- **Chat.** Run `lunch`. It asks a quick question or two, then suggests 3 dishes: one safe
  pick, one in a cuisine you like, and one new thing to try.
- **Finding places.** Claude's built-in web search looks up restaurants, menus and prices
  near your zip code. It runs on Anthropic's side, so nothing on your machine scrapes sites.
- **Memory.** Likes, dislikes, meals and ratings are stored in `~/.lunch-agent/lunch.db`
  (SQLite). The agent saves a preference whenever you mention one, and asks how recent
  meals were. `lunch prefs` shows what it knows.
- **Ordering** is up to you: tap the Uber Eats link and order in the app.

Why not order automatically? Uber Eats has no public ordering API for customers, and its
site blocks automated browsers with a security check. An earlier version tried browser
automation and was stopped by that check, so it was removed.

## Setup

```bash
git clone <this repo> && cd lunch-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -e .

# Claude API credentials (separate from a claude.ai subscription):
ant auth login          # or: export ANTHROPIC_API_KEY=...

mkdir -p ~/.lunch-agent && cp config.example.toml ~/.lunch-agent/config.toml
lunch
```

## Configuration

Edit `~/.lunch-agent/config.toml`, set `LUNCH_<NAME>` environment variables, or use flags:

| Setting | Default | Notes |
|---|---|---|
| `zip_code` | `11210` | `--zip 10001` for one run |
| `address` | empty | Neighborhood or street address, for more precise results. `--address` for one run |
| `model` | `claude-opus-5-5` | Any Claude model id |
| `effort` | `medium` | `low` is cheaper and faster |
| `max_searches` | `8` | Web searches allowed per reply |

## Commands

```
lunch            chat (one conversation per day, resumes if you restart)
lunch prefs      show saved preferences and recent meals
lunch config     show the settings in effect
```

Errors are shown in the chat and logged to `~/.lunch-agent/lunch.log`; the chat keeps going.

## Cost

Each lunch chat uses Claude API tokens plus web searches (about 1 cent each), typically
10 to 30 cents per lunch on Opus 5.5. Set `model = "claude-sonnet-5-5"` to roughly halve it.

## Tests

```bash
pip install -e ".[dev]" && pytest
```

The tests use a scripted model, so they need no network or API key.
