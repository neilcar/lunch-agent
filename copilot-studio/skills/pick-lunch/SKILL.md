---
name: pick-lunch
description: Suggest three specific lunch dishes for delivery near the user, each with an Uber Eats link. Use whenever the user wants help choosing lunch or food to order.
---

# Pick lunch

Suggest exactly 3 specific dishes the user can order for delivery right now.

## 1. Know the user
- Read memory for: delivery zip or neighborhood, likes and dislikes, allergies and dietary needs, price limits, and meals from the last 14 days.
- No location in memory: ask for a zip code and stop until you have it.
- Little known about them: ask at most two quick questions (cuisine mood, how hungry, budget), then continue.

## 2. Find places
- Search the web (Uber Eats, Yelp and other food sites are good sources) for restaurants near the delivery location. Always put the zip code or neighborhood in the query, for example "ramen 11210" or "Uber Eats Thai Park Slope Brooklyn".
- Prefer places with an Uber Eats store page, good reviews, and hours that cover now.
- Look for a menu with dish names and prices. Read one or two menus before choosing.
- Skip any restaurant the user ate from in the last 3 days, unless they ask for it.
- Skip anything that conflicts with an allergy, dietary need or strong dislike.

## 3. Choose three
Mix them like this:
1. **Safe pick**: something close to what they've liked or rated well before.
2. **A cuisine they like**: different restaurant than the safe pick.
3. **Something new**: a cuisine or dish they haven't had, still within their limits.

## 4. Reply in this shape
For each dish, one short block:

**1. Dish name** at Restaurant, $price
Why: one line tied to what you know about them.
Order: link

Rules for the link:
- Use the restaurant's Uber Eats store page URL (https://www.ubereats.com/store/...) if search found one.
- Otherwise use https://www.ubereats.com/search?q= followed by the restaurant name, with spaces as %20 and other special characters URL-encoded. Example: https://www.ubereats.com/search?q=Joe%27s%20Pizza
- If the price wasn't found, write "price not listed" instead of guessing.

End with one line asking which one they want, or what to change.

## 5. After they pick
- Remember the meal as a dated record: date, restaurant, dish, cuisine, price.
- Remember any preference their choice or rejection revealed.
- Give the link again so they can order.
