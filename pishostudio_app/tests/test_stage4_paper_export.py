#!/usr/bin/env python3
"""
PISHO STUDIO — TESTES DAS FASES 1 E 2
PaperNaturalizationEngine v2, PageRenderPipeline e Exporters PNG/PDF.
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


def test_stage4_engines_have_zero_qt_dependency():
    code = (
        f"import sys; sys.path.insert(0, {str(PROJECT_ROOT)!r}); "
        "import engines.exporters, engines.page_pipeline, engines.paper_naturalization; "
        "assert 'PySide6' not in sys.modules"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert res.returncode == 0, f"PySide6 detectado: {res.stderr}\n{res.stdout}"


def test_paper_naturalization_v2_reproducibility_page_variation_and_pauta_protection():
    from engines.paper_naturalization import PaperNaturalizationEngine, get_profile
    from engines.paths import get_paper_path

    orig_sha = hashlib.sha256(get_paper_path().read_bytes()).hexdigest()
    assert orig_sha == "196c5e4ea5a7685744cf48d1e978246b5c5f2e3fdfb3ea346e0090d411da9a12"

    engine = PaperNaturalizationEngine()
    cfg_a = get_profile("A_original")
    cfg_c = get_profile("C_natural")

    p_orig = engine.naturalize(cfg_a, seed=42, page_number=0)
    p_c0_a = engine.naturalize(cfg_c, seed=42, page_number=0)
    p_c0_b = engine.naturalize(cfg_c, seed=42, page_number=0)
    p_c1 = engine.naturalize(cfg_c, seed=42, page_number=1)

    # Reprodutibilidade exata pela mesma seed + página
    assert np.array_equal(p_c0_a, p_c0_b)

    # Páginas diferentes têm variação distinta
    assert not np.array_equal(p_c0_a, p_c1)

    # Perfil C difere sutilmente do original (não exagera nem vira ruído forte)
    diff = np.abs(p_c0_a.astype(np.int16) - p_orig.astype(np.int16))
    assert float(diff.mean()) > 0.5
    assert float(diff.mean()) < 15.0

    # Pautas protegidas: pixels exatamente nas coordenadas das pautas não são alterados
    pauta_mask = engine.get_pauta_mask() > 0.5
    assert np.array_equal(p_c0_a[pauta_mask], p_orig[pauta_mask])


def test_full_pipeline_png_and_multipage_pdf_export(tmp_path):
    from engines.exporters import export_document_pdf, export_pages_png
    from engines.page_pipeline import PageRenderPipeline
    from pishostudio_app.domain import ParagraphBlock, TextRun, create_document_from_text, parse_expression_to_inlines

    pipeline = PageRenderPipeline()

    # Documento com > 21 linhas para gerar 2 páginas + matemática
    lines = [f"Linha {i:02d}: Hoje vamos estudar equacoes." for i in range(1, 22)]
    doc = create_document_from_text("\n".join(lines), "Teste Multipage")
    doc.blocks.insert(1, ParagraphBlock(inlines=parse_expression_to_inlines("(a+b)/(c+d) = x^2 + √49")))
    doc.render.paper_profile = "C_natural"
    doc.render.fisheye_enabled = True
    doc.render.fisheye_strength = 0.10

    plan = pipeline.planner.plan_document(doc)
    assert plan.total_pages >= 2

    # Exportação PNG (todas as páginas, com fisheye derivado)
    png_res = export_pages_png(doc, plan, pipeline, tmp_path / "pngs")
    assert png_res.success is True
    assert png_res.pages_exported == plan.total_pages
    assert len(png_res.files) == plan.total_pages
    assert len(png_res.fisheye_files) == plan.total_pages
    assert png_res.total_real_glyphs > 200
    for fpath in png_res.files:
        with Image.open(fpath) as im:
            assert im.size == (2480, 3507)

    # Exportação PDF multipágina
    pdf_path = tmp_path / "documento_final.pdf"
    pdf_res = export_document_pdf(doc, plan, pipeline, pdf_path)
    assert pdf_res.success is True
    assert pdf_res.pages_exported == plan.total_pages
    assert pdf_path.exists()
    assert pdf_path.read_bytes()[:5] == b"%PDF-"
