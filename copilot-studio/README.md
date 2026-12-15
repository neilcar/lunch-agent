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
| Claude web search for restaurants and menus | **Search all websites** knowledge (on by default) |
| `uber_eats_link` tool | Link rules inside the skill |
| `zip_code` / `address` settings | The agent asks once, then remembers it |
| `model`, `effort` | The agent's **Model** setting |
| `lunch` CLI | Teams or Microsoft 365 Copilot chat |

What changes in practice:

- **Memory is the model's own notes, not a database.** The agent decides what to keep
  (the instructions tell it what), each user sees only their own, and Microsoft deletes
  memories after 28 days with no use. Fine for a daily lunch habit; a long meal history would
  need Dataverse instead (see "Variations" below).
- **Search goes through Bing.** New agents start with **Search all websites** on, which plays
  the part of Claude's web search. You can narrow it to a few food sites instead (step 5).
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
3. Name it **Lunch Agent**. The create flow asks only for a name; there is no description field.
4. Check you're in the right environment (picker at the top right) before creating it.
5. New agents come with a **Work IQ** tool. Lunch Agent doesn't need it; leaving it is harmless.

### 2. Instructions
On the **Build** tab, open **Instructions**, paste all of [`instructions.md`](instructions.md),
and select **Save** in the top bar (the editor has no Save of its own). Leave **Model** at **Auto**.

### 3. Skill
1. **Build** tab, **Skills**, **Add skill**, **Upload a skill**.
2. Upload [`skills/pick-lunch/SKILL.md`](skills/pick-lunch/SKILL.md). It is a single Markdown file
   with `name` and `description` front matter, which is the accepted format.
3. To change it later: open the skill, **...**, **Replace**.

### 4. Memory
**Build** tab, turn **Memory** on, and **Save**. If the switch isn't there after the first
save, refresh the **Build** page and check the harness.

### 5. Knowledge (where it finds restaurants)
Nothing to do: **Search all websites** is on by default and covers restaurants, menus and
Uber Eats store pages.

Optional, to limit searching to food sites: **Knowledge**, **+**, **Public websites**, turn off
**Search all websites** (the site box stays disabled while it's on), then add:

| Site | Why |
|---|---|
| `https://www.ubereats.com` | Store pages with menus, prices and the order link |
| `https://www.yelp.com` | Reviews and ratings |
| `https://www.grubhub.com` | Second source for menus and prices |
| `https://www.seamless.com` | Same, strong in NYC |
| `https://www.allmenus.com` | Menus for places that list nowhere else |

Public website sources search through Bing within each site, and URLs deeper than two levels
below the domain are ignored, so keep to the top-level domains above.

### 6. Suggested prompts (optional)
Under **...**, **Settings**, **Greeting & prompts**, add these so the chat opens with one tap:
- **Pick my lunch**: *Help me pick lunch.*
- **Something new**: *I want to try something new for lunch today.*
- **Cheap and quick**: *Lunch under $15, delivered fast.*
- **What do you know about me?**: *What do you remember about my lunch preferences?*

### 7. Test it
Use **Preview**, then **New chat**, and run [`test-script.md`](test-script.md). Preview uses
Copilot Credits: if it says the environment is out of credits, an admin has to allocate some
to that environment in the Power Platform admin center first. Expand the
activity to see when the skill loads and which sites it searched.

### 8. Publish
Publish, then add the **Microsoft 365 / Teams** channel. (SharePoint and WhatsApp channels
aren't supported on this harness.) The first time someone uses it in Teams or Copilot,
they get a notice about memory with a link to review or clear what it remembers.

## Variations

- **Permanent meal history.** Memory forgets after 28 days without use. To keep a full
  history, store preferences and meals in two Dataverse tables and give the agent the
  Dataverse connector's *Add a new row*, *List rows* and *Update a row* tools.
- **Know where you are without asking.** Add the Office 365 Users connector's *Get my
  profile* tool and tell the agent to use the office location as the default delivery area.

## Sources

- [Harnesses overview](https://learn.microsoft.com/en-us/microsoft-copilot-studio/harnesses-overview)
- [Agents on the Microsoft Copilot harness](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/overview)
- [Knowledge sources for these agents](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/knowledge-sources-overview)
- [Upload a skill](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/skills-add-existing)
- [Memory](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/memory-overview) and [Memory FAQ](https://learn.microsoft.com/microsoft-copilot-studio/faq-memory)
