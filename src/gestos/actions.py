"""Traduz gestos estaveis em acoes de mouse no backend.

O ponteiro e controlado por deslocamento relativo (delta da mao * gain), nao
por mapeamento absoluto camera->tela. Isso evita que uma area pequena da
imagem tenha que cobrir a tela inteira, o que amplificaria o jitter.
"""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
import sys

from .backends import InputBackend
from .filters import Vec2Filter
from .gestures import Gesture, GestureState

log = logging.getLogger(__name__)

DEFAULT_SCREEN = (1920, 1080)

# Acoes que exigem o cursor parado no momento em que disparam.
_CLICK_ACTIONS = frozenset({"left_click", "right_click", "middle_click", "left_drag"})


def detect_screen_size() -> tuple[int, int]:
    """Resolucao via GetSystemMetrics (Windows), xrandr (X11) ou wlr-randr (Wayland)."""
    if sys.platform == "win32":
        from .backends.windows_backend import screen_size

        return screen_size()

    probes = (
        (["xrandr", "--current"], r"current\s+(\d+)\s*x\s*(\d+)"),
        (["wlr-randr"], r"(\d+)x(\d+)\s+px"),
    )
    for cmd, pattern in probes:
        if not shutil.which(cmd[0]):
            continue
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=2).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        match = re.search(pattern, out)
        if match:
            return int(match.group(1)), int(match.group(2))
    log.warning("resolucao nao detectada, usando %dx%d", *DEFAULT_SCREEN)
    return DEFAULT_SCREEN


class ActionController:
    def __init__(
        self,
        backend: InputBackend,
        screen: tuple[int, int],
        bindings: dict[str, str],
        gain: float = 1800.0,
        freq_min: float = 1.2,
        beta: float = 0.03,
        deadzone: float = 0.002,
        scroll_step: float = 0.02,
    ):
        self.backend = backend
        self.screen_w, self.screen_h = screen
        self.bindings = bindings
        self.gain = gain
        self.deadzone = deadzone
        self.scroll_step = scroll_step
        self._filter = Vec2Filter(freq_min, beta)
        self._prev: tuple[float, float] | None = None
        self._x = self.screen_w / 2.0
        self._y = self.screen_h / 2.0
        self._dragging = False
        self._scroll_anchor: float | None = None
        self._last_gesture = Gesture.NONE

    def _action_for(self, gesture: Gesture) -> str:
        return self.bindings.get(gesture.value, "idle")

    def _track(self, cursor: tuple[float, float], dt: float, move: bool) -> None:
        x, y = self._filter(cursor[0], cursor[1], dt)
        if self._prev is None:
            self._prev = (x, y)
            return
        dx, dy = x - self._prev[0], y - self._prev[1]
        self._prev = (x, y)
        if not move or (abs(dx) < self.deadzone and abs(dy) < self.deadzone):
            return
        self._x = max(0.0, min(self.screen_w - 1.0, self._x + dx * self.gain))
        self._y = max(0.0, min(self.screen_h - 1.0, self._y + dy * self.gain))
        self.backend.move_abs(round(self._x), round(self._y))

    def _set_drag(self, active: bool) -> None:
        if active != self._dragging:
            self.backend.button("left", active)
            self._dragging = active

    def update(self, state: GestureState, dt: float) -> None:
        gesture = state.gesture
        action = self._action_for(gesture)
        changed = gesture != self._last_gesture

        if gesture == Gesture.NONE and state.pending == Gesture.NONE:
            self._release_all()
            self._last_gesture = gesture
            return

        # Congela o cursor enquanto um gesto de clique/arrasto esta se formando,
        # isto e, antes do debounce confirma-lo. Os dedos se deslocam para fazer
        # a pinca e a ponta do indicador e a ancora do cursor, o que faria o
        # clique cair ao lado do alvo. Depois de confirmado, o arrasto volta a
        # mover normalmente.
        forming = self._action_for(state.pending) in _CLICK_ACTIONS
        freeze = forming and state.pending != gesture
        self._track(state.cursor, dt, move=not freeze and action in ("move", "left_drag"))

        if action != "scroll":
            self._scroll_anchor = None
        self._set_drag(action == "left_drag")

        if action == "scroll":
            self._handle_scroll(state.cursor[1])
        elif changed and action.endswith("_click"):
            self.backend.click(action.removesuffix("_click"))

        self._last_gesture = gesture

    def _handle_scroll(self, y: float) -> None:
        if self._scroll_anchor is None:
            self._scroll_anchor = y
            return
        delta = self._scroll_anchor - y
        ticks = int(delta / self.scroll_step)
        if ticks:
            self.backend.scroll(ticks)
            self._scroll_anchor -= ticks * self.scroll_step

    def _release_all(self) -> None:
        self._set_drag(False)
        self._scroll_anchor = None
        self._prev = None
        self._filter.reset()

    def close(self) -> None:
        self._release_all()
        self.backend.close()
