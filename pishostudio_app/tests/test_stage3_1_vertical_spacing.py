#!/usr/bin/env python3
"""
PISHO STUDIO — TESTES DO AJUSTE 3.1
Espaçamento vertical dinâmico de elementos matemáticos sem sobreposição.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _assert_no_vertical_overlap(plan) -> None:
    """Garante ausência de colisão vertical entre todas as linhas adjacentes de cada página."""
    for page in plan.pages:
        for i in range(1, len(page.lines)):
            prev_ln = page.lines[i - 1]
            curr_ln = page.lines[i]
            if prev_ln.is_empty or curr_ln.is_empty:
                continue
            prev_bottom = prev_ln.baseline_y_px + prev_ln.descent_px
            curr_top = curr_ln.baseline_y_px - curr_ln.ascent_px
            assert curr_top >= prev_bottom, (
                f"Colisão na pág {page.page_number} entre linhas {i-1} (bottom={prev_bottom}) e {i} (top={curr_top})"
            )


def test_1_plain_text_keeps_original_pauta_spacing():
    from engines.glyph_store import GlyphStore
    from pishostudio_app.domain import DocumentPlanner, create_document_from_text

    planner = DocumentPlanner(glyph_store=GlyphStore())
    doc = create_document_from_text("Linha um\nLinha dois\nLinha tres")
    plan = planner.plan_document(doc)

    lines = plan.pages[0].lines
    assert [ln.line_index_on_page for ln in lines] == [0, 1, 2]
    assert [ln.baseline_y_px for ln in lines] == list(plan.usable_baselines[:3])


def test_2_simple_fraction_after_text_does_not_invade_previous_line():
    from engines.glyph_store import GlyphStore
    from pishostudio_app.domain import (
        Document,
        DocumentPlanner,
        ParagraphBlock,
        TextRun,
        parse_expression_to_inlines,
    )

    planner = DocumentPlanner(glyph_store=GlyphStore())
    doc = Document(
        blocks=[
            ParagraphBlock(inlines=[TextRun("Fracoes simples:")]),
            ParagraphBlock(inlines=parse_expression_to_inlines("1/2 + 3/4 = 5/4")),
        ]
    )
    plan = planner.plan_document(doc)
    lines = plan.pages[0].lines

    assert lines[0].line_index_on_page == 0
    assert lines[1].line_index_on_page > 1  # avançou automaticamente além da pauta 1
    _assert_no_vertical_overlap(plan)


def test_3_consecutive_fractions_do_not_overlap():
    from engines.glyph_store import GlyphStore
    from pishostudio_app.domain import (
        Document,
        DocumentPlanner,
        ParagraphBlock,
        parse_expression_to_inlines,
    )

    planner = DocumentPlanner(glyph_store=GlyphStore())
    doc = Document(
        blocks=[
            ParagraphBlock(inlines=parse_expression_to_inlines("1/2 + 1/3 = 5/6")),
            ParagraphBlock(inlines=parse_expression_to_inlines("2/5 + 3/5 = 1")),
            ParagraphBlock(inlines=parse_expression_to_inlines("7/8 - 1/8 = 3/4")),
        ]
    )
    plan = planner.plan_document(doc)
    _assert_no_vertical_overlap(plan)


def test_4_nested_fractions_reserve_sufficient_space():
    from engines.glyph_store import GlyphStore
    from pishostudio_app.domain import (
        Document,
        DocumentPlanner,
        ParagraphBlock,
        TextRun,
        parse_expression_to_inlines,
    )

    planner = DocumentPlanner(glyph_store=GlyphStore())
    doc = Document(
        blocks=[
            ParagraphBlock(inlines=[TextRun("Cabecalho imediatamente antes:")]),
            ParagraphBlock(inlines=parse_expression_to_inlines("(1/2)/(3/4)")),
        ]
    )
    plan = planner.plan_document(doc)
    _assert_no_vertical_overlap(plan)
    assert plan.pages[0].lines[1].line_index_on_page >= 2


def test_5_and_6_powers_roots_and_combined_expressions_respect_bounds():
    from engines.glyph_store import GlyphStore
    from pishostudio_app.domain import (
        Document,
        DocumentPlanner,
        ParagraphBlock,
        TextRun,
        parse_expression_to_inlines,
    )

    planner = DocumentPlanner(glyph_store=GlyphStore())
    doc = Document(
        blocks=[
            ParagraphBlock(inlines=[TextRun("Potencias e raizes:")]),
            ParagraphBlock(inlines=parse_expression_to_inlines("x^2 + a^(n+1) = √49 + √(x^2 + 1/4)")),
            ParagraphBlock(inlines=parse_expression_to_inlines("(a-b)^3 = a^3 - 3a^2b + 3ab^2 - b^3")),
        ]
    )
    plan = planner.plan_document(doc)
    _assert_no_vertical_overlap(plan)


def test_7_pagination_handles_extra_vertical_space():
    from engines.glyph_store import GlyphStore
    from pishostudio_app.domain import (
        Document,
        DocumentPlanner,
        ParagraphBlock,
        parse_expression_to_inlines,
    )

    planner = DocumentPlanner(glyph_store=GlyphStore())
    # 12 frações consecutivas (cada uma consome ~2 pautas -> > 21 pautas -> múltiplas páginas)
    doc = Document(
        blocks=[
            ParagraphBlock(inlines=parse_expression_to_inlines(f"{i}/{i+1} + 1/2"))
            for i in range(1, 13)
        ]
    )
    plan = planner.plan_document(doc)
    assert plan.total_pages >= 2
    _assert_no_vertical_overlap(plan)
    for page in plan.pages:
        for ln in page.lines:
            assert ln.baseline_y_px + ln.descent_px <= plan.all_baselines[-1]


def test_8_9_10_hittest_parity_and_determinism_on_shifted_lines():
    from engines.glyph_store import GlyphStore
    from engines.raster_composer import RasterComposer
    from pishostudio_app.domain import (
        Document,
        DocumentPlanner,
        ParagraphBlock,
        TextRun,
        parse_expression_to_inlines,
    )

    store = GlyphStore()
    planner = DocumentPlanner(glyph_store=store)
    composer = RasterComposer(glyph_store=store)

    doc = Document(
        blocks=[
            ParagraphBlock(inlines=[TextRun("Texto antes")]),
            ParagraphBlock(inlines=parse_expression_to_inlines("1/2 + 3/4")),
        ]
    )
    plan1 = planner.plan_document(doc)
    plan2 = planner.plan_document(doc)
    assert plan1 == plan2  # determinismo estrito

    frac_elem = next(e for e in plan1.pages[0].lines[1].elements if e.kind == "fraction")
    num_pos = planner.hit_test(plan1, 1, frac_elem.x_px + frac_elem.width_px // 2, frac_elem.y_px + 15)
    den_pos = planner.hit_test(plan1, 1, frac_elem.x_px + frac_elem.width_px // 2, frac_elem.baseline_y_px - 10)
    assert num_pos.sub_slot == "numerator"
    assert den_pos.sub_slot == "denominator"

    # Paridade com RasterComposer: cada linha tem pixels na faixa vertical planejada
    img, _ = composer.compose_page(doc, plan1, 1, seed=42, apply_jitter=False)
    alpha = np.asarray(img.getchannel("A"))
    for ln in plan1.pages[0].lines:
        for elem in ln.elements:
            if elem.kind == "space":
                continue
            region = alpha[
                max(0, elem.y_px - 15) : min(img.height, elem.y_px + elem.height_px + 15),
                max(0, elem.x_px - 30) : min(img.width, elem.x_px + elem.width_px + 30),
            ]
            assert np.any(region > 0)
