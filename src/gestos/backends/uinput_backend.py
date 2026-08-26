"""Injecao de input via /dev/uinput (funciona em X11 e Wayland).

Usa eventos relativos (REL_X/REL_Y) porque o libinput classifica de forma
inequivoca um device com REL+BTN_MOUSE como mouse. A posicao absoluta e
mantida internamente e convertida em deltas.
"""
from __future__ import annotations

from evdev import UInput, ecodes as e

_BUTTONS = {
    "left": e.BTN_LEFT,
    "right": e.BTN_RIGHT,
    "middle": e.BTN_MIDDLE,
}

_CAPS = {
    e.EV_KEY: list(_BUTTONS.values()),
    e.EV_REL: [e.REL_X, e.REL_Y, e.REL_WHEEL],
}


class UinputBackend:
    def __init__(self, width: int, height: int, name: str = "gestos-virtual-mouse"):
        self._w = width
        self._h = height
        # comeca no centro; o primeiro move re-ancora via deltas
        self._x = width // 2
        self._y = height // 2
        try:
            self._ui = UInput(_CAPS, name=name, version=0x1)
        except PermissionError as exc:
            raise PermissionError(
                "sem acesso a /dev/uinput. Instale scripts/60-gestos-uinput.rules "
                "e adicione seu usuario ao grupo 'input'."
            ) from exc

    def move_abs(self, x: int, y: int) -> None:
        x = max(0, min(self._w - 1, int(x)))
        y = max(0, min(self._h - 1, int(y)))
        dx, dy = x - self._x, y - self._y
        if dx == 0 and dy == 0:
            return
        if dx:
            self._ui.write(e.EV_REL, e.REL_X, dx)
        if dy:
            self._ui.write(e.EV_REL, e.REL_Y, dy)
        self._ui.syn()
        self._x, self._y = x, y

    def button(self, name: str, pressed: bool) -> None:
        code = _BUTTONS[name]
        self._ui.write(e.EV_KEY, code, 1 if pressed else 0)
        self._ui.syn()

    def click(self, name: str) -> None:
        self.button(name, True)
        self.button(name, False)

    def scroll(self, ticks: int) -> None:
        if not ticks:
            return
        self._ui.write(e.EV_REL, e.REL_WHEEL, int(ticks))
        self._ui.syn()

    def close(self) -> None:
        for name in _BUTTONS:
            try:
                self.button(name, False)
            except OSError:
                pass
        self._ui.close()
