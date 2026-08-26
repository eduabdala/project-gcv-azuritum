"""Entry point do executavel congelado.

Nao use `src/gestos/__main__.py` como script do PyInstaller: executado como
script solto, ele nao tem pacote pai e os imports relativos falham. Aqui o
pacote e importado de forma absoluta.
"""
import multiprocessing
import sys

from gestos.cli import main

if __name__ == "__main__":
    # necessario quando o executavel e onefile e algo abre subprocessos
    multiprocessing.freeze_support()
    sys.exit(main())
