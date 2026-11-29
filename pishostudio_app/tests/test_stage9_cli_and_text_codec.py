#!/usr/bin/env python3
"""
PISHO STUDIO — TESTES DA ETAPA 9:
Codec unificado (.txt -> AST completa com tabelas/colunas/matemática/LaTeX),
CLI headless (--build, --export-pdf, --export-png, --validate, --list-glyphs)
e fluxo de validação para o Hermes.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pishostudio_app.domain import (
    BlockType,
    Document,
    FractionNode,
    RootNode,
    create_document_from_text,
)
from pishostudio_app.services import DocumentService


def test_unified_txt_importer_parses_math_latex_tables_and_columns(tmp_path):
    txt = (
        "1. Lista Hermes\n"
        r"a) x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a}" + "\n"
        "=== COLUNAS (cols=2 | divisoria=sim) ===\n"
        "x' = (10+6)/4\n"
        "--- PRÓXIMA COLUNA ---\n"
        "Tabela de valores:\n"
        "x\ty\n"
        "-3\t-17\n"
        "1/4\t0\n"
        "=== FIM COLUNAS ===\n"
    )
    txt_file = tmp_path / "hermes_lista.txt"
    txt_file.write_text(txt, encoding="utf-8")

    doc = DocumentService(recovery_dir=tmp_path / "rec").load_document(txt_file)
    kinds = [b.block_type for b in doc.blocks]
    assert BlockType.COLUMNS_START in kinds
    assert BlockType.COLUMN_BREAK in kinds
    assert BlockType.COLUMNS_END in kinds
    assert BlockType.TABLE in kinds

    # LaTeX da linha 1 virou Fração com Raiz dentro
    assert any(isinstance(n, FractionNode) for n in doc.blocks[1].inlines)
    # Tabela detectada automaticamente com título e fração na célula (1/4)
    tbl_blk = next(b for b in doc.blocks if b.block_type == BlockType.TABLE)
    assert tbl_blk.table is not None
    assert tbl_blk.table.title == "Tabela de valores:"
    assert any(isinstance(n, FractionNode) for n in tbl_blk.table.rows[2][0])


def test_cli_build_validate_export_and_batch_glob(tmp_path):
    src_a = tmp_path / "lista_a.txt"
    src_b = tmp_path / "lista_b.txt"
    src_a.write_text(
        "Lista A\n"
        "x = 1/2 + √49\n"
        "=== TABELA: Valores ===\n"
        "x\ty\n"
        "1\t2\n"
        "=== FIM TABELA ===\n",
        encoding="utf-8",
    )
    src_b.write_text("Lista B\nA ≈ B\n", encoding="utf-8")  # ≈ é fallback TTF proposital

    out_pisho = tmp_path / "lista_a.pisho"
    out_pdf = tmp_path / "lista_a.pdf"
    res = subprocess.run(
        [
            sys.executable,
            "-m",
            "pishostudio_app.main",
            "--build",
            str(src_a),
            "-o",
            str(out_pisho),
            "--paper",
            "caderno_universitario",
            "--pdf",
            str(out_pdf),
            "--json",
        ],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr + res.stdout
    data = json.loads(res.stdout)
    assert data["results"][0]["ok"] is True
    assert out_pisho.exists()
    assert out_pdf.exists() and out_pdf.read_bytes()[:5] == b"%PDF-"

    reloaded = Document.from_json(out_pisho.read_text(encoding="utf-8"))
    assert reloaded.render.paper_model == "caderno_universitario"
    assert any(b.block_type == BlockType.TABLE for b in reloaded.blocks)

    # --export-png com --dpi customizado em saída .png única
    out_png = tmp_path / "pagina.png"
    res_png = subprocess.run(
        [
            sys.executable,
            "-m",
            "pishostudio_app.main",
            "--export-png",
            str(out_pisho),
            "-o",
            str(out_png),
            "--dpi",
            "150",
            "--json",
        ],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
    )
    assert res_png.returncode == 0, res_png.stderr + res_png.stdout
    assert out_png.exists()
    with Image.open(out_png) as im:
        assert im.width < 1500  # metade aproximada de 2362 px (150 vs 300 DPI)

    # --validate --strict detecta fallback '≈' em lista_b e retorna exit code != 0
    res_val = subprocess.run(
        [
            sys.executable,
            "scripts/hermes_validate.py",
            str(src_b),
            "--strict",
            "--json",
        ],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
    )
    assert res_val.returncode == 1
    vdata = json.loads(res_val.stdout)
    assert "≈" in vdata["results"][0]["missing_chars"]
    assert "1" in vdata["results"][0]["missing_by_page"]

    # --build em lote via glob (*.txt)
    batch_dir = tmp_path / "batch_out"
    res_batch = subprocess.run(
        [
            sys.executable,
            "-m",
            "pishostudio_app.main",
            "--build",
            str(tmp_path / "*.txt"),
            "-o",
            str(batch_dir),
            "--json",
        ],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
    )
    assert res_batch.returncode == 0, res_batch.stderr + res_batch.stdout
    assert (batch_dir / "lista_a.pisho").exists()
    assert (batch_dir / "lista_b.pisho").exists()
