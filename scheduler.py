from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta
from typing import Callable, Optional

try:
    from plyer import notification
except ImportError:  # pragma: no cover - runtime dependency
    notification = None  # type: ignore[assignment]

try:
    import winsound
except ImportError:  # pragma: no cover - non-Windows platforms
    winsound = None  # type: ignore[assignment]

from models import Reminder, ReminderManager
from storage import save_state


class ReminderScheduler:
    """Background scheduler that checks reminders and fires notifications."""

    def __init__(
        self,
        manager: ReminderManager,
        poll_interval_seconds: int = 5,
        on_reminder_fired: Optional[Callable[[Reminder], None]] = None,
    ) -> None:
        self._manager = manager
        self._poll_interval_seconds = max(1, int(poll_interval_seconds))
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        # Optional callback on UI thread (scheduled via `after` by caller)
        self._on_reminder_fired = on_reminder_fired
        # Internal lock to avoid races between scheduler and UI logic
        self._lock = threading.Lock()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)

    # ---- Internal helpers -------------------------------------------------

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            self._check_reminders()
            # Avoid tight loop
            self._stop_event.wait(self._poll_interval_seconds)

    def _check_reminders(self) -> None:
        now = datetime.now()
        fired_any = False

        with self._lock:
            reminders = self._manager.reminders
            for r in reminders:
                if not r.enabled:
                    continue

                if r.reminder_type == "interval":
                    if self._should_fire_interval(r, now):
                        self._fire(r)
                        fired_any = True
                elif r.reminder_type == "datetime":
                    if self._should_fire_datetime(r, now):
                        self._fire(r)
                        # One-shot: disable after first trigger
                        r.enabled = False
                        self._manager.update(r)
                        fired_any = True

        if fired_any:
            save_state(self._manager)

    def _should_fire_interval(self, reminder: Reminder, now: datetime) -> bool:
        try:
            minutes = int(reminder.schedule_value)
        except (TypeError, ValueError):
            return False
        if minutes <= 0:
            return False

        delta = timedelta(minutes=minutes)
        if reminder.last_triggered is None:
            # Fire first time after the interval has elapsed since creation is unknown.
            # To avoid spamming immediately on load, require at least one interval.
            return False

        return now - reminder.last_triggered >= delta

    def _should_fire_datetime(self, reminder: Reminder, now: datetime) -> bool:
        if reminder.last_triggered is not None:
            return False
        value = str(reminder.schedule_value)
        try:
            scheduled = datetime.strptime(value, "%Y-%m-%d %H:%M")
        except ValueError:
            return False
        return now >= scheduled

    def _fire(self, reminder: Reminder) -> None:
        # Update last_triggered
        reminder.last_triggered = datetime.now()
        self._manager.update(reminder)

        # Desktop notification
        if notification is not None:
            try:
                notification.notify(
                    title=reminder.title or "Reminder",
                    message=reminder.description or self._describe_schedule(reminder),
                    timeout=10,
                    app_name="DesktopNotifierV2",
                )
            except Exception:
                # Avoid console spam
                pass

        # Optional sound
        if self._manager.play_sound and winsound is not None:
            try:
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            except Exception:
                pass

        # Optional UI callback (must be scheduled onto main thread by caller)
        if self._on_reminder_fired is not None:
            try:
                self._on_reminder_fired(reminder)
            except Exception:
                # Never let callback crash scheduler
                pass

    @staticmethod
    def _describe_schedule(reminder: Reminder) -> str:
        if reminder.reminder_type == "interval":
            return f"Every {reminder.schedule_value} minute(s)"
        if reminder.reminder_type == "datetime":
            return f"At {reminder.schedule_value}"
        return ""

