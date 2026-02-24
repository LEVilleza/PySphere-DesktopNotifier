from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

ReminderType = Literal["interval", "datetime"]


@dataclass
class Reminder:
    id: str
    title: str
    description: str
    reminder_type: ReminderType
    # For "interval" this is minutes (int); for "datetime" this is a string "YYYY-MM-DD HH:MM"
    schedule_value: Any
    enabled: bool = True
    last_triggered: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        if self.last_triggered is not None:
            data["last_triggered"] = self.last_triggered.isoformat()
        else:
            data["last_triggered"] = None
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Reminder":
        last_trig = data.get("last_triggered")
        last_triggered_dt: Optional[datetime]
        if isinstance(last_trig, str):
            try:
                last_triggered_dt = datetime.fromisoformat(last_trig)
            except ValueError:
                last_triggered_dt = None
        else:
            last_triggered_dt = None

        # Backwards compatibility / type safety
        reminder_type: ReminderType = "interval"
        rt = data.get("reminder_type")
        if rt in ("interval", "datetime"):
            reminder_type = rt

        return cls(
            id=str(data.get("id")),
            title=str(data.get("title", "")),
            description=str(data.get("description", "")),
            reminder_type=reminder_type,
            schedule_value=data.get("schedule_value"),
            enabled=bool(data.get("enabled", True)),
            last_triggered=last_triggered_dt,
        )


class ReminderManager:
    """In-memory manager for reminders plus simple settings."""

    def __init__(self) -> None:
        self._reminders: List[Reminder] = []
        self._play_sound: bool = True

    # ---- Reminder operations (no persistence here; caller handles saving) ----

    @property
    def reminders(self) -> List[Reminder]:
        # Return a shallow copy to avoid outside mutation.
        return list(self._reminders)

    def replace_all(self, reminders: List[Reminder]) -> None:
        self._reminders = list(reminders)

    def add(self, reminder: Reminder) -> None:
        self._reminders.append(reminder)

    def update(self, updated: Reminder) -> None:
        for idx, r in enumerate(self._reminders):
            if r.id == updated.id:
                self._reminders[idx] = updated
                return

    def delete(self, reminder_id: str) -> None:
        self._reminders = [r for r in self._reminders if r.id != reminder_id]

    def get(self, reminder_id: str) -> Optional[Reminder]:
        for r in self._reminders:
            if r.id == reminder_id:
                return r
        return None

    # ---- Settings (currently just sound toggle) ----

    @property
    def play_sound(self) -> bool:
        return self._play_sound

    @play_sound.setter
    def play_sound(self, value: bool) -> None:
        self._play_sound = bool(value)

