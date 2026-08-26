"""Resolucao de caminhos de recursos e dados do usuario.

Um executavel congelado (PyInstaller) roda a partir de qualquer diretorio, e os
recursos ficam numa pasta temporaria (`sys._MEIPASS`). Caminhos relativos ao
diretorio de trabalho, que funcionam durante o desenvolvimento, quebram nesse
cenario. Este modulo centraliza a diferenca.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "gestos"


def is_frozen() -> bool:
    """True quando rodando dentro de um executavel PyInstaller."""
    return getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS")


def resource_dir() -> Path:
    """Raiz dos arquivos somente-leitura embutidos (config padrao, etc)."""
    if is_frozen():
        return Path(sys._MEIPASS)  # noqa: SLF001
    # src/gestos/paths.py -> raiz do repositorio
    return Path(__file__).resolve().parent.parent.parent


def user_data_dir() -> Path:
    """Diretorio gravavel por usuario, para config editavel e modelo baixado."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / APP_NAME


def default_config() -> Path:
    """Config a usar quando nenhuma e passada com -c.

    Prioridade: copia do usuario (editavel) > config embutida/do repositorio.
    """
    usuario = user_data_dir() / "config.toml"
    if usuario.exists():
        return usuario
    return resource_dir() / "config" / "default.toml"


def default_model() -> Path:
    """Caminho do modelo hand_landmarker.

    No executavel o modelo vive no diretorio do usuario, porque `sys._MEIPASS` e
    temporario e o download precisa persistir entre execucoes.
    """
    if is_frozen():
        return user_data_dir() / "hand_landmarker.task"
    return resource_dir() / "models" / "hand_landmarker.task"
