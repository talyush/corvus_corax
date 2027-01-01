"""Corvus Corax v1.5 — Live Cognitive Ticker (Bilişsel Nabız).

Tek satırlık, geçici ve canlı güncellenen durum göstergesi.
- TTY + rich varsa `rich.live.Live` spinner kullanır.
- TTY yoksa veya rich kullanılamıyorsa sade ANSI / log satırına düşer.
- `finish()` / `with` çıkışı sonrası geçici satırı temizler; ekranda yalnızca
  nihai BLUF brifingi kalır.
"""

from __future__ import annotations

import sys
import threading
import time
from typing import Optional

try:
    from rich.console import Console
    from rich.live import Live
    from rich.spinner import Spinner
    from rich.text import Text
    _RICH_AVAILABLE = True
except Exception:
    _RICH_AVAILABLE = False


class CognitivePulse:
    """Tek satırlık canlı bilişsel nabız göstergesi."""

    def __init__(self, total_steps: int = 4, enabled: bool = True, stream=None, use_rich: Optional[bool] = None):
        self.total_steps = max(1, int(total_steps))
        self.current_step = 0
        self.enabled = enabled
        self.stream = stream if stream is not None else sys.stdout
        self._is_tty = bool(getattr(self.stream, "isatty", lambda: False)())
        self._use_rich = (_RICH_AVAILABLE and self._is_tty) if use_rich is None else (use_rich and _RICH_AVAILABLE)
        self._live = None
        self._spinner = None
        self._message = ""
        self._events = []
        self._lock = threading.Lock()
        self._started = False

    def __enter__(self) -> "CognitivePulse":
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        self.stop(clear=True)
        return False

    def start(self) -> "CognitivePulse":
        if not self.enabled or self._started:
            return self
        self._started = True
        if self._use_rich:
            try:
                console = Console(file=self.stream, force_terminal=True)
                self._spinner = Spinner("dots", text="Corvus hazırlanıyor...")
                self._live = Live(
                    self._spinner,
                    console=console,
                    refresh_per_second=10,
                    transient=True,
                )
                self._live.start()
            except Exception:
                self._use_rich = False
                self._live = None
        return self

    def update(self, message: str, step: Optional[int] = None) -> None:
        with self._lock:
            if step is not None:
                self.current_step = max(0, min(self.total_steps, int(step)))
            self._message = str(message)
            label = f"[{self.current_step}/{self.total_steps}] {self._message}" if self.current_step else self._message
            self._events.append({"step": self.current_step, "message": self._message, "ts": time.time()})

            if not self.enabled:
                return
            if not self._started:
                self.start()

            if self._use_rich and self._live is not None:
                try:
                    t = Text()
                    t.append(f"[{self.current_step}/{self.total_steps}] ", style="bold cyan") if self.current_step else None
                    t.append(self._message, style="white")
                    self._spinner.update(text=t)
                    self._live.update(self._spinner, refresh=True)
                    return
                except Exception:
                    self._use_rich = False

            if self._is_tty:
                try:
                    self.stream.write(f"\r\033[2K  ◌ {label}")
                    self.stream.flush()
                except Exception:
                    pass

    def advance(self, message: str) -> None:
        self.update(message, step=min(self.total_steps, self.current_step + 1))

    def stop(self, clear: bool = True) -> None:
        with self._lock:
            if not self._started:
                return
            self._started = False
            if self._live is not None:
                try:
                    self._live.stop()
                except Exception:
                    pass
                self._live = None
                return
            if clear and self.enabled and self._is_tty:
                try:
                    self.stream.write("\r\033[2K")
                    self.stream.flush()
                except Exception:
                    pass

    @property
    def events(self):
        return list(self._events)
