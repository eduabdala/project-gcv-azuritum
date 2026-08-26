"""Testes da logica de gestos e acoes, sem camera nem injecao real de input.

Roda como script (`python tests/test_gestures.py`) para nao exigir pytest no CI.
Sai com codigo 1 se algo falhar.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from gestos.actions import ActionController  # noqa: E402
from gestos.backends.noop import NoopBackend  # noqa: E402
from gestos.filters import OneEuroFilter  # noqa: E402
from gestos.gestures import Gesture, GestureRecognizer, GestureState  # noqa: E402
from gestos.tracker import INDEX_TIP, MIDDLE_TIP, Hand  # noqa: E402

falhas: list[str] = []


def checa(condicao: bool, descricao: str) -> None:
    print(f"{'OK  ' if condicao else 'FALHA'} {descricao}")
    if not condicao:
        falhas.append(descricao)


class BackendEspiao(NoopBackend):
    """Registra as chamadas em vez de injetar input."""

    def __init__(self) -> None:
        self.log: list[tuple] = []

    def move_abs(self, x, y):
        self.log.append(("move", x, y))

    def button(self, n, p):
        self.log.append(("button", n, p))

    def click(self, n):
        self.log.append(("click", n))

    def scroll(self, t):
        self.log.append(("scroll", t))

    def close(self):
        pass


def mao(pinch: int | None = None, dedos=(True, False, False, False), dx: float = 0.0) -> Hand:
    """Mao sintetica com PIPs coerentes: dedo esticado tem a ponta alem do PIP."""
    p = np.zeros((21, 3), dtype=np.float32)
    p[0] = (0.50 + dx, 0.90, 0)   # WRIST
    p[5] = (0.42 + dx, 0.70, 0)   # INDEX_MCP
    p[9] = (0.50 + dx, 0.68, 0)   # MIDDLE_MCP
    p[13] = (0.57 + dx, 0.70, 0)  # RING_MCP
    p[17] = (0.62 + dx, 0.72, 0)  # PINKY_MCP
    p[4] = (0.30 + dx, 0.72, 0)   # THUMB_TIP
    for (tip, pip, mcp, x), up in zip(
        [(8, 6, 5, 0.42), (12, 10, 9, 0.50), (16, 14, 13, 0.57), (20, 18, 17, 0.62)], dedos
    ):
        y = p[mcp][1]
        p[pip] = (x + dx, y - 0.09, 0)
        p[tip] = (x + dx, y - 0.20, 0) if up else (x + dx, y - 0.04, 0)
    if pinch is not None:
        p[4] = p[pinch] + np.array([0.012, 0.012, 0], dtype=np.float32)
    return Hand(points=p, handedness="Right")


BINDINGS = {
    "point": "move",
    "fist": "left_click",
    "pinch_index": "left_drag",
    "pinch_middle": "right_click",
    "two_fingers": "scroll",
    "open_palm": "idle",
}


def test_classificacao() -> None:
    casos = [
        ("point", mao(), Gesture.POINT),
        ("two_fingers", mao(dedos=(True, True, False, False)), Gesture.TWO_FINGERS),
        ("open_palm", mao(dedos=(True, True, True, True)), Gesture.OPEN_PALM),
        ("fist", mao(dedos=(False, False, False, False)), Gesture.FIST),
        # a pinca exige o dedo recolhido: com ele esticado o gesto e point,
        # nao pinca (regra que evita falso positivo sequestrar o movimento)
        ("pinch_index", mao(pinch=INDEX_TIP, dedos=(False, False, False, False)),
         Gesture.PINCH_INDEX),
        ("pinch_middle", mao(pinch=MIDDLE_TIP, dedos=(False, False, False, False)),
         Gesture.PINCH_MIDDLE),
    ]
    for nome, h, esperado in casos:
        # limiares da config real, nao os defaults da classe: com 0.45 o polegar
        # recolhido fica perto do indice e pinch_index vence pinch_middle
        rec = GestureRecognizer(pinch_on=0.18, pinch_off=0.30, debounce_frames=1)
        obtido = rec.update(h).gesture
        checa(obtido == esperado, f"classifica {nome} (obtido={obtido.value})")


def test_palma_degenerada() -> None:
    deg = Hand(points=np.full((21, 3), 0.5, dtype=np.float32), handedness="Right")
    rec = GestureRecognizer(debounce_frames=1)
    checa(not deg.valid, "palma colapsada e invalida")
    checa(rec.update(deg).gesture == Gesture.NONE, "palma degenerada nao gera gesto")


def test_debounce() -> None:
    rec = GestureRecognizer(debounce_frames=3)
    h = mao()
    primeiros = [rec.update(h).gesture for _ in range(2)]
    terceiro = rec.update(h).gesture
    checa(all(g == Gesture.NONE for g in primeiros), "debounce retem gesto antes de N frames")
    checa(terceiro == Gesture.POINT, "debounce libera no N-esimo frame")


def test_histerese_pinca() -> None:
    rec = GestureRecognizer(pinch_on=0.18, pinch_off=0.30, debounce_frames=1)
    base = mao(dedos=(False, False, False, False))
    meio = base.points.copy()
    # ratio entre on e off: nao ativa sozinho, mas mantem se ja ativo
    meio[4] = meio[INDEX_TIP] + np.array([0.24 * base.scale, 0, 0], dtype=np.float32)
    checa(rec.update(Hand(meio, "Right")).gesture != Gesture.PINCH_INDEX,
          "faixa intermediaria nao ativa a pinca")
    rec2 = GestureRecognizer(pinch_on=0.18, pinch_off=0.30, debounce_frames=1)
    rec2.update(mao(pinch=INDEX_TIP, dedos=(False, False, False, False)))
    checa(rec2.update(Hand(meio, "Right")).gesture == Gesture.PINCH_INDEX,
          "pinca ativa se mantem na faixa intermediaria")


def test_cursor_congela_ao_formar_clique() -> None:
    b = BackendEspiao()
    c = ActionController(b, (1920, 1080), BINDINGS, gain=3000.0)
    for i in range(4):
        c.update(GestureState(Gesture.POINT, (0.5 - 0.01 * i, 0.5), Gesture.POINT), 1 / 30)
    antes = (round(c._x), round(c._y))
    for i in range(3):
        c.update(GestureState(Gesture.POINT, (0.44 - 0.02 * i, 0.5), Gesture.PINCH_INDEX), 1 / 30)
    checa(antes == (round(c._x), round(c._y)),
          "cursor congela enquanto o clique se forma")


def test_arrasto_move_apos_confirmar() -> None:
    b = BackendEspiao()
    c = ActionController(b, (1920, 1080), BINDINGS, gain=3000.0)
    for i in range(3):
        c.update(GestureState(Gesture.PINCH_INDEX, (0.5 - 0.02 * i, 0.5), Gesture.PINCH_INDEX),
                 1 / 30)
    checa(("button", "left", True) in b.log, "arrasto pressiona o botao esquerdo")
    checa(any(e[0] == "move" for e in b.log), "arrasto confirmado volta a mover")


def test_clique_unico_e_sem_movimento() -> None:
    b = BackendEspiao()
    c = ActionController(b, (1920, 1080), BINDINGS, gain=3000.0)
    for _ in range(5):
        c.update(GestureState(Gesture.FIST, (0.5, 0.5), Gesture.FIST), 1 / 30)
    checa([e for e in b.log if e[0] == "click"] == [("click", "left")],
          "fist gera exatamente um clique esquerdo")
    checa(not [e for e in b.log if e[0] == "move"], "clique nao vem acompanhado de movimento")


def test_scroll_emite_ticks() -> None:
    b = BackendEspiao()
    c = ActionController(b, (1920, 1080), BINDINGS, scroll_step=0.02)
    for i in range(6):
        c.update(GestureState(Gesture.TWO_FINGERS, (0.5, 0.4 - 0.03 * i), Gesture.TWO_FINGERS),
                 1 / 30)
    ticks = [e for e in b.log if e[0] == "scroll"]
    checa(bool(ticks), "scroll emite ticks")
    checa(all(t[1] > 0 for t in ticks), "mao subindo gera scroll positivo")


def test_libera_botao_quando_mao_sai() -> None:
    b = BackendEspiao()
    c = ActionController(b, (1920, 1080), BINDINGS)
    for _ in range(2):
        c.update(GestureState(Gesture.PINCH_INDEX, (0.5, 0.5), Gesture.PINCH_INDEX), 1 / 30)
    b.log.clear()
    c.update(GestureState(Gesture.NONE, (0.0, 0.0), Gesture.NONE), 1 / 30)
    checa(("button", "left", False) in b.log, "mao fora do quadro solta o botao preso")


def test_cursor_respeita_limites() -> None:
    b = BackendEspiao()
    c = ActionController(b, (1920, 1080), BINDINGS, gain=100000.0, deadzone=0.0)
    rec_state = [(0.5, 0.5), (0.9, 0.9), (0.1, 0.1), (0.99, 0.99)]
    for cursor in rec_state:
        c.update(GestureState(Gesture.POINT, cursor, Gesture.POINT), 1 / 30)
    dentro = 0 <= c._x <= 1919 and 0 <= c._y <= 1079
    checa(dentro, f"cursor fica dentro da tela mesmo com ganho absurdo ({c._x:.0f},{c._y:.0f})")


def test_filtro_suaviza_e_converge() -> None:
    import random

    random.seed(0)
    f = OneEuroFilter(1.2, 0.03)
    saida = [f(0.5 + random.uniform(-0.01, 0.01), 1 / 30) for _ in range(60)]
    amplitude = max(saida[30:]) - min(saida[30:])
    checa(amplitude < 0.012, f"filtro reduz jitter com sinal parado (amplitude={amplitude:.4f})")

    g = OneEuroFilter(1.2, 0.03)
    rampa = [g(i / 60, 1 / 30) for i in range(60)]
    checa(rampa[-1] > rampa[0], "filtro acompanha sinal crescente")


def test_escala_invariante_a_distancia() -> None:
    """O mesmo gesto perto e longe da camera deve dar o mesmo resultado."""
    perto = mao(dedos=(True, False, False, False))
    longe_pts = (perto.points - 0.5) * 0.4 + 0.5  # mao menor, mesma forma
    longe = Hand(points=longe_pts.astype(np.float32), handedness="Right")
    r1 = GestureRecognizer(debounce_frames=1).update(perto).gesture
    r2 = GestureRecognizer(debounce_frames=1).update(longe).gesture
    checa(r1 == r2 == Gesture.POINT, f"gesto invariante a escala (perto={r1.value}, longe={r2.value})")


if __name__ == "__main__":
    for nome, fn in sorted(globals().items()):
        if nome.startswith("test_") and callable(fn):
            print(f"\n--- {nome}")
            fn()
    print(f"\n{'falhas: ' + str(len(falhas)) if falhas else 'todos os testes passaram'}")
    if falhas:
        for f in falhas:
            print("  -", f)
    sys.exit(1 if falhas else 0)
