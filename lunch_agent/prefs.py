"""Local SQLite store for what you like, dislike, and have eaten."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS preferences (
    id INTEGER PRIMARY KEY,
    subject TEXT NOT NULL,          -- e.g. 'thai', 'cilantro', 'Joe's Pizza', 'under $20'
    category TEXT NOT NULL,         -- cuisine | ingredient | restaurant | dish | price | other
    sentiment INTEGER NOT NULL,     -- -2 hate .. +2 love
    note TEXT DEFAULT '',
    updated_at TEXT NOT NULL,
    UNIQUE(subject, category)
);
CREATE TABLE IF NOT EXISTS meals (
    id INTEGER PRIMARY KEY,
    restaurant TEXT NOT NULL,
    dish TEXT NOT NULL,
    cuisine TEXT DEFAULT '',
    price REAL,
    rating INTEGER,                 -- 1..5, filled in after you eat
    ordered_via TEXT DEFAULT '',    -- 'agent' or 'manual'
    eaten_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class PreferenceStore:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    # -- preferences -------------------------------------------------------
    def set_preference(self, subject: str, category: str, sentiment: int, note: str = "") -> None:
        sentiment = max(-2, min(2, int(sentiment)))
        self.conn.execute(
            """INSERT INTO preferences(subject, category, sentiment, note, updated_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(subject, category) DO UPDATE SET
                 sentiment=excluded.sentiment, note=excluded.note, updated_at=excluded.updated_at""",
            (subject.strip().lower(), category.strip().lower(), sentiment, note, _now()),
        )
        self.conn.commit()

    def forget_preference(self, subject: str, category: str) -> bool:
        cur = self.conn.execute(
            "DELETE FROM preferences WHERE subject=? AND category=?",
            (subject.strip().lower(), category.strip().lower()),
        )
        self.conn.commit()
        return cur.rowcount > 0

    def preferences(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT subject, category, sentiment, note FROM preferences ORDER BY sentiment DESC, category"
        )
        return [dict(r) for r in rows]

    # -- meals -------------------------------------------------------------
    def record_meal(
        self,
        restaurant: str,
        dish: str,
        cuisine: str = "",
        price: float | None = None,
        ordered_via: str = "manual",
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO meals(restaurant, dish, cuisine, price, ordered_via, eaten_at) VALUES (?,?,?,?,?,?)",
            (restaurant, dish, cuisine.lower(), price, ordered_via, _now()),
        )
        self.conn.commit()
        return cur.lastrowid

    def rate_meal(self, meal_id: int, rating: int) -> bool:
        cur = self.conn.execute(
            "UPDATE meals SET rating=? WHERE id=?", (max(1, min(5, int(rating))), meal_id)
        )
        self.conn.commit()
        return cur.rowcount > 0

    def recent_meals(self, days: int = 14) -> list[dict]:
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        rows = self.conn.execute(
            "SELECT id, restaurant, dish, cuisine, price, rating, eaten_at FROM meals "
            "WHERE eaten_at >= ? ORDER BY eaten_at DESC",
            (since,),
        )
        return [dict(r) for r in rows]

    def unrated_meals(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id, restaurant, dish, eaten_at FROM meals WHERE rating IS NULL ORDER BY eaten_at DESC LIMIT 5"
        )
        return [dict(r) for r in rows]

    # -- summary for the model --------------------------------------------
    def profile_text(self) -> str:
        prefs = self.preferences()
        meals = self.recent_meals()
        lines = []
        if prefs:
            labels = {2: "loves", 1: "likes", 0: "neutral on", -1: "dislikes", -2: "hates"}
            lines.append("Known preferences:")
            for p in prefs:
                note = f" ({p['note']})" if p["note"] else ""
                lines.append(f"- {labels[p['sentiment']]} {p['category']}: {p['subject']}{note}")
        else:
            lines.append("No preferences recorded yet. This is a new user: learn by asking.")
        if meals:
            lines.append("Meals in the last 14 days (newest first):")
            for m in meals:
                rating = f", rated {m['rating']}/5" if m["rating"] else ""
                lines.append(f"- [{m['id']}] {m['eaten_at'][:10]}: {m['dish']} from {m['restaurant']}{rating}")
        unrated = self.unrated_meals()
        if unrated:
            ids = ", ".join(str(m["id"]) for m in unrated)
            lines.append(f"Meals not yet rated (ask how they were): {ids}")
        return "\n".join(lines)
