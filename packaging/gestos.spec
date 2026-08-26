# PyInstaller spec para o gestos.
# Gera um executavel unico por plataforma. O modelo hand_landmarker (~7 MB) nao
# vai embutido: e baixado no primeiro uso para o diretorio de dados do usuario.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

raiz = Path(SPECPATH).parent

# O mediapipe carrega .task/.tflite e binarios nativos por caminho relativo ao
# pacote, entao precisa ser coletado explicitamente.
datas = collect_data_files("mediapipe", include_py_files=False)
datas += [(str(raiz / "config" / "default.toml"), "config")]
binaries = collect_dynamic_libs("mediapipe")

a = Analysis(
    [str(raiz / "packaging" / "entry.py")],
    pathex=[str(raiz / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=[
        # importados dinamicamente por create_backend(), invisiveis na analise
        "gestos.backends.uinput_backend",
        "gestos.backends.windows_backend",
        "gestos.backends.noop",
        # mediapipe 1.x: o layout mudou, nao existe mais mediapipe.python
        "mediapipe.tasks.python",
        "mediapipe.tasks.python.vision",
    ],
    excludes=[
        # Pesos mortos seguros de remover. matplotlib NAO entra aqui: o
        # mediapipe 1.x o importa em tasks/python/vision/drawing_utils.py.
        "tkinter", "PyQt5", "PySide2", "IPython", "jupyter", "pandas",
        "notebook", "sphinx",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="gestos",
    console=True,
    onefile=True,
    upx=False,  # UPX corrompe algumas .so do mediapipe
    strip=not sys.platform.startswith("win"),
)
