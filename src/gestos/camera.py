"""Captura de video em thread propria, sempre entregando o frame mais recente."""
from __future__ import annotations

import threading
import time

import cv2
import numpy as np


class Camera:
    def __init__(self, device: int | str = 0, width: int = 640, height: int = 480, flip: bool = True):
        self.flip = flip
        self._cap = cv2.VideoCapture(device)
        if not self._cap.isOpened():
            raise RuntimeError(f"nao foi possivel abrir a camera {device!r}")
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self._frame: np.ndarray | None = None
        self._ts: float = 0.0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            ok, frame = self._cap.read()
            if not ok:
                time.sleep(0.01)
                continue
            if self.flip:
                frame = cv2.flip(frame, 1)
            with self._lock:
                self._frame = frame
                self._ts = time.monotonic()

    def read(self) -> tuple[np.ndarray, float] | None:
        """Retorna (frame_bgr, timestamp) ou None se ainda nao ha frame."""
        with self._lock:
            if self._frame is None:
                return None
            return self._frame, self._ts

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=1.0)
        self._cap.release()

    def __enter__(self) -> "Camera":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
