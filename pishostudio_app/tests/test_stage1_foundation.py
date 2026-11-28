#!/usr/bin/env python3
"""
PISHO STUDIO — TESTES DA ETAPA 1 DE IMPLEMENTAÇÃO
Valida:
1. Resolução de caminhos oficiais e preservação de ativos em engines/paths.py
2. Modelo de domínio (pishostudio_app.domain) 100% independente de PySide6/Qt
3. Serialização e desserialização determinística do Document
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def test_domain_and_paths_have_zero_qt_dependency():
    """Garante em processo isolado que domain/ e engines/paths.py não importam PySide6."""
    code = (
        f"import sys; sys.path.insert(0, {str(PROJECT_ROOT)!r}); "
        "import engines.paths, pishostudio_app.domain; "
        "assert 'PySide6' not in sys.modules; "
        "assert 'PySide6.QtCore' not in sys.modules; "
        "assert 'PySide6.QtGui' not in sys.modules; "
        "assert 'PySide6.QtWidgets' not in sys.modules"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert res.returncode == 0, f"PySide6 detectado: {res.stderr}\n{res.stdout}"


def test_critical_official_paths_preserved():
    """Valida que todos os recursos oficiais continuam presentes e resolvidos."""
    from engines.paths import (
        DPI,
        INK_COLOR,
        MARGIN_LEFT_PX,
        MARGIN_RIGHT_PX,
        PAGE_H_PX,
        PAGE_W_PX,
        SPEC_BASELINE_Y,
        SPEC_HEIGHT,
        SPEC_WIDTH,
        validate_critical_paths,
    )

    assert PAGE_W_PX == 2480
    assert PAGE_H_PX == 3507
    assert DPI == 300
    assert MARGIN_LEFT_PX == 295
    assert MARGIN_RIGHT_PX == 177
    assert SPEC_WIDTH == 100
    assert SPEC_HEIGHT == 180
    assert SPEC_BASELINE_Y == 119
    assert INK_COLOR == (23, 63, 115)

    validation = validate_critical_paths()
    for key in ("paper", "baselines", "font_ttf", "glyph_organized", "glyph_manifest", "glyph_index"):
        assert key in validation
        assert validation[key]["exists"] is True, f"Recurso ausente: {key} -> {validation[key]['path']}"

    # Verifica que baseline_positions.json mantém 23 coordenadas reais
    with open(validation["baselines"]["path"], "r", encoding="utf-8") as f:
        baselines = json.load(f)
    assert len(baselines["centers"]) == 23

    # Verifica biblioteca Unicode real (163+ PNGs)
    org_dir = Path(validation["glyph_organized"]["path"])
    pngs = list(org_dir.glob("*.png"))
    assert len(pngs) >= 160


def test_document_model_roundtrip_without_qt():
    """Valida criação, nós matemáticos e serialização JSON do Document."""
    from pishostudio_app.domain import (
        BlockType,
        Document,
        FractionNode,
        LogicalPosition,
        MissingGlyphBehavior,
        ParagraphBlock,
        PowerNode,
        RootNode,
        SelectionRange,
        SymbolNode,
        TextRun,
        create_document_from_text,
        create_empty_document,
    )

    empty = create_empty_document("Teste Vazio")
    assert empty.name == "Teste Vazio"
    assert len(empty.blocks) == 1
    assert empty.plain_text() == ""

    doc = create_document_from_text("Linha 1\n\nLinha 3", "Exercício")
    assert len(doc.blocks) == 3
    assert doc.blocks[1].block_type == BlockType.BLANK_LINE

    math_block = ParagraphBlock(
        block_type=BlockType.PARAGRAPH,
        inlines=[
            TextRun("Calcule: "),
            FractionNode(numerator="1", denominator="2"),
            SymbolNode(" + "),
            PowerNode(base="x", exponent="2"),
            SymbolNode(" - "),
            RootNode(radicand="49", index=""),
        ],
    )
    doc.blocks.append(math_block)
    doc.touch()

    assert doc.modified is True
    assert doc.revision == 2
    assert "1/2" in doc.plain_text()
    assert "x^2" in doc.plain_text()
    assert "√49" in doc.plain_text()

    # Roundtrip JSON
    payload = doc.to_json()
    restored = Document.from_json(payload)
    assert restored.id == doc.id
    assert restored.plain_text() == doc.plain_text()
    assert restored.writing.missing_glyph_behavior == MissingGlyphBehavior.TTF_FALLBACK
    assert isinstance(restored.blocks[-1].inlines[1], FractionNode)
    assert isinstance(restored.blocks[-1].inlines[3], PowerNode)
    assert isinstance(restored.blocks[-1].inlines[5], RootNode)

    # LogicalPosition e SelectionRange
    p1 = LogicalPosition(block_index=0, node_index=0, char_offset=2)
    p2 = LogicalPosition(block_index=0, node_index=0, char_offset=5)
    sel = SelectionRange(anchor=p1, focus=p2)
    assert not sel.is_empty
    assert LogicalPosition.from_dict(p1.to_dict()) == p1
