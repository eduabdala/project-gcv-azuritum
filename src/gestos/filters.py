"""Suavizacao de sinal. One Euro Filter: baixa latencia com pouco jitter."""
from __future__ import annotations

import math


class _LowPass:
    def __init__(self) -> None:
        self._y: float | None = None

    def __call__(self, x: float, alpha: float) -> float:
        self._y = x if self._y is None else alpha * x + (1.0 - alpha) * self._y
        return self._y

    @property
    def last(self) -> float | None:
        return self._y


class OneEuroFilter:
    """Filtro adaptativo: suaviza muito quando parado, pouco quando rapido."""

    def __init__(self, freq_min: float = 1.0, beta: float = 0.007, d_cutoff: float = 1.0):
        self.freq_min = freq_min
        self.beta = beta
        self.d_cutoff = d_cutoff
        self._x = _LowPass()
        self._dx = _LowPass()
        self._prev: float | None = None

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def __call__(self, x: float, dt: float) -> float:
        if dt <= 0:
            dt = 1e-3
        raw_dx = 0.0 if self._prev is None else (x - self._prev) / dt
        self._prev = x
        dx = self._dx(raw_dx, self._alpha(self.d_cutoff, dt))
        cutoff = self.freq_min + self.beta * abs(dx)
        return self._x(x, self._alpha(cutoff, dt))

    def reset(self) -> None:
        self._x = _LowPass()
        self._dx = _LowPass()
        self._prev = None


class Vec2Filter:
    """OneEuroFilter aplicado a um ponto 2D."""

    def __init__(self, freq_min: float, beta: float):
        self.fx = OneEuroFilter(freq_min, beta)
        self.fy = OneEuroFilter(freq_min, beta)

    def __call__(self, x: float, y: float, dt: float) -> tuple[float, float]:
        return self.fx(x, dt), self.fy(y, dt)

    def reset(self) -> None:
        self.fx.reset()
        self.fy.reset()
