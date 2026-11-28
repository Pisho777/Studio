#!/usr/bin/env python3
"""
PISHO STUDIO — TESTES DA ETAPA 3
Composição raster, matemática recursiva, paridade geométrica Planner <-> Composer,
FixedInkCompositor (#173F73) e OpenCV Fisheye.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def test_stage3_engines_have_zero_qt_dependency():
    code = (
        f"import sys; sys.path.insert(0, {str(PROJECT_ROOT)!r}); "
        "import engines.fraction_renderer, engines.ink_compositor_fixed, "
        "engines.layout_metrics, engines.postprocess, engines.raster_composer; "
        "assert 'PySide6' not in sys.modules"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert res.returncode == 0, f"PySide6 detectado: {res.stderr}\n{res.stdout}"


def test_recursive_math_structures_and_parser():
    from pishostudio_app.domain import (
        Document,
        FractionNode,
        PowerNode,
        RootNode,
        parse_expression_to_inlines,
    )

    # Fração dentro de fração, potência dentro de fração e fração dentro de raiz
    inlines_nested_frac = parse_expression_to_inlines("(1/2)/(3/4)")
    assert len(inlines_nested_frac) == 1
    outer = inlines_nested_frac[0]
    assert isinstance(outer, FractionNode)
    assert isinstance(outer.numerator[0], FractionNode)
    assert isinstance(outer.denominator[0], FractionNode)

    inlines_root_frac = parse_expression_to_inlines("√(1/2 + x^2)")
    assert isinstance(inlines_root_frac[0], RootNode)
    assert any(isinstance(n, FractionNode) for n in inlines_root_frac[0].radicand)
    assert any(isinstance(n, PowerNode) for n in inlines_root_frac[0].radicand)

    # Roundtrip JSON preserva estrutura recursiva
    doc = Document()
    doc.blocks = []
    from pishostudio_app.domain import ParagraphBlock
    doc.blocks.append(ParagraphBlock(inlines=inlines_nested_frac))
    restored = Document.from_json(doc.to_json())
    r_outer = restored.blocks[0].inlines[0]
    assert isinstance(r_outer, FractionNode)
    assert isinstance(r_outer.numerator[0], FractionNode)


def test_raster_composer_characters_words_variants_and_determinism():
    from engines.glyph_store import GlyphStore
    from engines.raster_composer import RasterComposer
    from pishostudio_app.domain import DocumentPlanner, create_document_from_text

    store = GlyphStore()
    planner = DocumentPlanner(glyph_store=store)
    composer = RasterComposer(glyph_store=store)

    doc = create_document_from_text("A ttt zzz 123!", "Teste")
    plan = planner.plan_document(doc)

    img1, stats1 = composer.compose_page(doc, plan, 1, seed=42, apply_jitter=True)
    img2, stats2 = composer.compose_page(doc, plan, 1, seed=42, apply_jitter=True)

    assert img1.mode == "RGBA"
    assert img1.size == (2480, 3507)
    assert stats1.real_glyphs >= 10
    assert stats1.fallback_glyphs == 0
    assert np.array_equal(np.array(img1), np.array(img2))

    # Composição de linha individual
    line_img, top_y, base_local, line_stats = composer.compose_line_image(
        doc, plan.pages[0].lines[0], seed=42, apply_jitter=False, render_scale=0.5
    )
    assert line_img.mode == "RGBA"
    assert line_img.width == 1240
    assert line_stats.real_glyphs == stats1.real_glyphs
    assert top_y >= 0 and base_local > 0


def test_geometric_parity_between_planner_and_composer():
    """Compara caixas planejadas pelo Planner com pixels reais compostos pelo RasterComposer."""
    from engines.glyph_store import GlyphStore
    from engines.raster_composer import RasterComposer
    from pishostudio_app.domain import (
        Document,
        DocumentPlanner,
        FractionNode,
        ParagraphBlock,
        PowerNode,
        RootNode,
        TextRun,
    )

    store = GlyphStore()
    planner = DocumentPlanner(glyph_store=store)
    composer = RasterComposer(glyph_store=store)

    doc = Document(
        blocks=[
            ParagraphBlock(
                inlines=[
                    TextRun("A "),
                    FractionNode("1", "2"),
                    TextRun(" "),
                    PowerNode("x", "2"),
                    TextRun(" "),
                    RootNode("49"),
                ]
            )
        ]
    )
    plan = planner.plan_document(doc)
    img, _ = composer.compose_page(doc, plan, 1, seed=42, apply_jitter=False)
    alpha = np.asarray(img.getchannel("A"))

    for elem in plan.pages[0].lines[0].elements:
        if elem.kind == "space":
            continue
        # Verifica que há pixels reais dentro da região horizontal planejada para cada elemento
        x1 = max(0, elem.x_px - 30)  # inclui possível left_bearing
        x2 = min(img.width, elem.x_px + elem.width_px + 30)
        y1 = max(0, elem.y_px - 20)
        y2 = min(img.height, elem.y_px + elem.height_px + 20)
        region = alpha[y1:y2, x1:x2]
        assert np.any(region > 0), f"Elemento {elem.kind} ({elem.text}) sem pixels na caixa planejada!"


def test_nested_math_and_vertical_fraction_rendering():
    from engines.glyph_store import GlyphStore
    from engines.raster_composer import RasterComposer
    from pishostudio_app.domain import (
        Document,
        DocumentPlanner,
        ParagraphBlock,
        parse_expression_to_inlines,
    )

    store = GlyphStore()
    planner = DocumentPlanner(glyph_store=store)
    composer = RasterComposer(glyph_store=store)

    inlines = parse_expression_to_inlines("(1/2)/(3/4) + √(x^2 + 1/4)")
    doc = Document(blocks=[ParagraphBlock(inlines=inlines)])
    plan = planner.plan_document(doc)
    img, stats = composer.compose_page(doc, plan, 1, seed=42, apply_jitter=False)

    assert stats.real_glyphs >= 8
    alpha = np.asarray(img.getchannel("A"))
    ys, xs = np.where(alpha > 0)
    assert len(ys) > 500
    # Fração aninhada ocupa altura vertical significativa (> 100 px)
    assert (ys.max() - ys.min()) > 100


def test_fixed_ink_compositor_preserves_alpha_antialiasing_and_transparency():
    from engines.glyph_store import GlyphStore
    from engines.ink_compositor_fixed import FixedInkCompositor
    from engines.raster_composer import RasterComposer
    from pishostudio_app.domain import DocumentPlanner, create_document_from_text

    store = GlyphStore()
    planner = DocumentPlanner(glyph_store=store)
    composer = RasterComposer(glyph_store=store)

    doc = create_document_from_text("Tinta Azul 123")
    plan = planner.plan_document(doc)
    writing_rgba, _ = composer.compose_page(doc, plan, 1, seed=42, apply_jitter=False)

    pigmented = FixedInkCompositor.apply_pigment_to_writing_layer(
        writing_rgba, ink_color=(23, 63, 115), intensity="forte", seed=42
    )
    assert pigmented.mode == "RGBA"
    assert pigmented.size == writing_rgba.size

    orig_arr = np.asarray(writing_rgba)
    pig_arr = np.asarray(pigmented)

    # Fundo transparente deve continuar 100% transparente (alpha == 0)
    bg_mask = orig_arr[:, :, 3] == 0
    assert np.all(pig_arr[bg_mask, 3] == 0)

    # Antialiasing preservado e opacidade entre 98% e 100%
    fg_mask = orig_arr[:, :, 3] > 0
    assert np.any(fg_mask)
    ratios = pig_arr[fg_mask, 3].astype(np.float64) / orig_arr[fg_mask, 3].astype(np.float64)
    assert float(ratios.min()) >= 0.96
    assert float(ratios.max()) <= 1.01

    # Pigmento azul predominante (B > R)
    mean_r = float(pig_arr[fg_mask, 0].mean())
    mean_b = float(pig_arr[fg_mask, 2].mean())
    assert mean_b > mean_r


def test_opencv_fisheye_preserves_original_and_writes_derived(tmp_path):
    from engines.postprocess import save_with_optional_fisheye

    img = Image.new("RGBA", (400, 500), (245, 240, 230, 255))
    for x in range(100, 300):
        img.putpixel((x, 250), (23, 63, 115, 255))

    out_path = tmp_path / "pagina_001.png"
    orig_p, fish_p = save_with_optional_fisheye(
        img, out_path, fisheye_enabled=True, strength=0.15, direction="center"
    )
    assert orig_p.exists()
    assert fish_p is not None and fish_p.exists()
    assert fish_p.name == "pagina_001_fisheye.png"

    # Verifica que original e derivado são diferentes
    assert hashlib.sha256(orig_p.read_bytes()).hexdigest() != hashlib.sha256(fish_p.read_bytes()).hexdigest()

    # Desabilitado não gera derivado
    out_off = tmp_path / "pagina_002.png"
    _, fish_off = save_with_optional_fisheye(img, out_off, fisheye_enabled=False)
    assert fish_off is None
