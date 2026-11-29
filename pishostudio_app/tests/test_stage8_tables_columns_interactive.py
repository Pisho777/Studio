#!/usr/bin/env python3
"""
PISHO STUDIO — TESTES DA ETAPA 8:
Tabelas manuscritas (riscos em tinta), colunas modulares, conversor inteligente,
parser matemático aprimorado e preview interativo/digitável com seleção bidirecional.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from engines.page_pipeline import PageRenderPipeline
from engines.paths import get_table_strokes_dir
from pishostudio_app.domain import (
    BlockType,
    ColumnSectionMeta,
    Document,
    FractionNode,
    LogicalPosition,
    ParagraphBlock,
    PowerNode,
    RootNode,
    TableData,
    analyze_selection_for_conversion,
    detect_table_from_text,
    parse_mixed_line_to_inlines,
)
from pishostudio_app.ui.format_dialogs import ColumnsRegionDialog, ConvertExpressionDialog
from pishostudio_app.ui.main_window import MainWindow


def _get_app() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_handwritten_table_strokes_exist_and_have_ink_profile():
    strokes_dir = get_table_strokes_dir()
    assert strokes_dir.exists()
    h_files = sorted(strokes_dir.glob("table_hline_v*.png"))
    v_files = sorted(strokes_dir.glob("table_vline_v*.png"))
    assert len(h_files) >= 4
    assert len(v_files) >= 4
    assert (PROJECT_ROOT / "glyph_library" / "input" / "Organizados" / "U+2502.png").exists()


def test_enhanced_math_parser_handles_primes_prefixes_nested_and_dates():
    cases = [
        ("x' = (10+6)/4", FractionNode),
        ("e)√((9 × 4 - 4)/2) + √((2^2 + 2 + 2 × (-3))^2)", RootNode),
        ("c)x^2/5 + x/5 = 4", FractionNode),
        ("g)(8^2 × 16^-3 × 4^6)/(2^3 × 4 × 16^-1)", FractionNode),
    ]
    for txt, expected_cls in cases:
        nodes = parse_mixed_line_to_inlines(txt)
        assert any(isinstance(n, expected_cls) for n in nodes), f"Falhou em {txt!r}: {nodes}"

    # Datas normais em prosa não podem virar fração
    prose_nodes = parse_mixed_line_to_inlines("Prova em 29/11/2026 sem alteração")
    assert not any(isinstance(n, FractionNode) for n in prose_nodes)


def test_math_converter_and_table_detector():
    sugs_latex = analyze_selection_for_conversion(r"x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a}")
    assert sugs_latex
    assert "(-b ± √(b^2 - 4ac))/(2a)" in sugs_latex[0].expression

    sugs_ambig = analyze_selection_for_conversion("x' = 10 + 6 / 4")
    assert any("(10 + 6)/4" in s.expression for s in sugs_ambig)

    raw_tbl = (
        "Tabela de valores:\n"
        "x\ty\n"
        "-3\t-17\n"
        "-2\t-9\n"
        "-1\t-3\n"
        "0\t1\n"
        "1\t3\n"
    )
    cand = detect_table_from_text(raw_tbl)
    assert cand is not None
    assert cand.title == "Tabela de valores:"
    assert cand.headers == ("x", "y")
    assert len(cand.rows) == 5
    assert cand.rows[0] == ("-3", "-17")


def test_table_and_modular_columns_plan_roundtrip_and_render():
    doc = Document()
    doc.render.paper_model = "caderno_universitario"
    doc.blocks = [
        ParagraphBlock(block_type=BlockType.PARAGRAPH, inlines=parse_mixed_line_to_inlines("Exercício modular")),
        ParagraphBlock(
            block_type=BlockType.COLUMNS_START,
            column_meta=ColumnSectionMeta(columns=2, page_region="full", show_divider=True, auto_balance=False),
        ),
        ParagraphBlock(block_type=BlockType.PARAGRAPH, inlines=parse_mixed_line_to_inlines("y = x^2 - 2x + 2")),
        ParagraphBlock(block_type=BlockType.PARAGRAPH, inlines=parse_mixed_line_to_inlines("x' = (10+6)/4")),
        ParagraphBlock(block_type=BlockType.COLUMN_BREAK),
        ParagraphBlock(
            block_type=BlockType.TABLE,
            table=TableData(
                title="Tabela de valores:",
                rows=[
                    [parse_mixed_line_to_inlines("x"), parse_mixed_line_to_inlines("y")],
                    [parse_mixed_line_to_inlines("-3"), parse_mixed_line_to_inlines("-17")],
                    [parse_mixed_line_to_inlines("1/4"), parse_mixed_line_to_inlines("0")],
                ],
                has_header=True,
            ),
        ),
        ParagraphBlock(block_type=BlockType.COLUMNS_END),
    ]

    # Round-trip JSON (.pisho)
    reloaded = Document.from_json(doc.to_json())
    assert reloaded.blocks[1].block_type == BlockType.COLUMNS_START
    assert reloaded.blocks[5].block_type == BlockType.TABLE
    assert reloaded.blocks[5].table is not None
    assert reloaded.blocks[5].table.title == "Tabela de valores:"

    pipe = PageRenderPipeline()
    plan = pipe.planner.plan_document(reloaded)
    assert plan.total_pages == 1
    p1 = plan.pages[0]
    assert len(p1.tables) == 1
    assert len(p1.rules) == 1
    # Colunas ficam em posições X distintas sem invadir uma à outra
    col0_lines = [ln for ln in p1.lines if ln.column_index == 0 and ln.block_index >= 2 and not ln.is_empty]
    col1_lines = [ln for ln in p1.lines if ln.column_index == 1 and not ln.is_empty]
    assert col0_lines and col1_lines
    assert max(ln.col_right_px for ln in col0_lines) < min(ln.col_left_px for ln in col1_lines)

    # Renderização gera tinta visível para tabela e divisória
    out = pipe.render_page(reloaded, plan, 1, render_scale=0.5)
    arr = np.asarray(out.image)
    tbl = p1.tables[0]
    tx0 = int(round(tbl.x_px * 0.5))
    ty0 = int(round(tbl.y_px * 0.5))
    tw = int(round(tbl.width_px * 0.5))
    th = int(round(tbl.height_px * 0.5))
    crop_blue = arr[max(0, ty0 - 4) : ty0 + th + 4, max(0, tx0 - 4) : tx0 + tw + 4]
    # Verifica presença de tinta azul (#173F73 -> B > R por boa margem)
    blue_dom = (crop_blue[:, :, 2].astype(int) - crop_blue[:, :, 0].astype(int)) > 25
    assert int(np.count_nonzero(blue_dom)) > 150


def test_interactive_preview_typing_selection_table_and_columns_ui(tmp_path):
    _get_app()
    win = MainWindow(check_recovery=False, check_updates_on_startup=False)

    # 1. Digitação direta quando o foco simula o Preview Manuscrito
    ev = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_A, Qt.KeyboardModifier.NoModifier, "x")
    win.preview_panel.preview_key_pressed.emit(ev)
    assert "x" in win.editor_panel.text_edit.toPlainText()

    # 2. Formatação de seleção como Tabela via EditorPanel -> Document -> Preview
    sample_tbl = "Tabela de valores:\nx\ty\n-3\t-17\n-2\t-9"
    win.editor_panel.text_edit.setPlainText(sample_tbl)
    win.editor_panel.text_edit.selectAll()
    win._format_selection_as_table()
    win.editor_panel.sync_to_document()
    assert any(b.block_type == BlockType.TABLE for b in win.document.blocks)

    # 3. Seleção reversa Preview <-> Editor e caixas de seleção
    plan = win.planner.plan_document(win.document)
    win.preview_panel.set_plan(plan, win.planner)
    a_pos = LogicalPosition(0, 0, 0)
    f_pos = LogicalPosition(0, 0, 4)
    win.preview_panel.sync_cursor_and_selection(a_pos, f_pos, auto_scroll=True)
    win.preview_panel.preview_selection_changed.emit(a_pos, f_pos)

    # 4. Diálogos de conversão e colunas funcionam sem erro
    conv_dlg = ConvertExpressionDialog("x' = 10 + 6 / 4", composer=win.composer, parent=win)
    assert conv_dlg.sugg_list.count() >= 1
    conv_dlg._on_accept()
    assert conv_dlg.result_expression()

    col_dlg = ColumnsRegionDialog(ColumnSectionMeta(columns=3, page_region="left_two_thirds"), parent=win)
    res_meta = col_dlg.result_meta()
    assert res_meta.columns == 3
    assert res_meta.page_region == "left_two_thirds"

    win.document.modified = False
    win.close()
