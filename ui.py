from __future__ import annotations

import threading
import uuid
from datetime import datetime
from typing import Callable, Dict, Optional

import customtkinter as ctk
from tkinter import messagebox

from models import Reminder, ReminderManager
from scheduler import ReminderScheduler
from storage import load_state, save_state
from tray import SystemTrayController


SCHED_INTERVAL_LABEL = "Interval (minutes)"
DATETIME_LABEL = "Specific DateTime"


class ReminderRow(ctk.CTkFrame):
    def __init__(
        self,
        master,
        reminder: Reminder,
        on_edit: Callable[[Reminder], None],
        on_delete: Callable[[Reminder], None],
        on_toggle_enabled: Callable[[Reminder, bool], None],
        **kwargs,
    ):
        super().__init__(master, **kwargs)
        self._reminder = reminder
        self._on_edit = on_edit
        self._on_delete = on_delete
        self._on_toggle_enabled = on_toggle_enabled

        self.columnconfigure(0, weight=3)
        self.columnconfigure(1, weight=1)
        self.columnconfigure(2, weight=0)

        self.title_label = ctk.CTkLabel(self, text=reminder.title, anchor="w")
        self.title_label.grid(row=0, column=0, sticky="ew", padx=4, pady=(2, 0))

        schedule_text = self._format_schedule(reminder)
        desc_parts = [schedule_text]
        if reminder.description:
            desc_parts.append(f"- {reminder.description}")
        desc_full = " ".join(desc_parts)
        self.desc_label = ctk.CTkLabel(
            self,
            text=desc_full,
            anchor="w",
            text_color=("gray70", "gray60"),
        )
        self.desc_label.grid(row=1, column=0, sticky="ew", padx=4, pady=(0, 4))

        self.enabled_switch = ctk.CTkSwitch(
            self,
            text="Enabled",
            command=self._on_switch_toggled,
        )
        self.enabled_switch.grid(row=0, column=1, rowspan=2, padx=4, pady=4, sticky="e")
        self.enabled_switch.select() if reminder.enabled else self.enabled_switch.deselect()

        self.edit_button = ctk.CTkButton(
            self,
            text="Edit",
            width=60,
            command=self._on_edit_clicked,
        )
        self.edit_button.grid(row=0, column=2, padx=4, pady=(4, 0))

        self.delete_button = ctk.CTkButton(
            self,
            text="Delete",
            width=60,
            fg_color="firebrick",
            hover_color="#b22222",
            command=self._on_delete_clicked,
        )
        self.delete_button.grid(row=1, column=2, padx=4, pady=(0, 4))

    @staticmethod
    def _format_schedule(reminder: Reminder) -> str:
        if reminder.reminder_type == "interval":
            return f"Every {reminder.schedule_value} minute(s)"
        if reminder.reminder_type == "datetime":
            return f"At {reminder.schedule_value}"
        return ""

    def update_data(self, reminder: Reminder) -> None:
        self._reminder = reminder
        self.title_label.configure(text=reminder.title)
        schedule_text = self._format_schedule(reminder)
        desc_parts = [schedule_text]
        if reminder.description:
            desc_parts.append(f"- {reminder.description}")
        self.desc_label.configure(text=" ".join(desc_parts))
        if reminder.enabled:
            self.enabled_switch.select()
        else:
            self.enabled_switch.deselect()

    def _on_edit_clicked(self) -> None:
        self._on_edit(self._reminder)

    def _on_delete_clicked(self) -> None:
        self._on_delete(self._reminder)

    def _on_switch_toggled(self) -> None:
        enabled = bool(self.enabled_switch.get())
        self._on_toggle_enabled(self._reminder, enabled)


class ReminderListFrame(ctk.CTkScrollableFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self._rows: Dict[str, ReminderRow] = {}
        self.grid_columnconfigure(0, weight=1)

    def upsert_reminder(
        self,
        reminder: Reminder,
        on_edit: Callable[[Reminder], None],
        on_delete: Callable[[Reminder], None],
        on_toggle_enabled: Callable[[Reminder, bool], None],
    ) -> None:
        existing = self._rows.get(reminder.id)
        if existing is None:
            row_index = len(self._rows)
            row = ReminderRow(
                self,
                reminder=reminder,
                on_edit=on_edit,
                on_delete=on_delete,
                on_toggle_enabled=on_toggle_enabled,
            )
            row.grid(row=row_index, column=0, sticky="ew", padx=4, pady=2)
            self._rows[reminder.id] = row
        else:
            existing.update_data(reminder)

    def remove_reminder(self, reminder_id: str) -> None:
        row = self._rows.pop(reminder_id, None)
        if row is not None:
            row.destroy()
            # Compact remaining rows without recreating widgets
            for idx, (rid, rrow) in enumerate(self._rows.items()):
                rrow.grid_configure(row=idx)

    def sync_from_manager(
        self,
        manager: ReminderManager,
        on_edit: Callable[[Reminder], None],
        on_delete: Callable[[Reminder], None],
        on_toggle_enabled: Callable[[Reminder, bool], None],
    ) -> None:
        # Add/update rows for existing reminders
        existing_ids = set(self._rows.keys())
        manager_ids = {r.id for r in manager.reminders}

        for reminder in manager.reminders:
            self.upsert_reminder(reminder, on_edit, on_delete, on_toggle_enabled)

        # Remove deleted ones
        to_remove = existing_ids - manager_ids
        for rid in list(to_remove):
            self.remove_reminder(rid)


class MainApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")

        self.title("Desktop Notifier V2")
        self.geometry("700x500")
        self.minsize(640, 420)

        self._manager = ReminderManager()
        reminders, play_sound = load_state()
        self._manager.replace_all(reminders)
        self._manager.play_sound = play_sound

        self._scheduler = ReminderScheduler(
            self._manager,
            poll_interval_seconds=5,
            on_reminder_fired=self._on_reminder_fired_background,
        )

        self._tray = SystemTrayController(
            on_show=self._show_from_tray,
            on_quit=self._quit_from_tray,
        )

        self._editing_id: Optional[str] = None

        self._build_ui()

        # Start scheduler thread
        self._scheduler.start()

        # Override close behavior to support tray
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---- UI construction --------------------------------------------------

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Top input area
        input_frame = ctk.CTkFrame(self)
        input_frame.grid(row=0, column=0, sticky="nsew", padx=12, pady=(12, 6))
        input_frame.grid_columnconfigure(1, weight=1)

        title_label = ctk.CTkLabel(input_frame, text="Title")
        title_label.grid(row=0, column=0, padx=(8, 4), pady=(8, 4), sticky="w")
        self.title_entry = ctk.CTkEntry(input_frame, placeholder_text="Reminder title")
        self.title_entry.grid(row=0, column=1, columnspan=3, padx=(4, 8), pady=(8, 4), sticky="ew")

        desc_label = ctk.CTkLabel(input_frame, text="Description")
        desc_label.grid(row=1, column=0, padx=(8, 4), pady=4, sticky="nw")
        self.description_text = ctk.CTkTextbox(input_frame, height=60)
        self.description_text.insert("1.0", "")
        self.description_text.grid(row=1, column=1, columnspan=3, padx=(4, 8), pady=4, sticky="ew")

        type_label = ctk.CTkLabel(input_frame, text="Schedule Type")
        type_label.grid(row=2, column=0, padx=(8, 4), pady=4, sticky="w")

        self.schedule_type_var = ctk.StringVar(value=SCHED_INTERVAL_LABEL)
        self.schedule_type_menu = ctk.CTkOptionMenu(
            input_frame,
            values=[SCHED_INTERVAL_LABEL, DATETIME_LABEL],
            variable=self.schedule_type_var,
            command=self._on_schedule_type_changed,
        )
        self.schedule_type_menu.grid(row=2, column=1, padx=4, pady=4, sticky="w")

        self.schedule_value_entry = ctk.CTkEntry(
            input_frame,
            placeholder_text="Enter minutes (e.g., 30)",
        )
        self.schedule_value_entry.grid(row=2, column=2, padx=4, pady=4, sticky="ew")

        self.sound_switch = ctk.CTkSwitch(
            input_frame,
            text="Sound",
            command=self._on_sound_toggled,
        )
        if self._manager.play_sound:
            self.sound_switch.select()
        else:
            self.sound_switch.deselect()
        self.sound_switch.grid(row=2, column=3, padx=(4, 8), pady=4, sticky="e")

        self.save_button = ctk.CTkButton(
            input_frame,
            text="Add Reminder",
            command=self._on_save_clicked,
        )
        self.save_button.grid(row=3, column=1, padx=4, pady=(4, 8), sticky="w")

        self.clear_button = ctk.CTkButton(
            input_frame,
            text="Clear",
            command=self._clear_form,
        )
        self.clear_button.grid(row=3, column=2, padx=4, pady=(4, 8), sticky="w")

        self.tray_button = ctk.CTkButton(
            input_frame,
            text="Minimize to Tray" if self._tray.available else "Tray (pystray not installed)",
            command=self._on_minimize_to_tray,
            state="normal" if self._tray.available else "disabled",
        )
        self.tray_button.grid(row=3, column=3, padx=(4, 8), pady=(4, 8), sticky="e")

        # Quick-add buttons
        quick_frame = ctk.CTkFrame(self)
        quick_frame.grid(row=1, column=0, sticky="new", padx=12, pady=(0, 6))
        quick_frame.grid_columnconfigure((0, 1, 2), weight=1)

        ctk.CTkLabel(quick_frame, text="Quick Add:").grid(
            row=0, column=0, padx=8, pady=(6, 4), sticky="w"
        )

        quick_btn1 = ctk.CTkButton(
            quick_frame,
            text="Drink Water",
            command=lambda: self._quick_add("Drink Water", "Take a sip of water.", 60),
        )
        quick_btn1.grid(row=0, column=1, padx=4, pady=(6, 4), sticky="ew")

        quick_btn2 = ctk.CTkButton(
            quick_frame,
            text="Stretch",
            command=lambda: self._quick_add("Stretch", "Stand up and stretch your body.", 90),
        )
        quick_btn2.grid(row=0, column=2, padx=4, pady=(6, 4), sticky="ew")

        quick_btn3 = ctk.CTkButton(
            quick_frame,
            text="Rest Eyes",
            command=lambda: self._quick_add("Rest Eyes", "Look away from the screen.", 30),
        )
        quick_btn3.grid(row=0, column=3, padx=4, pady=(6, 4), sticky="ew")

        # Reminder list
        list_frame = ctk.CTkFrame(self)
        list_frame.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 12))
        list_frame.grid_rowconfigure(0, weight=1)
        list_frame.grid_columnconfigure(0, weight=1)

        list_label = ctk.CTkLabel(list_frame, text="Reminders")
        list_label.grid(row=0, column=0, sticky="w", padx=8, pady=(6, 4))

        self.reminder_list = ReminderListFrame(list_frame)
        self.reminder_list.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))

        self.reminder_list.sync_from_manager(
            self._manager,
            on_edit=self._start_edit,
            on_delete=self._delete_reminder,
            on_toggle_enabled=self._toggle_enabled,
        )

    # ---- Event handlers ---------------------------------------------------

    def _on_schedule_type_changed(self, value: str) -> None:
        if value == SCHED_INTERVAL_LABEL:
            self.schedule_value_entry.configure(placeholder_text="Enter minutes (e.g., 30)")
        else:
            self.schedule_value_entry.configure(placeholder_text="YYYY-MM-DD HH:MM")

    def _on_sound_toggled(self) -> None:
        self._manager.play_sound = bool(self.sound_switch.get())
        save_state(self._manager)

    def _on_save_clicked(self) -> None:
        title = self.title_entry.get().strip()
        description = self.description_text.get("1.0", "end").strip()
        schedule_value_raw = self.schedule_value_entry.get().strip()
        schedule_type_label = self.schedule_type_var.get()

        if not title:
            messagebox.showwarning("Validation", "Title is required.")
            return
        if not schedule_value_raw:
            messagebox.showwarning("Validation", "Schedule value is required.")
            return

        if schedule_type_label == SCHED_INTERVAL_LABEL:
            # Validate interval minutes
            try:
                minutes = int(schedule_value_raw)
                if minutes <= 0:
                    raise ValueError()
            except ValueError:
                messagebox.showerror(
                    "Invalid interval",
                    "Please enter a positive integer number of minutes (e.g., 30).",
                )
                return
            reminder_type = "interval"
            schedule_value = minutes
        else:
            # Validate datetime format
            try:
                datetime.strptime(schedule_value_raw, "%Y-%m-%d %H:%M")
            except ValueError:
                messagebox.showerror(
                    "Invalid date/time",
                    "Please use format YYYY-MM-DD HH:MM (e.g., 2026-02-24 14:30).",
                )
                return
            reminder_type = "datetime"
            schedule_value = schedule_value_raw

        if self._editing_id is None:
            reminder = Reminder(
                id=uuid.uuid4().hex,
                title=title,
                description=description,
                reminder_type=reminder_type,  # type: ignore[arg-type]
                schedule_value=schedule_value,
                enabled=True,
                last_triggered=None,
            )
            self._manager.add(reminder)
        else:
            existing = self._manager.get(self._editing_id)
            if not existing:
                # Fallback: treat as new
                reminder = Reminder(
                    id=uuid.uuid4().hex,
                    title=title,
                    description=description,
                    reminder_type=reminder_type,  # type: ignore[arg-type]
                    schedule_value=schedule_value,
                    enabled=True,
                    last_triggered=None,
                )
                self._manager.add(reminder)
            else:
                existing.title = title
                existing.description = description
                existing.reminder_type = reminder_type  # type: ignore[assignment]
                existing.schedule_value = schedule_value
                # Do not reset last_triggered here
                self._manager.update(existing)
                reminder = existing

        save_state(self._manager)
        self.reminder_list.upsert_reminder(
            reminder,
            on_edit=self._start_edit,
            on_delete=self._delete_reminder,
            on_toggle_enabled=self._toggle_enabled,
        )
        self._clear_form()

    def _clear_form(self) -> None:
        self._editing_id = None
        self.save_button.configure(text="Add Reminder")
        self.title_entry.delete(0, "end")
        self.description_text.delete("1.0", "end")
        self.schedule_value_entry.delete(0, "end")
        self.schedule_type_var.set(SCHED_INTERVAL_LABEL)
        self._on_schedule_type_changed(SCHED_INTERVAL_LABEL)

    def _start_edit(self, reminder: Reminder) -> None:
        self._editing_id = reminder.id
        self.save_button.configure(text="Save Changes")
        self.title_entry.delete(0, "end")
        self.title_entry.insert(0, reminder.title)
        self.description_text.delete("1.0", "end")
        if reminder.description:
            self.description_text.insert("1.0", reminder.description)
        if reminder.reminder_type == "interval":
            self.schedule_type_var.set(SCHED_INTERVAL_LABEL)
            self._on_schedule_type_changed(SCHED_INTERVAL_LABEL)
            self.schedule_value_entry.delete(0, "end")
            self.schedule_value_entry.insert(0, str(reminder.schedule_value))
        else:
            self.schedule_type_var.set(DATETIME_LABEL)
            self._on_schedule_type_changed(DATETIME_LABEL)
            self.schedule_value_entry.delete(0, "end")
            self.schedule_value_entry.insert(0, str(reminder.schedule_value))

    def _delete_reminder(self, reminder: Reminder) -> None:
        if messagebox.askyesno("Delete", f"Delete reminder '{reminder.title}'?"):
            self._manager.delete(reminder.id)
            save_state(self._manager)
            self.reminder_list.remove_reminder(reminder.id)
            if self._editing_id == reminder.id:
                self._clear_form()

    def _toggle_enabled(self, reminder: Reminder, enabled: bool) -> None:
        reminder.enabled = enabled
        self._manager.update(reminder)
        save_state(self._manager)

    def _quick_add(self, title: str, description: str, default_minutes: int) -> None:
        reminder = Reminder(
            id=uuid.uuid4().hex,
            title=title,
            description=description,
            reminder_type="interval",  # type: ignore[arg-type]
            schedule_value=default_minutes,
            enabled=True,
            last_triggered=None,
        )
        self._manager.add(reminder)
        save_state(self._manager)
        self.reminder_list.upsert_reminder(
            reminder,
            on_edit=self._start_edit,
            on_delete=self._delete_reminder,
            on_toggle_enabled=self._toggle_enabled,
        )

    # ---- Tray integration & window lifecycle ------------------------------

    def _on_minimize_to_tray(self) -> None:
        if not self._tray.available:
            return
        self.withdraw()
        # Show tray icon in separate thread
        self._tray.show_icon()

    def _show_from_tray(self) -> None:
        # Called from tray thread; marshal back to UI thread
        def _show() -> None:
            self.deiconify()
            self.lift()
            self.focus_force()
            self._tray.hide_icon()

        self.after(0, _show)

    def _quit_from_tray(self) -> None:
        def _quit() -> None:
            self._tray.hide_icon()
            self._scheduler.stop()
            self.destroy()

        self.after(0, _quit)

    def _on_close(self) -> None:
        if self._tray.available:
            # Default to minimizing to tray instead of quitting
            self._on_minimize_to_tray()
        else:
            self._scheduler.stop()
            self.destroy()

    # ---- Scheduler callback (background thread) ----------------------------

    def _on_reminder_fired_background(self, reminder: Reminder) -> None:
        # If we want to reflect changes (e.g., one-shot disable) in UI,
        # schedule a sync on the main thread.
        def _sync() -> None:
            self.reminder_list.sync_from_manager(
                self._manager,
                on_edit=self._start_edit,
                on_delete=self._delete_reminder,
                on_toggle_enabled=self._toggle_enabled,
            )

        # Avoid spamming UI updates: use a small debounce via separate thread
        threading.Thread(target=lambda: self.after(0, _sync), daemon=True).start()


def run_app() -> None:
    app = MainApp()
    app.mainloop()

