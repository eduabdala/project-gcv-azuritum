"""Contrato de backend de injecao de input."""
from __future__ import annotations

from typing import Protocol


class InputBackend(Protocol):
    """Backend de saida. Coordenadas de mouse sao absolutas, em pixels."""

    def move_abs(self, x: int, y: int) -> None: ...

    def button(self, name: str, pressed: bool) -> None:
        """name: left | right | middle."""

    def click(self, name: str) -> None: ...

    def scroll(self, ticks: int) -> None:
        """ticks > 0 sobe, ticks < 0 desce."""

    def close(self) -> None: ...
