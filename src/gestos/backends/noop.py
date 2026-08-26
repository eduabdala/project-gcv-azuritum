"""Backend de dry-run: apenas registra as acoes. Util fora do Linux."""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)


class NoopBackend:
    def move_abs(self, x: int, y: int) -> None:
        log.debug("move %d,%d", x, y)

    def button(self, name: str, pressed: bool) -> None:
        log.info("button %s %s", name, "down" if pressed else "up")

    def click(self, name: str) -> None:
        log.info("click %s", name)

    def scroll(self, ticks: int) -> None:
        log.info("scroll %d", ticks)

    def close(self) -> None:
        pass
