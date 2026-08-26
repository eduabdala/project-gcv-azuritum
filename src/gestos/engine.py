"""Loop principal: camera -> landmarks -> gesto -> acao."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2

from .actions import ActionController, detect_screen_size
from .backends import create_backend
from .camera import Camera
from .gestures import Gesture, GestureRecognizer
from .paths import default_model, resource_dir
from .tracker import HandTracker

log = logging.getLogger(__name__)


@dataclass
class Config:
    camera: dict[str, Any] = field(default_factory=dict)
    tracker: dict[str, Any] = field(default_factory=dict)
    pointer: dict[str, Any] = field(default_factory=dict)
    gestures: dict[str, Any] = field(default_factory=dict)
    bindings: dict[str, str] = field(default_factory=dict)
    backend: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        import tomllib

        with open(path, "rb") as fh:
            data = tomllib.load(fh)
        known = {f for f in cls.__dataclass_fields__}
        cfg = cls(**{k: v for k, v in data.items() if k in known})

        # model_path relativo na config e resolvido contra a raiz de recursos,
        # nao contra o diretorio de trabalho: um executavel pode ser iniciado
        # de qualquer lugar. Se nao existir ali, cai para o dir do usuario.
        raw = cfg.tracker.get("model_path")
        if raw and not Path(raw).is_absolute():
            candidato = resource_dir() / raw
            cfg.tracker["model_path"] = str(candidato if candidato.exists() else default_model())
        return cfg


class Engine:
    def __init__(
        self,
        config: Config,
        preview: bool = False,
        dry_run: bool = False,
        preview_scale: float = 1.0,
    ):
        self.config = config
        self.preview = preview
        self.dry_run = dry_run
        # apenas visual: nao altera a resolucao usada na deteccao
        self.preview_scale = max(0.1, min(1.0, preview_scale))
        self._running = False

    def run(self) -> None:
        cfg = self.config
        screen = detect_screen_size()
        kind = "noop" if self.dry_run else cfg.backend.get("kind", "uinput")
        backend = create_backend(kind, *screen)

        controller = ActionController(
            backend=backend,
            screen=screen,
            bindings=cfg.bindings,
            **cfg.pointer,
        )
        recognizer = GestureRecognizer(**cfg.gestures)

        self._running = True
        try:
            with Camera(**cfg.camera) as camera, HandTracker(**cfg.tracker) as tracker:
                log.info("rodando (tela %dx%d, backend %s). Ctrl+C para sair.", *screen, kind)
                self._loop(camera, tracker, recognizer, controller)
        except KeyboardInterrupt:
            log.info("encerrando")
        finally:
            self._running = False
            controller.close()
            if self.preview:
                cv2.destroyAllWindows()

    def _loop(
        self,
        camera: Camera,
        tracker: HandTracker,
        recognizer: GestureRecognizer,
        controller: ActionController,
    ) -> None:
        last_ts = 0.0
        last_frame_ts = -1.0
        while self._running:
            captured = camera.read()
            if captured is None or captured[1] == last_frame_ts:
                time.sleep(0.002)
                continue
            frame, frame_ts = captured
            last_frame_ts = frame_ts

            hands = tracker.detect(frame, int(frame_ts * 1000))
            state = recognizer.update(hands[0] if hands else None)

            dt = frame_ts - last_ts if last_ts else 1 / 30
            last_ts = frame_ts
            controller.update(state, dt)

            if self.preview and not self._draw(frame, state, hands):
                break

    def _draw(self, frame, state, hands) -> bool:
        # Reduz antes de desenhar: os landmarks vem normalizados (0..1), entao a
        # anotacao fica proporcional a janela e o texto continua legivel.
        if self.preview_scale != 1.0:
            frame = cv2.resize(
                frame, None,
                fx=self.preview_scale, fy=self.preview_scale,
                interpolation=cv2.INTER_AREA,
            )
        h, w = frame.shape[:2]
        radius = max(1, round(3 * self.preview_scale))
        for hand in hands:
            for x, y, _ in hand.points:
                cv2.circle(frame, (int(x * w), int(y * h)), radius, (0, 255, 120), -1)
        color = (60, 60, 220) if state.gesture == Gesture.NONE else (0, 220, 255)
        font_scale = max(0.35, 0.8 * self.preview_scale)
        cv2.putText(
            frame, state.gesture.value, (8, round(28 * max(0.5, self.preview_scale))),
            cv2.FONT_HERSHEY_SIMPLEX, font_scale, color,
            max(1, round(2 * self.preview_scale)), cv2.LINE_AA,
        )
        cv2.imshow("gestos", frame)
        return cv2.waitKey(1) & 0xFF not in (27, ord("q"))

