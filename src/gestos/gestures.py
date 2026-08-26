"""Reconhecimento de gestos a partir dos landmarks da mao.

As distancias sao normalizadas pelo tamanho da mao (Hand.scale), o que torna
o reconhecimento invariante a distancia da pessoa em relacao a camera.
A pinca usa histerese (pinch_on/pinch_off) para nao oscilar no limiar, e a
saida final passa por um debounce de N frames.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np

from .tracker import (
    FINGERS,
    INDEX_TIP,
    MIDDLE_TIP,
    THUMB_TIP,
    WRIST,
    Hand,
)


class Gesture(str, Enum):
    NONE = "none"
    POINT = "point"
    PINCH_INDEX = "pinch_index"
    PINCH_MIDDLE = "pinch_middle"
    TWO_FINGERS = "two_fingers"
    OPEN_PALM = "open_palm"
    FIST = "fist"


@dataclass
class GestureState:
    gesture: Gesture
    """Gesto estavel, ja confirmado pelo debounce."""

    cursor: tuple[float, float]
    """Ponto de controle do cursor, normalizado (0..1)."""

    pending: Gesture = Gesture.NONE
    """Gesto do frame atual, ainda sem confirmacao do debounce.

    Permite reagir a um gesto em formacao antes dele valer: e o que deixa o
    cursor congelar assim que a pinca comeca, evitando desviar do alvo.
    """


def _dist(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a[:2] - b[:2]))


def _extended(hand: Hand, finger: str, margin: float = 1.08) -> bool:
    """Dedo esticado: ponta mais longe do punho que o PIP do proprio dedo.

    Comparar com o PIP (nao com o MCP de outro dedo) mantem o teste valido em
    qualquer orientacao da mao, incluindo dedos apontando para baixo.
    """
    tip, pip = FINGERS[finger]
    return _dist(hand[tip], hand[WRIST]) > _dist(hand[pip], hand[WRIST]) * margin


class GestureRecognizer:
    def __init__(
        self,
        pinch_on: float = 0.45,
        pinch_off: float = 0.60,
        debounce_frames: int = 3,
    ):
        self.pinch_on = pinch_on
        self.pinch_off = pinch_off
        self.debounce_frames = debounce_frames
        self._pinch_index = False
        self._pinch_middle = False
        self._candidate = Gesture.NONE
        self._streak = 0
        self._stable = Gesture.NONE

    def _pinch(self, hand: Hand, tip: int, active: bool) -> bool:
        ratio = _dist(hand[THUMB_TIP], hand[tip]) / hand.scale
        threshold = self.pinch_off if active else self.pinch_on
        return ratio < threshold

    def _classify(self, hand: Hand) -> Gesture:
        index_up = _extended(hand, "index")
        middle_up = _extended(hand, "middle")
        ring_up = _extended(hand, "ring")
        pinky_up = _extended(hand, "pinky")

        # A pinca exige o dedo recolhido em direcao ao polegar. Sem essa condicao
        # um falso positivo de distancia sequestraria point/two_fingers, que sao
        # os gestos de uso continuo.
        self._pinch_index = self._pinch(hand, INDEX_TIP, self._pinch_index) and not index_up
        self._pinch_middle = self._pinch(hand, MIDDLE_TIP, self._pinch_middle) and not middle_up

        if self._pinch_index:
            return Gesture.PINCH_INDEX
        if self._pinch_middle:
            return Gesture.PINCH_MIDDLE

        if index_up and middle_up and not ring_up and not pinky_up:
            return Gesture.TWO_FINGERS
        if index_up and not middle_up:
            return Gesture.POINT
        if index_up and middle_up and ring_up and pinky_up:
            return Gesture.OPEN_PALM
        if not any((index_up, middle_up, ring_up, pinky_up)):
            return Gesture.FIST
        return Gesture.NONE

    def update(self, hand: Hand | None) -> GestureState:
        if hand is None or not hand.valid:
            self._reset()
            return GestureState(Gesture.NONE, (0.0, 0.0), Gesture.NONE)

        raw = self._classify(hand)
        if raw == self._candidate:
            self._streak += 1
        else:
            self._candidate = raw
            self._streak = 1
        if self._streak >= self.debounce_frames:
            self._stable = raw

        # cursor ancorado na ponta do indicador
        tip = hand[INDEX_TIP]
        return GestureState(self._stable, (float(tip[0]), float(tip[1])), raw)

    def _reset(self) -> None:
        self._pinch_index = False
        self._pinch_middle = False
        self._candidate = Gesture.NONE
        self._streak = 0
        self._stable = Gesture.NONE
