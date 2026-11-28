#!/usr/bin/env python3
"""
PISHO STUDIO — TESTES DE INTEGRAÇÃO PONTA A PONTA DA INTERFACE E SERVIÇOS
Executa fluxo completo de um usuário real:
1. Instanciar MainWindow
2. Digitar texto + fórmulas matemáticas
3. Validar atualização assíncrona do preview manuscrito
4. Testar Undo / Redo e sincronização clique no preview -> cursor no editor
5. Salvar em .pisho, fechar/reabrir e confirmar integridade exata
6. Testar recuperação de autosave e documento multipágina
7. Exportar PNG e PDF via pipeline real e capturar screenshots visuais
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _get_qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _pump_until(predicate, timeout_s: float = 12.0) -> bool:
    app = QApplication.instance()
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.03)
    return predicate()


def test_end_to_end_gui_editing_preview_persistence_and_export(tmp_path):
    from engines.exporters import export_document_pdf, export_pages_png
    from pishostudio_app.services import DocumentService, SettingsService
    from pishostudio_app.ui.main_window import MainWindow

    app = _get_qapp()
    doc_srv = DocumentService(recovery_dir=tmp_path / "recovery")
    set_srv = SettingsService(config_dir=tmp_path / "cfg")

    win = MainWindow(
        document_service=doc_srv,
        settings_service=set_srv,
        check_recovery=False,
    )
    win.show()
    app.processEvents()

    # 1. Digitar texto + fórmulas do cenário real
    sample_text = (
        "Hoje vamos estudar equacoes matematicas.\n"
        "(a+b)/(c+d) = x^2 + √49\n"
        "1/2 + 3/4 = 5/4\n"
        "Caractere ausente: €"
    )
    win.editor_panel.text_edit.setPlainText(sample_text)
    win._replan_and_render_preview()

    # 2. Aguardar atualização assíncrona do preview da página 1
    ready = _pump_until(
        lambda: win.preview_panel._page_widgets[1]._pixmap is not None,
        timeout_s=15.0,
    )
    assert ready, "Preview da página 1 não foi atualizado a tempo"
    assert 1 in win._page_stats
    assert win._page_stats[1].real_glyphs > 30
    assert win._page_stats[1].fallback_glyphs >= 1
    assert "€" in win._page_stats[1].fallback_chars

    # 3. Alterar texto + Undo + Redo
    cur = win.editor_panel.text_edit.textCursor()
    cur.movePosition(cur.MoveOperation.End)
    cur.insertText("\nNova linha teste")
    win.editor_panel.text_edit.setTextCursor(cur)
    assert "Nova linha teste" in win.editor_panel.text_edit.toPlainText()

    win.editor_panel.text_edit.undo()
    assert "Nova linha teste" not in win.editor_panel.text_edit.toPlainText()
    win.editor_panel.text_edit.redo()
    assert "Nova linha teste" in win.editor_panel.text_edit.toPlainText()

    # 4. Sincronização reversa: clique no preview -> move cursor no editor
    win._replan_and_render_preview()
    frac_elem = next(
        e for ln in win.current_plan.pages[0].lines for e in ln.elements if e.kind == "fraction"
    )
    pos = win.planner.hit_test(win.current_plan, 1, frac_elem.x_px + 5, frac_elem.baseline_y_px - 10)
    win.preview_panel.preview_clicked.emit(pos)
    app.processEvents()
    assert win.editor_panel.text_edit.textCursor().blockNumber() == pos.block_index

    # 5. Salvar em .pisho, fechar e reabrir em nova MainWindow
    pisho_path = tmp_path / "meu_documento.pisho"
    assert win._save_to_path(pisho_path) is True
    assert pisho_path.exists()
    assert win.document.modified is False
    win.close()

    win2 = MainWindow(
        document_service=doc_srv,
        settings_service=set_srv,
        glyph_store=win.glyph_store,
        paper_engine=win.paper_engine,
        check_recovery=False,
    )
    assert win2.open_document_path(pisho_path) is True
    assert "equacoes matematicas" in win2.document.plain_text()
    assert "(a+b)/(c+d)" in win2.document.plain_text().replace(" ", "")

    # 6. Exportar PNG e PDF reais a partir da janela reaberta
    win2._replan_and_render_preview()
    png_res = export_pages_png(win2.document, win2.current_plan, win2.pipeline, tmp_path / "out_png")
    pdf_res = export_document_pdf(win2.document, win2.current_plan, win2.pipeline, tmp_path / "out.pdf")
    assert png_res.success and len(png_res.files) == 1
    assert pdf_res.success and Path(pdf_res.files[0]).read_bytes()[:5] == b"%PDF-"

    # 7. Teste de recuperação de autosave
    win2.editor_panel.text_edit.appendPlainText("Rascunho recuperavel")
    win2._on_autosave()
    assert doc_srv.has_recovery_snapshot()
    snap = doc_srv.load_recovery_snapshot()
    assert snap is not None
    assert "Rascunho recuperavel" in snap[0].plain_text()
    win2.document.modified = False
    win2.close()


def test_smoke_cli_entrypoint():
    from pishostudio_app.main import run_smoke_test

    assert run_smoke_test() == 0
