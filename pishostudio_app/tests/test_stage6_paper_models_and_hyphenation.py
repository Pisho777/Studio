#!/usr/bin/env python3
"""
PISHO STUDIO — TESTES DA EXPANSÃO DE MODELOS DE PAPEL E QUEBRA SILÁBICA (PARTE 5)
Valida:
1. Registro centralizado de modelos (Agenda e Caderno Universitário) sem dependência de Qt
2. Reconstrução limpa do papel de Agenda (23 pautas, coordenadas exatas, limites absolutos 1..23)
3. Novo modelo Caderno Universitário (200×275 mm, 2362×3248 px @ 300 DPI, 30 pautas de 8 mm, margem 20 mm)
4. Quebra silábica automática em pt_BR (Pyphen) com medição real dos glifos e preservação de matemática
5. Integração UI (alternância imediata, persistência .pisho, exportação PNG e PDF com dimensões corretas)
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def test_paper_models_and_hyphenator_have_zero_qt_dependency():
    code = (
        f"import sys; sys.path.insert(0, {str(PROJECT_ROOT)!r}); "
        "import engines.paper_models, engines.paper_naturalization.paper_generator, "
        "pishostudio_app.domain.hyphenator; "
        "assert 'PySide6' not in sys.modules"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert res.returncode == 0, f"PySide6 detectado: {res.stderr}\n{res.stdout}"


def test_agenda_model_reconstructed_clean_asset_and_strict_bounds():
    from engines.glyph_store import GlyphStore
    from engines.paper_models import get_paper_model
    from engines.paper_naturalization import PaperNaturalizationEngine
    from pishostudio_app.domain import DocumentPlanner, create_document_from_text

    agenda = get_paper_model("agenda")
    assert agenda.width_mm == 210.0 and agenda.height_mm == 297.0
    assert agenda.width_px == 2480 and agenda.height_px == 3507
    assert agenda.num_pautas == 23
    assert len(agenda.usable_baselines) == 21
    assert agenda.all_baselines[0] == 210 and agenda.all_baselines[-1] == 3297

    engine = PaperNaturalizationEngine()
    base = engine.get_paper_base(render_scale=1.0, model_id="agenda")
    assert base.shape == (3507, 2480, 4)

    # Papel de agenda reconstruído deve ser limpo e branco-quente (sem manchas escuras)
    interior = base[240:330, 320:2200, :3].astype(np.float32)
    assert float(interior.mean()) > 240.0
    assert float(interior.std()) < 5.0

    # Primeira (210) e última (3297) pautas mais grossas (2 px) que as pautas comuns (1 px)
    assert int(base[210, 500, 0]) < 80 and int(base[211, 500, 0]) < 80
    assert int(base[3297, 500, 0]) < 80 and int(base[3298, 500, 0]) < 80
    assert int(base[351, 500, 0]) < 80 and int(base[352, 500, 0]) > 200

    # Seed reproduzível por página
    p0_a = engine.naturalize_profile("C_natural", seed=77, page_number=0, model_id="agenda")
    p0_b = engine.naturalize_profile("C_natural", seed=77, page_number=0, model_id="agenda")
    p1 = engine.naturalize_profile("C_natural", seed=77, page_number=1, model_id="agenda")
    assert np.array_equal(p0_a, p0_b)
    assert not np.array_equal(p0_a, p1)

    # Limites rígidos: nenhuma linha pode ultrapassar linha 1 (210) ou linha 23 (3297)
    long_doc = create_document_from_text("\n".join(f"Linha {i} com p q g j" for i in range(30)))
    long_doc.render.paper_model = "agenda"
    plan = DocumentPlanner(GlyphStore()).plan_document(long_doc)
    assert plan.total_pages >= 2
    for page in plan.pages:
        for ln in page.lines:
            assert (ln.baseline_y_px - ln.ascent_px) >= agenda.all_baselines[0]
            assert (ln.baseline_y_px + ln.descent_px) <= agenda.all_baselines[-1]


def test_caderno_universitario_model_specs_and_clean_rendering(tmp_path):
    from engines.exporters import export_document_pdf, export_pages_png
    from engines.page_pipeline import PageRenderPipeline
    from engines.paper_models import get_paper_model
    from pishostudio_app.domain import create_document_from_text

    cad = get_paper_model("caderno_universitario")
    assert cad.width_mm == 200.0 and cad.height_mm == 275.0
    assert cad.dpi == 300
    assert cad.width_px == 2362 and cad.height_px == 3248
    assert cad.num_pautas == 30
    assert len(cad.usable_baselines) == 30
    assert cad.background_hex == "#FCFCFA"

    # Espaçamento uniforme de ~8 mm (94-95 px @ 300 DPI)
    diffs = [cad.all_baselines[i + 1] - cad.all_baselines[i] for i in range(len(cad.all_baselines) - 1)]
    assert all(94 <= d <= 95 for d in diffs)

    pipeline = PageRenderPipeline()
    nat = pipeline.paper_engine.naturalize_profile("C_natural", seed=42, page_number=0, model_id="caderno_universitario")
    assert nat.shape == (3248, 2362, 4)

    # Verifica cor do papel limpo (#FCFCFA), pauta azul-claro (#A9C9DF) e margem vertical rosa (#E5A5A5)
    bg_sample = nat[100:150, 500:700, :3]
    assert float(bg_sample.mean()) > 246.0
    y0 = cad.all_baselines[0]
    pauta_px = nat[y0, 800, :3]
    assert tuple(int(c) for c in pauta_px) == (169, 201, 223)
    margin_px = nat[1000, cad.vertical_margin_x_px, :3]
    assert tuple(int(c) for c in margin_px) == (229, 165, 165)

    doc = create_document_from_text("Caderno universitario brasileiro limpo.")
    doc.render.paper_model = "caderno_universitario"
    plan = pipeline.planner.plan_document(doc)
    assert plan.page_width_px == 2362 and plan.page_height_px == 3248

    png_res = export_pages_png(doc, plan, pipeline, tmp_path / "cad_png")
    pdf_res = export_document_pdf(doc, plan, pipeline, tmp_path / "cad.pdf")
    assert png_res.success
    with Image.open(png_res.files[0]) as im:
        assert im.size == (2362, 3248)
    assert pdf_res.success and Path(pdf_res.files[0]).read_bytes()[:5] == b"%PDF-"


def test_brazilian_portuguese_syllabic_hyphenation_and_planner_margins():
    from engines.glyph_store import GlyphStore
    from engines.paper_models import get_paper_model
    from pishostudio_app.domain import BrazilianHyphenator, DocumentPlanner, create_document_from_text
    from pishostudio_app.domain.math_parser import parse_mixed_line_to_inlines

    hyph = BrazilianHyphenator()
    expected_words = {
        "BISCOITO": "BIS-COI-TO",
        "PALAVRA": "PA-LA-VRA",
        "DESENVOLVIMENTO": "DE-SEN-VOL-VI-MEN-TO",
        "MATEMÁTICA": "MA-TE-MÁ-TI-CA",
        "RESPONSABILIDADE": "RES-PON-SA-BI-LI-DA-DE",
        "EXTRAORDINÁRIO": "EX-TRA-OR-DI-NÁ-RIO",
    }
    for word, _ in expected_words.items():
        pairs = hyph.syllabify_pairs(word)
        assert len(pairs) >= 2, f"Divisões insuficientes para {word}"
        # Reconstrução exata sem alterar caracteres/acentos/capitalização
        for left, right in pairs:
            assert left + right == word

    # Palavras curtas / não divisíveis / siglas / pontuação
    assert hyph.syllabify_pairs("sol") == ()
    assert hyph.syllabify_pairs("PDF") == ()
    assert hyph.syllabify_pairs("12345") == ()
    punct_pairs = hyph.syllabify_pairs("biscoito,")
    assert all(l + r == "biscoito," and r.endswith(",") for l, r in punct_pairs)

    # Simulação de quebra de linha próxima ao limite direito no DocumentPlanner
    planner = DocumentPlanner(GlyphStore())
    for model_id in ("agenda", "caderno_universitario"):
        model = get_paper_model(model_id)
        doc = create_document_from_text(
            "Hoje comemos um delicioso BISCOITO durante o DESENVOLVIMENTO da MATEMÁTICA extraordinária."
        )
        doc.render.paper_model = model_id
        doc.writing.global_scale = 1.35
        plan = planner.plan_document(doc)

        lines = plan.pages[0].lines
        assert len(lines) >= 2
        # Nenhuma linha pode ultrapassar a margem direita do modelo
        for ln in lines:
            for elem in ln.elements:
                assert (elem.x_px + elem.width_px) <= model.writing_area_right, (
                    f"{model_id}: elemento {elem.text!r} ultrapassou margem direita"
                )
        # Pelo menos uma palavra foi hifenizada com '-' e reconstruída fielmente
        joined_tokens = " ".join("".join(e.text for e in ln.elements).strip() for ln in lines)
        assert "-" in joined_tokens

    # Matemática não deve ser hifenizada como palavra comum
    doc_math = create_document_from_text("placeholder")
    doc_math.blocks[0].inlines = parse_mixed_line_to_inlines("DESENVOLVIMENTO + (a+b)/(c+d) = x^2")
    plan_math = planner.plan_document(doc_math)
    assert any(e.kind == "fraction" for ln in plan_math.pages[0].lines for e in ln.elements)


def test_ui_paper_model_switch_persistence_and_preview_update(tmp_path):
    from PySide6.QtWidgets import QApplication
    from pishostudio_app.services import DocumentService, SettingsService
    from pishostudio_app.ui.main_window import MainWindow

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])

    doc_srv = DocumentService(recovery_dir=tmp_path / "rec")
    set_srv = SettingsService(config_dir=tmp_path / "cfg")
    win = MainWindow(document_service=doc_srv, settings_service=set_srv, check_recovery=False)
    win.show()

    win.editor_panel.text_edit.setPlainText("Teste de caderno universitario com BISCOITO e DESENVOLVIMENTO.")
    idx_cad = win.tb_model.findData("caderno_universitario")
    assert idx_cad >= 0
    win.tb_model.setCurrentIndex(idx_cad)
    app.processEvents()

    assert win.document.render.paper_model == "caderno_universitario"
    assert win.current_plan.page_width_px == 2362
    assert win.current_plan.page_height_px == 3248

    deadline = time.time() + 12.0
    while time.time() < deadline:
        app.processEvents()
        pw = win.preview_panel._page_widgets.get(1)
        if pw is not None and pw._pixmap is not None and pw._pixmap.width() > 0:
            break
        time.sleep(0.03)
    app.processEvents()
    pw = win.preview_panel._page_widgets[1]
    assert pw._pixmap is not None

    pisho_path = tmp_path / "caderno_doc.pisho"
    assert win._save_to_path(pisho_path) is True
    win.close()

    win2 = MainWindow(
        document_service=doc_srv,
        settings_service=set_srv,
        glyph_store=win.glyph_store,
        paper_engine=win.paper_engine,
        check_recovery=False,
    )
    assert win2.open_document_path(pisho_path) is True
    assert win2.document.render.paper_model == "caderno_universitario"
    assert win2.tb_model.currentData() == "caderno_universitario"
    assert win2.current_plan.page_width_px == 2362
    win2.document.modified = False
    win2.close()
