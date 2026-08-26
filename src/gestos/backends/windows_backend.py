"""Injecao de input no Windows via SendInput (user32), sem dependencias extras.

Diferente do backend uinput, aqui o movimento e absoluto: o SendInput aceita
coordenadas normalizadas de 0..65535, o que evita acumular erro de
arredondamento a cada delta.

Cobre multi-monitor: as coordenadas sao normalizadas sobre o desktop virtual
(flag VIRTUALDESK), que pode comecar em valores negativos quando ha um monitor
a esquerda do primario. O resto do programa trabalha num espaco 0..W/0..H e
este backend traduz para a origem real do desktop.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

_user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_WHEEL = 0x0800
WHEEL_DELTA = 120

SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

# (down, up) por botao
_BUTTONS = {
    "left": (0x0002, 0x0004),
    "right": (0x0008, 0x0010),
    "middle": (0x0020, 0x0040),
}


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]


class _INPUT(ctypes.Structure):
    class _VALUE(ctypes.Union):
        _fields_ = [("mi", _MOUSEINPUT)]

    _anonymous_ = ("value",)
    _fields_ = [("type", wintypes.DWORD), ("value", _VALUE)]


_user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int)
_user32.SendInput.restype = wintypes.UINT
_user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
_user32.GetSystemMetrics.restype = ctypes.c_int


def enable_dpi_awareness() -> None:
    """Sem isso o Windows reporta a resolucao escalada e o cursor fica deslocado."""
    try:  # Windows 10 1703+
        ctypes.WinDLL("user32").SetProcessDpiAwarenessContext(-4)  # PER_MONITOR_AWARE_V2
        return
    except (AttributeError, OSError):
        pass
    try:  # Windows 8.1+
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
        return
    except (AttributeError, OSError):
        pass
    try:
        _user32.SetProcessDPIAware()
    except (AttributeError, OSError):
        pass


def virtual_desktop() -> tuple[int, int, int, int]:
    """(left, top, width, height) do desktop virtual, somando todos os monitores."""
    enable_dpi_awareness()
    return (
        _user32.GetSystemMetrics(SM_XVIRTUALSCREEN),
        _user32.GetSystemMetrics(SM_YVIRTUALSCREEN),
        _user32.GetSystemMetrics(SM_CXVIRTUALSCREEN),
        _user32.GetSystemMetrics(SM_CYVIRTUALSCREEN),
    )


def screen_size() -> tuple[int, int]:
    _, _, width, height = virtual_desktop()
    return width, height


class WindowsBackend:
    def __init__(self, width: int, height: int):
        left, top, vw, vh = virtual_desktop()
        self._left, self._top = left, top
        # o espaco logico segue o desktop virtual; width/height entram apenas
        # como fallback caso a consulta ao sistema falhe
        self._w = max(2, vw or width)
        self._h = max(2, vh or height)
        self._pressed: set[str] = set()

    def _send(self, flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> None:
        event = _INPUT(
            type=INPUT_MOUSE,
            mi=_MOUSEINPUT(
                dx=dx, dy=dy,
                mouseData=data & 0xFFFFFFFF,  # DWORD, aceita negativo mascarado
                dwFlags=flags, time=0, dwExtraInfo=None,
            ),
        )
        if not _user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(_INPUT)):
            raise OSError(f"SendInput falhou: {ctypes.get_last_error()}")

    def move_abs(self, x: int, y: int) -> None:
        x = max(0, min(self._w - 1, int(x)))
        y = max(0, min(self._h - 1, int(y)))
        # 0..W no espaco logico corresponde a 0..65535 sobre o desktop virtual;
        # a origem real (self._left/_top) ja esta embutida nessa escala.
        self._send(
            MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
            dx=round(x * 65535 / (self._w - 1)),
            dy=round(y * 65535 / (self._h - 1)),
        )

    def button(self, name: str, pressed: bool) -> None:
        down, up = _BUTTONS[name]
        self._send(down if pressed else up)
        if pressed:
            self._pressed.add(name)
        else:
            self._pressed.discard(name)

    def click(self, name: str) -> None:
        self.button(name, True)
        self.button(name, False)

    def scroll(self, ticks: int) -> None:
        if ticks:
            self._send(MOUSEEVENTF_WHEEL, data=int(ticks) * WHEEL_DELTA)

    def close(self) -> None:
        for name in list(self._pressed):
            try:
                self.button(name, False)
            except OSError:
                pass

    def to_desktop(self, x: int, y: int) -> tuple[int, int]:
        """Coordenada logica -> coordenada real do desktop (util para testes)."""
        return x + self._left, y + self._top
