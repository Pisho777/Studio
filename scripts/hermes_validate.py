#!/usr/bin/env python3
"""
PISHO STUDIO — HELPER DE VALIDAÇÃO PARA HERMES / AUTOMAÇÃO
Valida um ou mais arquivos `.pisho` ou `.txt` quanto a páginas, tabelas, colunas e glifos.

Uso:
    python scripts/hermes_validate.py arquivo.pisho
    python scripts/hermes_validate.py listas/*.txt --paper caderno_universitario --strict --json
"""

from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pishostudio_app.cli import run_cli


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if not raw or raw[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    return run_cli(["--validate", *raw])


if __name__ == "__main__":
    sys.exit(main())
