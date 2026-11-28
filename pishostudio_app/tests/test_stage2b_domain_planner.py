#!/usr/bin/env python3
"""
PISHO STUDIO — TESTES REAIS DA ETAPA 2B
Operações de documento, parser AST matemático, DocumentPlanner determinístico e hit-testing.
Usa GlyphStore real sem mocks e garante zero dependência de PySide6.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def test_stage2b_modules_have_zero_qt_dependency():
    code = (
        f"import sys; sys.path.insert(0, {str(PROJECT_ROOT)!r}); "
        "import pishostudio_app.domain, pishostudio_app.domain.math_parser, "
        "pishostudio_app.domain.operations, pishostudio_app.domain.planner; "
        "assert 'PySide6' not in sys.modules; "
        "assert 'PySide6.QtCore' not in sys.modules"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert res.returncode == 0, f"PySide6 detectado: {res.stderr}\n{res.stdout}"


def test_text_insert_delete_replace_and_exact_undo_redo():
    from pishostudio_app.domain import (
        LogicalPosition,
        SelectionRange,
        apply_redo,
        apply_undo,
        create_empty_document,
        delete_range,
        insert_text,
        replace_selection,
    )

    doc = create_empty_document("Ops")
    r1 = insert_text(doc, LogicalPosition(0, 0, 0), "Ola mundo")
    assert doc.plain_text() == "Ola mundo"
    assert r1.cursor == LogicalPosition(0, 0, 9)

    # Substituir "mundo" por "Pisho"
    sel = SelectionRange(LogicalPosition(0, 0, 4), LogicalPosition(0, 0, 9))
    r2 = replace_selection(doc, sel, "Pisho")
    assert doc.plain_text() == "Ola Pisho"

    # Undo -> volta exatamente para "Ola mundo" e cursor/seleção
    u2 = apply_undo(doc, r2.undo_record)
    assert doc.plain_text() == "Ola mundo"
    assert u2.selection == sel

    # Redo -> reaplica "Ola Pisho"
    apply_redo(doc, r2.undo_record)
    assert doc.plain_text() == "Ola Pisho"

    # Delete parcial
    r3 = delete_range(doc, SelectionRange(LogicalPosition(0, 0, 0), LogicalPosition(0, 0, 4)))
    assert doc.plain_text() == "Pisho"
    apply_undo(doc, r3.undo_record)
    assert doc.plain_text() == "Ola Pisho"


def test_multiline_paste_split_and_merge_paragraphs():
    from pishostudio_app.domain import (
        LogicalPosition,
        apply_undo,
        create_document_from_text,
        merge_paragraphs,
        paste_multiline_text,
        split_paragraph,
    )

    doc = create_document_from_text("InicioFim")
    r_split = split_paragraph(doc, LogicalPosition(0, 0, 6))
    assert doc.plain_text() == "Inicio\nFim"
    assert r_split.cursor == LogicalPosition(1, 0, 0)

    r_merge = merge_paragraphs(doc, 1)
    assert doc.plain_text() == "InicioFim"
    assert r_merge.cursor == LogicalPosition(0, 0, 6)

    apply_undo(doc, r_merge.undo_record)
    assert doc.plain_text() == "Inicio\nFim"

    r_paste = paste_multiline_text(doc, LogicalPosition(0, 0, 6), " A\n\nMeio\nB ")
    assert len(doc.blocks) == 5
    assert doc.plain_text() == "Inicio A\n\nMeio\nB \nFim"
    apply_undo(doc, r_paste.undo_record)
    assert doc.plain_text() == "Inicio\nFim"


def test_math_node_insertion_internal_slot_editing_and_cursor_navigation():
    from pishostudio_app.domain import (
        FractionNode,
        LogicalPosition,
        PowerNode,
        apply_undo,
        create_document_from_text,
        edit_math_slot,
        insert_math_node,
        move_cursor,
        remove_math_node,
    )

    doc = create_document_from_text("Resultado: ")
    frac = FractionNode(numerator="1", denominator="2")
    r_ins = insert_math_node(doc, LogicalPosition(0, 0, 11), frac)
    assert doc.plain_text() == "Resultado: 1/2"

    # Cursor entrando e navegando pelos slots da fração
    c = move_cursor(doc, LogicalPosition(0, 1, 0), "right")
    assert c == LogicalPosition(0, 1, 0, sub_slot="numerator", sub_offset=0)
    c = move_cursor(doc, c, "right")
    assert c == LogicalPosition(0, 1, 0, sub_slot="numerator", sub_offset=1)
    c = move_cursor(doc, c, "right")
    assert c == LogicalPosition(0, 1, 0, sub_slot="denominator", sub_offset=0)

    # Editar denominador de "2" para "52"
    r_edit = edit_math_slot(doc, c, insert_text_val="5")
    assert doc.blocks[0].inlines[1].slot_text("denominator") == "52"
    apply_undo(doc, r_edit.undo_record)
    assert doc.blocks[0].inlines[1].slot_text("denominator") == "2"

    # Remover nó matemático e reverter
    r_rem = remove_math_node(doc, 0, 1)
    assert doc.plain_text() == "Resultado: "
    apply_undo(doc, r_rem.undo_record)
    assert doc.plain_text() == "Resultado: 1/2"

    # Inserir potência também
    insert_math_node(doc, r_ins.cursor, PowerNode("x", "3"))
    assert "x^3" in doc.plain_text()


def test_math_parser_ast_and_errors():
    from pishostudio_app.domain import (
        BinaryOpASTNode,
        FractionASTNode,
        FractionNode,
        MathParseError,
        PowerASTNode,
        PowerNode,
        RootASTNode,
        RootNode,
        parse_expression_to_inlines,
        parse_math_expression,
    )

    ast_frac = parse_math_expression("(a+b)/(c+d)")
    assert isinstance(ast_frac, FractionASTNode)

    ast_pow = parse_math_expression("a^(n+1)")
    assert isinstance(ast_pow, PowerASTNode)

    ast_root = parse_math_expression("sqrt(x+1)")
    assert isinstance(ast_root, RootASTNode)

    ast_combo = parse_math_expression("1/2 + x^2 = √49")
    assert isinstance(ast_combo, BinaryOpASTNode)
    assert ast_combo.op == "="

    inlines = parse_expression_to_inlines("1/2 + x^2 = √49")
    assert any(isinstance(n, FractionNode) and n.slot_text("numerator") == "1" and n.slot_text("denominator") == "2" for n in inlines)
    assert any(isinstance(n, PowerNode) and n.slot_text("base") == "x" and n.slot_text("exponent") == "2" for n in inlines)
    assert any(isinstance(n, RootNode) and n.slot_text("radicand") == "49" for n in inlines)

    # Expressões inválidas com erro compreensível
    for bad in ("", "1/", "x^", "(1+2", "()", "sqrt 9", "1 + $"):
        with pytest.raises(MathParseError) as exc_info:
            parse_math_expression(bad)
        assert exc_info.value.message


def test_planner_real_library_pagination_margins_and_determinism():
    from engines.glyph_store import GlyphStore
    from engines.paths import MARGIN_LEFT_PX, PAGE_W_PX, WRITING_AREA_RIGHT
    from pishostudio_app.domain import (
        DocumentPlanner,
        FractionNode,
        ParagraphBlock,
        PowerNode,
        RootNode,
        TextRun,
        create_document_from_text,
    )

    store = GlyphStore()
    planner = DocumentPlanner(glyph_store=store)

    # Documento longo (> 21 linhas) com parágrafo vazio, pontuação, acentos, espaços consecutivos e ausente
    lines = [f"Linha {i:02d}: Ação, cálculo  duplo! €" for i in range(1, 25)]
    lines.insert(3, "")  # parágrafo vazio
    doc = create_document_from_text("\n".join(lines), "Longo")
    # Adiciona fórmulas perto da margem
    doc.blocks[0].inlines.extend([TextRun(" "), FractionNode("125", "256"), TextRun(" "), PowerNode("x", "2"), TextRun(" "), RootNode("49")])

    plan1 = planner.plan_document(doc)
    plan2 = planner.plan_document(doc)

    # Determinismo absoluto
    assert plan1.total_pages == plan2.total_pages
    assert plan1.total_pages >= 2
    assert plan1.total_lines == plan2.total_lines
    assert len(plan1.usable_baselines) == 21
    assert "€" in plan1.missing_chars

    for page in plan1.pages:
        assert len(page.lines) <= 21
        for ln in page.lines:
            assert ln.baseline_y_px in plan1.usable_baselines
            for elem in ln.elements:
                assert elem.x_px >= MARGIN_LEFT_PX
                assert elem.x_px + elem.width_px <= WRITING_AREA_RIGHT or elem.width_px > (PAGE_W_PX - MARGIN_LEFT_PX - 177)

    # Verifica que alteração de variante no store não altera a paginação
    t_var = store.select_variant("t", seed=999, position_index=1)
    assert t_var is not None
    plan3 = planner.plan_document(doc)
    assert plan3.total_pages == plan1.total_pages
    assert plan3.total_lines == plan1.total_lines


def test_planner_atomic_formula_wrap_and_hit_testing():
    from engines.glyph_store import GlyphStore
    from pishostudio_app.domain import (
        Document,
        DocumentPlanner,
        FractionNode,
        LogicalPosition,
        ParagraphBlock,
        PowerNode,
        RootNode,
        TextRun,
    )

    store = GlyphStore()
    planner = DocumentPlanner(glyph_store=store)

    # Linha com texto longo + fração que deve quebrar inteira para a pauta seguinte
    doc = Document(
        blocks=[
            ParagraphBlock(
                inlines=[
                    TextRun("texto longo para preencher quase toda a largura util da folha pautada "),
                    FractionNode("12", "34"),
                    TextRun(" "),
                    PowerNode("a", "2"),
                    TextRun(" "),
                    RootNode("81", "2"),
                ]
            )
        ]
    )
    plan = planner.plan_document(doc)
    assert plan.total_lines >= 2

    # Localiza o PlannedElement da fração e testa hit-testing em numerador e denominador
    frac_elem = next(
        e for p in plan.pages for ln in p.lines for e in ln.elements if e.kind == "fraction"
    )
    num_pos = planner.hit_test(plan, 1, frac_elem.x_px + frac_elem.width_px // 2, frac_elem.baseline_y_px - 100)
    den_pos = planner.hit_test(plan, 1, frac_elem.x_px + frac_elem.width_px // 2, frac_elem.baseline_y_px - 20)
    assert num_pos.sub_slot == "numerator"
    assert den_pos.sub_slot == "denominator"

    # Hit-test em texto normal
    first_elem = plan.pages[0].lines[0].elements[0]
    txt_pos = planner.hit_test(plan, 1, first_elem.x_px + 5, first_elem.baseline_y_px)
    assert txt_pos == LogicalPosition(0, 0, 0)
