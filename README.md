# lunch-agent

A terminal chat agent that helps you pick lunch from Uber Eats restaurants near you. It
learns what you like as you go, and it can place the order once you approve the total.

Built with LangGraph (`langchain.agents.create_agent`) and Claude through the Anthropic API.

## How it works

- **Chat.** Run `lunch`. It asks a quick question or two, searches Uber Eats, reads a
  couple of menus and suggests 3 dishes.
- **Memory.** Likes, dislikes, meals and ratings are stored in `~/.lunch-agent/lunch.db`
  (SQLite). The agent saves a preference whenever you mention one, and asks how recent
  meals were. `lunch prefs` shows what it knows.
- **Uber Eats.** Uber Eats has no public ordering API for customers, so the agent drives a
  real Chromium browser (Playwright) with its own saved profile in
  `~/.lunch-agent/browser-profile`, where you sign in once.
- **Ordering** (off by default). The agent fills the cart and opens checkout. The
  `place_order` tool then **pauses the agent** (a LangGraph `interrupt`) and shows you the
  cart and total in the terminal. Nothing is ordered unless you type `yes`. It also refuses
  if the total is over `max_order_total`, or if the total changed after you said yes.

## Setup

```bash
git clone <this repo> && cd lunch-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
playwright install chromium

# Claude API credentials (separate from a claude.ai subscription):
ant auth login          # or: export ANTHROPIC_API_KEY=...

mkdir -p ~/.lunch-agent && cp config.example.toml ~/.lunch-agent/config.toml
lunch login             # opens a browser: sign in to Uber Eats and set your address
lunch                   # start chatting
```

## Configuration

Edit `~/.lunch-agent/config.toml`, set `LUNCH_<NAME>` environment variables, or use flags:

| Setting | Default | Notes |
|---|---|---|
| `zip_code` | `11210` | `--zip 10001` for one run |
| `address` | empty | Full street address. If set, the agent tries to select it in Uber Eats at startup. |
| `ordering_enabled` | `false` | `--order` for one run |
| `max_order_total` | `40.0` | Hard cap in USD |
| `model` | `claude-opus-5-5` | Any Claude model id |
| `effort` | `medium` | `low` is cheaper and faster |
| `show_browser` | `false` | `--show-browser` to watch it work |

## Commands

```
lunch            chat (one conversation per day, resumes if you restart)
lunch login      sign in to Uber Eats in the agent's browser
lunch prefs      show saved preferences and recent meals
lunch config     show the settings in effect
```

## Caveats

- **The Uber Eats layer (`lunch_agent/ubereats.py`) is screen-driving.** It reads page text
  and finds buttons by their labels. When Uber Eats changes its site, expect to fix
  selectors there. Run with `--show-browser` to see where it gets stuck.
- Items with required choices (size, sides) are reported back to the agent with the
  options, so it can ask you. Picking options automatically is not built yet.
- Automating a consumer site may go against Uber Eats' terms and can trigger their bot
  checks. Use it on your own account, at your own risk.
- Each lunch chat costs Claude API tokens, roughly 10 to 30 cents per lunch on Opus 5.5, since menus are long. Set `model = "claude-sonnet-5-5"` to cut that in half.

## Tests

```bash
pip install -e ".[dev]" && pytest
```

The tests use a scripted model and a fake Uber Eats, so they need no network or API key.
They cover preference memory, settings, and the order-approval guardrails.
