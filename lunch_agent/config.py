"""Settings for the lunch agent.

Values come from, in order of precedence:
  1. Environment variables (LUNCH_*)
  2. ~/.lunch-agent/config.toml (or the file named by LUNCH_CONFIG)
  3. The defaults below
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

HOME_DIR = Path(os.environ.get("LUNCH_HOME", Path.home() / ".lunch-agent"))


@dataclass
class Settings:
    # Where lunch is delivered. Zip is enough; a neighborhood or address
    # can make search results more precise.
    zip_code: str = "11210"
    address: str = ""

    # Claude model used by the agent.
    model: str = "claude-opus-5-5"
    effort: str = "medium"

    # Most web searches Claude may run for one reply (each costs about a cent).
    max_searches: int = 8

    db_path: Path = field(default_factory=lambda: HOME_DIR / "lunch.db")

    @property
    def location(self) -> str:
        return self.address or self.zip_code


def _coerce(value, default):
    if isinstance(default, bool):
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "on"}
    if isinstance(default, int):
        return int(value)
    if isinstance(default, float):
        return float(value)
    if isinstance(default, Path):
        return Path(value).expanduser()
    return str(value)


def load_settings(config_path: Path | None = None) -> Settings:
    settings = Settings()
    path = config_path or Path(os.environ.get("LUNCH_CONFIG", HOME_DIR / "config.toml"))
    file_values: dict = {}
    if path.exists():
        with open(path, "rb") as fh:
            file_values = tomllib.load(fh)

    for f in fields(Settings):
        default = getattr(settings, f.name)
        env_value = os.environ.get(f"LUNCH_{f.name.upper()}")
        if env_value is not None:
            setattr(settings, f.name, _coerce(env_value, default))
        elif f.name in file_values:
            setattr(settings, f.name, _coerce(file_values[f.name], default))
    return settings
