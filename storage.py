from __future__ import annotations

import json
import os
import sys
from typing import List, Tuple

from models import Reminder, ReminderManager


def _base_dir() -> str:
    """Return directory suitable for storing mutable app data.

    When frozen with PyInstaller, this is the directory of the executable.
    Otherwise, it is the directory containing this file.
    """
    if getattr(sys, "frozen", False) and hasattr(sys, "executable"):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _reminders_file_path() -> str:
    base_dir = _base_dir()
    return os.path.join(base_dir, "reminders.json")


def load_state() -> Tuple[List[Reminder], bool]:
    """Load reminders and settings from JSON.

    Returns (reminders, play_sound_flag).
    """
    path = _reminders_file_path()
    if not os.path.exists(path):
        return [], True

    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, json.JSONDecodeError):
        return [], True

    reminders_data = raw.get("reminders", [])
    settings = raw.get("settings", {})
    play_sound = bool(settings.get("play_sound", True))

    reminders: List[Reminder] = []
    for item in reminders_data:
        try:
            reminders.append(Reminder.from_dict(item))
        except Exception:
            # Skip invalid items gracefully
            continue

    return reminders, play_sound


def save_state(manager: ReminderManager) -> None:
    path = _reminders_file_path()
    data = {
        "reminders": [r.to_dict() for r in manager.reminders],
        "settings": {
            "play_sound": manager.play_sound,
        },
    }
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError:
        # Fail silently; we avoid console spam per requirements.
        return

