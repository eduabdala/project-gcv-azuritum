"""Interface de linha de comando."""
from __future__ import annotations

import argparse
import logging
import sys
import urllib.request
from pathlib import Path

from .engine import Config, Engine
from .paths import default_config, default_model
from .tracker import MODEL_URL


def fetch_model(dest: Path | None = None) -> Path:
    dest = dest or default_model()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        logging.info("modelo ja existe em %s", dest)
        return dest
    logging.info("baixando %s", MODEL_URL)
    urllib.request.urlretrieve(MODEL_URL, dest)
    logging.info("salvo em %s", dest)
    return dest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gestos", description="Controle do PC por gestos de mao")
    parser.add_argument(
        "-c", "--config", type=Path, default=None,
        help="arquivo de configuracao (padrao: config do usuario, ou a embutida)",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", help="inicia o controle por gestos")
    run.add_argument("--preview", action="store_true", help="mostra a janela da camera")
    run.add_argument("--dry-run", action="store_true", help="nao injeta input, apenas registra")
    run.add_argument(
        "--preview-scale", type=float, default=0.5, metavar="F",
        help="fator de tamanho da janela de preview (0.1 a 1.0; padrao 0.5). "
             "Nao afeta a resolucao usada na deteccao.",
    )

    sub.add_parser("fetch-model", help="baixa o modelo hand_landmarker")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    if args.command == "fetch-model":
        fetch_model()
        return 0

    config_path = args.config or default_config()
    if not config_path.exists():
        logging.error("config nao encontrada: %s", config_path)
        return 2

    engine = Engine(
        Config.load(config_path),
        preview=getattr(args, "preview", False),
        dry_run=getattr(args, "dry_run", False),
        preview_scale=getattr(args, "preview_scale", 1.0),
    )
    try:
        engine.run()
    except (RuntimeError, FileNotFoundError, PermissionError) as exc:
        logging.error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
