"""The only module that writes saved data. Wrap these in named functions as the app grows."""

import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / ".data"


def load(name: str) -> dict[str, object]:
    """Return the saved record, or an empty one if it was never saved."""
    path = DATA_DIR / f"{name}.json"
    if not path.is_file():
        return {}
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"{path} does not hold a record")
    return value


def save(name: str, value: dict[str, object]) -> None:
    """Replace the saved record in one step, so a crash never leaves half a file."""
    DATA_DIR.mkdir(exist_ok=True)
    draft = DATA_DIR / f"{name}.json.tmp"
    draft.write_text(json.dumps(value, indent=2), encoding="utf-8")
    draft.replace(DATA_DIR / f"{name}.json")
