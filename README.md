# Desktop Notifier V2

Lightweight Windows desktop reminder / notifier application built with **Python**, **customtkinter**, and **plyer**.

## Features

- Interval reminders (every N minutes)
- Specific date/time reminders (one-off)
- Background scheduler thread (non-blocking UI)
- JSON persistence of reminders
- Enable / disable reminders
- Edit / delete reminders
- Quick-add bodily needs (Drink Water, Stretch, Rest Eyes)
- Optional system tray support (if `pystray` is installed)
- Optional sound alert

## Requirements

- Python 3.10+
- See `requirements.txt` for Python dependencies

## Running the App

1. Create a virtual environment (recommended).
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Run the application:

```bash
python main.py
```

Reminders are stored in `reminders.json` in the same directory as the code or built executable.

## Building a Windows Executable (PyInstaller)

To create a single-file `DesktopNotifierV2.exe` for distribution:

1. Install PyInstaller (once per environment):

```bash
pip install pyinstaller
```

2. From the project directory, run:

```bash
pyinstaller --noconsole --onefile --name DesktopNotifierV2 main.py
```

3. The compiled executable will appear in the `dist` folder as `DesktopNotifierV2.exe`.

When running the built executable, `reminders.json` will be created next to `DesktopNotifierV2.exe`, so you can keep the app and its data together when copying it to another machine.
