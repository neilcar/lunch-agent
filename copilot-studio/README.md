# Lunch Agent in Copilot Studio

The same lunch helper as the Python app in this repo, rebuilt as a Microsoft Copilot Studio
agent you can chat with in Teams, Microsoft 365 Copilot or a web page. It needs no code:
everything here is pasted or uploaded in the Copilot Studio UI, in about 15 minutes.

## What maps to what

| Python app | Copilot Studio |
|---|---|
| System prompt in `agent.py` | Agent **Instructions**: [`instructions.md`](instructions.md) |
| Suggest-3-dishes procedure | A **skill**: [`skills/pick-lunch/SKILL.md`](skills/pick-lunch/SKILL.md) |
| SQLite preferences and meal log (`prefs.py`), `remember_preference`, `record_meal`, `rate_meal` tools | **Memory** (per user, private to them) |
| Claude web search for restaurants and menus | **Public websites** knowledge, scoped to Uber Eats, Yelp and menu sites |
| `uber_eats_link` tool | Link rules inside the skill |
| `zip_code` / `address` settings | The agent asks once, then remembers it |
| `model`, `effort` | The agent's **Model** setting |
| `lunch` CLI | Teams or Microsoft 365 Copilot chat |

What changes in practice:

- **Memory is the model's own notes, not a database.** The agent decides what to keep
  (the instructions tell it what), each user sees only their own, and Microsoft deletes
  memories after 28 days with no use. Fine for a daily lunch habit; a long meal history would
  need Dataverse instead (see "Variations" below).
- **Search is limited to the sites you list.** Agents on the Microsoft Copilot harness have
  no open-web search toggle, so the agent searches through Bing limited to the sites below.
  Uber Eats store pages carry menus and prices, so that's usually enough.
- **Still no ordering.** Same reason as the Python app: Uber Eats has no ordering API for
  customers. The agent gives the link and the user orders in the app.

## Before you start

- A Copilot Studio environment with Dataverse (not a Dataverse for Teams environment).
- Permission to create agents there. The Microsoft Copilot harness bills in
  **Copilot Credits**, so chats, tests and evaluations all use credits.
- Memory and natural-language instructions are in preview, so some names below may move.

## Build it

### 1. Create the agent
1. Open [Copilot Studio](https://copilotstudio.microsoft.com), go to **Home** and select **Agent**.
2. Confirm it uses the **Microsoft Copilot harness** (not the standard harness or Agent Builder).
   The harness can't be changed later.
3. Name it **Lunch Agent**. Description: *Helps you pick lunch for delivery and learns what you like.*

### 2. Instructions
On the **Build** tab, open **Instructions**, paste all of [`instructions.md`](instructions.md),
and select **Save**. Leave **Model** at the default.

### 3. Skill
1. **Build** tab, **Skills**, **Add skill**, **Upload a skill**.
2. Upload [`skills/pick-lunch/SKILL.md`](skills/pick-lunch/SKILL.md). It is a single Markdown file
   with `name` and `description` front matter, which is the accepted format.
3. To change it later: open the skill, **...**, **Replace**.

### 4. Memory
**Build** tab, turn **Memory** on, and **Save**. If the switch isn't there after the first
save, refresh the **Build** page and check the harness.

### 5. Knowledge (where it finds restaurants)
**Build** tab, **Knowledge**, add **Public websites**, one at a time:

| Site | Why |
|---|---|
| `https://www.ubereats.com` | Store pages with menus, prices and the order link |
| `https://www.yelp.com` | Reviews and ratings |
| `https://www.grubhub.com` | Second source for menus and prices |
| `https://www.seamless.com` | Same, strong in NYC |
| `https://www.allmenus.com` | Menus for places that list nowhere else |

Public website sources search through Bing within each site, and URLs deeper than two levels
below the domain are ignored, so keep to the top-level domains above.

### 6. Conversation starters (optional)
Add these so the chat opens with one tap:
- **Pick my lunch**: *Help me pick lunch.*
- **Something new**: *I want to try something new for lunch today.*
- **Cheap and quick**: *Lunch under $15, delivered fast.*
- **What do you know about me?**: *What do you remember about my lunch preferences?*

### 7. Test it
Use **Preview**, then **New chat**, and run [`test-script.md`](test-script.md). Expand the
activity to see when the skill loads and which sites it searched.

### 8. Publish
Publish, then add the **Microsoft 365 / Teams** channel. (SharePoint and WhatsApp channels
aren't supported on this harness.) The first time someone uses it in Teams or Copilot,
they get a notice about memory with a link to review or clear what it remembers.

## Variations

- **Open-web search instead of a site list.** Build it on the **standard harness** instead
  and turn on **Web Search** (Overview page, Knowledge section). That harness doesn't focus
  on Memory, so you'd also store preferences and meals in two Dataverse tables with the
  Dataverse connector's *Add a new row* / *List rows* / *Update a row* tools. More setup,
  but you get the full web and a permanent meal history.
- **Know where you are without asking.** Add the Office 365 Users connector's *Get my
  profile* tool and tell the agent to use the office location as the default delivery area.

## Sources

- [Harnesses overview](https://learn.microsoft.com/en-us/microsoft-copilot-studio/harnesses-overview)
- [Agents on the Microsoft Copilot harness](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/overview)
- [Knowledge sources for these agents](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/knowledge-sources-overview)
- [Upload a skill](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/skills-add-existing)
- [Memory](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/memory-overview) and [Memory FAQ](https://learn.microsoft.com/microsoft-copilot-studio/faq-memory)
- [Web Search on the standard harness](https://learn.microsoft.com/en-us/microsoft-copilot-studio/knowledge-source-settings#web-search)
