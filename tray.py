from __future__ import annotations

import threading
from typing import Callable, Optional

try:
    import pystray
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - optional dependency
    pystray = None  # type: ignore[assignment]
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]


class SystemTrayController:
    """Optional system tray integration (best-effort, degrades gracefully)."""

    def __init__(
        self,
        on_show: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self._on_show = on_show
        self._on_quit = on_quit
        self._icon: Optional["pystray.Icon"] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def available(self) -> bool:
        return pystray is not None and Image is not None and ImageDraw is not None

    def _create_image(self) -> "Image.Image":  # type: ignore[name-defined]
        # Simple circle icon
        size = 64
        image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.ellipse((8, 8, size - 8, size - 8), fill=(52, 152, 219, 255))
        return image

    def show_icon(self) -> None:
        if not self.available or self._icon is not None:
            return

        def run_icon() -> None:
            menu = pystray.Menu(  # type: ignore[call-arg]
                pystray.MenuItem(  # type: ignore[attr-defined]
                    "Show",
                    lambda icon, item: self._on_show(),
                ),
                pystray.MenuItem(  # type: ignore[attr-defined]
                    "Quit",
                    lambda icon, item: self._on_quit(),
                ),
            )
            self._icon = pystray.Icon(  # type: ignore[attr-defined]
                "DesktopNotifierV2",
                self._create_image(),
                "Desktop Notifier",
                menu,
            )
            self._icon.run()

        self._thread = threading.Thread(target=run_icon, daemon=True)
        self._thread.start()

    def hide_icon(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass
            self._icon = None

