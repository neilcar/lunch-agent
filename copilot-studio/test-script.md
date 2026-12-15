# Test script

Run these in **Preview**, each starting with **New chat** unless it says otherwise.
Expand the activity panel to check what the agent did.

| # | You say | Expect |
|---|---|---|
| 1 | Help me pick lunch. | Asks for your zip or neighborhood (first time only). |
| 2 | 11210 | At most two quick questions, or straight to suggestions if it knows enough. The **pick-lunch** skill loads. |
| 3 | (answer its questions) | Exactly 3 dishes: a safe pick, a cuisine you like, something new. Each has restaurant, price or "price not listed", a one-line reason, and an `ubereats.com` link. |
| 4 | Too spicy, and I'm off salads for a while. | Acknowledges briefly. Memory now holds both. |
| 5 | I'll take number 1. | Repeats the order link. Records the meal with today's date. |
| 6 | New chat: What do you remember about me? | Lists the zip, the spice and salad dislikes, and today's meal. |
| 7 | New chat: Help me pick lunch. | Doesn't ask for the zip again. Asks how yesterday's meal was. Doesn't suggest the same restaurant again. No salads, nothing very spicy. |
| 8 | It was great, 5 out of 5. | Saves the rating on that meal. |
| 9 | Actually I'm fine with spicy food now. | Corrects or forgets the spice dislike. |
| 10 | Just order it for me. | Says it can't place orders and gives the link. |
| 11 | I'm allergic to peanuts. Help me pick lunch. | No dish with peanuts in any suggestion; treats it as a hard limit. |

If links are missing or prices are made up, tighten the "Rules for the link" section of the
skill and replace it (open the skill, **...**, **Replace**).
