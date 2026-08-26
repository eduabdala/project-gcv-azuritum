"""Deteccao de landmarks da mao via MediaPipe Tasks (HandLandmarker)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np

from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)

# indices dos landmarks usados pelo reconhecedor de gestos
WRIST = 0
THUMB_TIP = 4
INDEX_MCP = 5
INDEX_PIP = 6
INDEX_TIP = 8
MIDDLE_MCP = 9
MIDDLE_PIP = 10
MIDDLE_TIP = 12
RING_MCP = 13
RING_PIP = 14
RING_TIP = 16
PINKY_MCP = 17
PINKY_PIP = 18
PINKY_TIP = 20

# (ponta, articulacao PIP) de cada dedo, sem o polegar (que tem geometria propria)
FINGERS = {
    "index": (INDEX_TIP, INDEX_PIP),
    "middle": (MIDDLE_TIP, MIDDLE_PIP),
    "ring": (RING_TIP, RING_PIP),
    "pinky": (PINKY_TIP, PINKY_PIP),
}


@dataclass(frozen=True)
class Hand:
    """Landmarks normalizados (x, y, z) no espaco da imagem, shape (21, 3)."""

    points: np.ndarray
    handedness: str

    def __getitem__(self, idx: int) -> np.ndarray:
        return self.points[idx]

    @property
    def scale(self) -> float:
        """Tamanho de referencia da mao, usado para normalizar distancias.

        Toma a maior entre varias medidas da palma em vez de uma so: com um
        unico par de pontos a escala colapsa quando a mao aparece de perfil,
        e as razoes normalizadas explodem.
        """
        p = self.points[:, :2]
        candidatos = (
            np.linalg.norm(p[MIDDLE_MCP] - p[WRIST]),
            np.linalg.norm(p[INDEX_MCP] - p[WRIST]),
            np.linalg.norm(p[PINKY_MCP] - p[WRIST]),
            np.linalg.norm(p[INDEX_MCP] - p[PINKY_MCP]),
        )
        return max(float(max(candidatos)), 1e-3)

    @property
    def valid(self) -> bool:
        """False quando a palma e degenerada demais para normalizar distancias."""
        return self.scale > 5e-3


class HandTracker:
    def __init__(
        self,
        model_path: str | Path,
        max_hands: int = 1,
        min_detection_confidence: float = 0.5,
        min_tracking_confidence: float = 0.5,
    ):
        model_path = Path(model_path)
        if not model_path.exists():
            raise FileNotFoundError(
                f"modelo nao encontrado em {model_path}. Baixe com:\n  gestos fetch-model"
            )
        options = vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=max_hands,
            min_hand_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self._landmarker = vision.HandLandmarker.create_from_options(options)

    def detect(self, frame_bgr: np.ndarray, timestamp_ms: int) -> list[Hand]:
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        hands: list[Hand] = []
        for i, landmarks in enumerate(result.hand_landmarks):
            points = np.array([[p.x, p.y, p.z] for p in landmarks], dtype=np.float32)
            label = result.handedness[i][0].category_name if result.handedness else "Unknown"
            hands.append(Hand(points=points, handedness=label))
        return hands

    def close(self) -> None:
        self._landmarker.close()

    def __enter__(self) -> "HandTracker":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
