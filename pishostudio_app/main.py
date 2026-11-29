#!/usr/bin/env python3
"""
PISHO STUDIO — MAIN ENTRY POINT
Ponto de entrada oficial do aplicativo desktop Pisho Studio.

Uso:
    python -m pishostudio_app.main
    python -m pishostudio_app.main --smoke-test
"""

from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
from pathlib import Path

# Garante raiz do projeto no sys.path em desenvolvimento
if not getattr(sys, "frozen", False):
    _ROOT = Path(__file__).resolve().parent.parent
    if str(_ROOT) not in sys.path:
        sys.path.insert(0, str(_ROOT))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from engines.paths import ensure_user_dirs, get_logs_dir, is_frozen, validate_critical_paths
from pishostudio_app.cli import has_cli_command, run_cli
from pishostudio_app.services import configure_logging


def run_smoke_test() -> int:
    """
    Executa verificação ponta a ponta em diretório temporário isolado:
    valida recursos, carrega GlyphStore, planeja documento com matemática,
    renderiza com PaperNaturalizationEngine v2 + FixedInkCompositor e exporta PNG + PDF.
    """
    from engines.exporters import export_document_pdf, export_pages_png
    from engines.page_pipeline import PageRenderPipeline
    from pishostudio_app.domain import Document, ParagraphBlock, TextRun, parse_expression_to_inlines

    ensure_user_dirs()
    validation = validate_critical_paths()
    missing = [k for k, info in validation.items() if not info["exists"]]
    report_path = get_logs_dir() / "smoke_test_result.json"

    if missing:
        payload = {
            "ok": False,
            "frozen": is_frozen(),
            "cwd": os.getcwd(),
            "missing": missing,
            "validation": validation,
        }
        report_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"SMOKE TEST FAILED - missing resources: {missing}", file=sys.stderr)
        return 2

    pipeline = PageRenderPipeline()
    coverage = pipeline.glyph_store.get_coverage_report()
    doc = Document(
        name="SmokeTest",
        blocks=[
            ParagraphBlock(inlines=[TextRun("Hoje vamos estudar equacoes matematicas.")]),
            ParagraphBlock(inlines=parse_expression_to_inlines("(a+b)/(c+d) = x^2 + √49")),
        ],
    )
    plan = pipeline.planner.plan_document(doc)

    with tempfile.TemporaryDirectory(prefix="pisho_smoke_") as tmp:
        tmp_dir = Path(tmp)
        png_res = export_pages_png(doc, plan, pipeline, tmp_dir / "pngs")
        pdf_res = export_document_pdf(doc, plan, pipeline, tmp_dir / "smoke.pdf")
        png_exists = bool(png_res.files and Path(png_res.files[0]).exists())
        pdf_exists = bool(pdf_res.files and Path(pdf_res.files[0]).exists() and Path(pdf_res.files[0]).read_bytes()[:5] == b"%PDF-")
        ok = bool(png_res.success and pdf_res.success and png_exists and pdf_exists)
        payload = {
            "ok": ok,
            "frozen": is_frozen(),
            "cwd": os.getcwd(),
            "unique_chars": coverage.get("unique_chars", 0),
            "total_valid_pngs": coverage.get("total_valid_pngs", 0),
            "pages": pdf_res.pages_exported,
            "real_glyphs": pdf_res.total_real_glyphs,
            "png_ok": png_exists,
            "pdf_ok": pdf_exists,
            "validation": validation,
        }
        report_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        if not ok:
            print("SMOKE TEST FAILED - export error", file=sys.stderr)
            return 3
        print(
            f"SMOKE TEST OK: pages={pdf_res.pages_exported}, "
            f"real_glyphs={pdf_res.total_real_glyphs}, "
            f"png={png_res.files[0]}, pdf={pdf_res.files[0]}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    ensure_user_dirs()
    log_path = configure_logging()
    logger = logging.getLogger("pishostudio")

    if has_cli_command(args):
        return run_cli(args, smoke_test_fn=run_smoke_test)

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication.instance() or QApplication(sys.argv)
    app.setOrganizationName("PishoStudio")
    app.setApplicationName("PishoStudio")
    app.setApplicationDisplayName("Pisho Studio")

    def _excepthook(exc_type, exc_val, exc_tb):
        logger.exception("Exceção não tratada", exc_info=(exc_type, exc_val, exc_tb))
        QMessageBox.critical(
            None,
            "Erro Inesperado — Pisho Studio",
            f"Ocorreu um erro inesperado:\n{exc_val}\n\nDetalhes gravados em:\n{log_path}",
        )

    sys.excepthook = _excepthook

    validation = validate_critical_paths()
    missing = [name for name, info in validation.items() if not info["exists"]]
    if missing:
        details = "\n".join(f"• {name}: {validation[name]['path']}" for name in missing)
        QMessageBox.warning(
            None,
            "Recursos Essenciais Ausentes",
            f"Os seguintes recursos não foram encontrados:\n\n{details}\n\n"
            "Verifique a instalação ou configure a pasta da biblioteca Unicode.",
        )

    from pishostudio_app.ui.main_window import MainWindow

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
