from __future__ import annotations

import logging
import sys

from .base import InputBackend
from .noop import NoopBackend

log = logging.getLogger(__name__)


def default_kind() -> str:
    """Backend nativo da plataforma atual."""
    if sys.platform == "win32":
        return "windows"
    if sys.platform.startswith("linux"):
        return "uinput"
    return "noop"


def create_backend(kind: str, width: int, height: int) -> InputBackend:
    # "auto" resolve pela plataforma; um kind nativo de outro SO tambem cai aqui,
    # para a config default (uinput) continuar funcionando no Windows.
    if kind in ("auto", "uinput", "windows") and kind != default_kind():
        resolved = default_kind()
        if kind != "auto":
            log.info("backend %r nao se aplica a %s, usando %r", kind, sys.platform, resolved)
        kind = resolved

    if kind == "noop":
        return NoopBackend()

    if kind == "windows":
        from .windows_backend import WindowsBackend

        return WindowsBackend(width, height)

    if kind == "uinput":
        try:
            from .uinput_backend import UinputBackend
        except ImportError:
            log.warning("evdev indisponivel, usando backend noop")
            return NoopBackend()
        return UinputBackend(width, height)

    raise ValueError(f"backend desconhecido: {kind}")


__all__ = ["InputBackend", "NoopBackend", "create_backend", "default_kind"]
