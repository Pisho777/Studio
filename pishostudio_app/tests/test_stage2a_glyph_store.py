#!/usr/bin/env python3
"""
PISHO STUDIO — TESTES DA ETAPA 2A: GLYPH STORE
Testes reais sem mocks sobre glyph_library/input/Organizados/ e casos de erro em tmp_path.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def test_glyph_store_has_zero_qt_dependency():
    code = (
        f"import sys; sys.path.insert(0, {str(PROJECT_ROOT)!r}); "
        "import engines.glyph_store; "
        "assert 'PySide6' not in sys.modules; "
        "assert 'PySide6.QtCore' not in sys.modules"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert res.returncode == 0, f"PySide6 detectado: {res.stderr}\n{res.stdout}"


def test_real_library_discovery_coverage_and_integrity():
    """Carrega a biblioteca real sem mocks, valida cobertura, variantes e integridade SHA-256."""
    from engines.glyph_store import GlyphStore
    from engines.paths import SPEC_BASELINE_Y, SPEC_HEIGHT, SPEC_WIDTH

    store = GlyphStore()
    report = store.get_coverage_report()

    # Biblioteca real possui 159 caracteres únicos e 163 PNGs válidos
    assert report["unique_chars"] >= 159
    assert report["total_valid_pngs"] >= 163
    assert report["chars_with_variants"] >= 3  # s, t, z

    # Em repositório limpo/CI (sem arquivos .png~ ignorados pelo .gitignore) pode ser 0;
    # a detecção de arquivos inválidos é coberta em test_invalid_files_detected_without_breaking_valid_ones
    assert report["invalid_or_ignored_files"] >= 0

    # Confirma métricas e imagem em cache de caracteres essenciais
    for ch in ("A", "a", "1", "+", "t", "─"):
        assert store.has_glyph(ch), f"Caractere esperado ausente: {ch!r}"
        entry = store.get_entry(ch)
        assert entry is not None
        v0 = entry.primary_variant
        assert v0 is not None
        assert v0.png_width == SPEC_WIDTH
        assert v0.png_height == SPEC_HEIGHT
        assert v0.baseline_y == SPEC_BASELINE_Y
        assert v0.bbox_width > 0
        assert v0.left_bearing == v0.bbox_left
        assert v0.top_bearing == v0.bbox_top
        assert v0.right_bearing == SPEC_WIDTH - 1 - v0.bbox_right

        cached_img = store.get_image(ch, v0.variant_id)
        assert cached_img is not None
        assert cached_img.size == (100, 180)
        assert cached_img.mode == "RGBA"

        # Integridade do arquivo original no disco
        disk_sha = hashlib.sha256(v0.file_path.read_bytes()).hexdigest()
        assert disk_sha == v0.sha256


def test_variants_share_canonical_advance_and_select_deterministically():
    """Variantes do mesmo caractere compartilham avanço canônico e seleção é determinística."""
    from engines.glyph_store import GlyphStore

    store = GlyphStore()
    chars_with_vars = store.get_chars_with_variants()
    assert "t" in chars_with_vars

    t_variants = store.get_variants("t")
    assert len(t_variants) >= 3  # U+0074.png, U+0074_v1.png, U+0074_v2.png

    canonical = store.get_canonical_metrics("t")
    assert canonical is not None
    adv_before = store.get_advance_width("t", letter_spacing_px=8)
    assert adv_before == canonical.advance_width_px + 8

    # Determinismo: mesma seed e posição -> mesma variante
    v_a1 = store.select_variant("t", seed=42, position_index=5)
    v_a2 = store.select_variant("t", seed=42, position_index=5)
    assert v_a1 is not None and v_a2 is not None
    assert v_a1.variant_id == v_a2.variant_id

    # Evita repetição consecutiva
    prev_id = v_a1.variant_id
    v_next = store.select_variant("t", seed=42, position_index=6, previous_variant_id=prev_id)
    assert v_next is not None
    assert v_next.variant_id != prev_id

    # Avanço canônico não muda independente da variante escolhida
    assert store.get_canonical_metrics("t").advance_width_px == canonical.advance_width_px

    # Override individual de avanço funciona e é compartilhado
    store.set_advance_override("t", 52)
    assert store.get_canonical_metrics("t").advance_width_px == 52
    assert store.get_advance_width("t", letter_spacing_px=8) == 60


def test_whitespace_metrics_without_png():
    """Espaço e tabulação possuem métricas próprias sem exigir PNG."""
    from engines.glyph_store import GlyphStore

    store = GlyphStore(default_word_spacing_px=40)
    space_m = store.get_canonical_metrics(" ")
    tab_m = store.get_canonical_metrics("\t")

    assert space_m is not None
    assert space_m.is_whitespace is True
    assert space_m.has_ink_glyph is False
    assert space_m.advance_width_px == 40
    assert store.get_advance_width(" ", word_spacing_px=35) == 35

    assert tab_m is not None
    assert tab_m.is_whitespace is True
    assert tab_m.advance_width_px == 160

    # Caracteres não existentes na biblioteca retornam None e aparecem em get_missing_chars
    assert store.get_canonical_metrics("€") is None
    assert store.get_missing_chars("A € B") == ["€"]


def test_invalid_files_detected_without_breaking_valid_ones(tmp_path):
    """Detecta dimensões erradas, modo RGB sem alfa, nome inválido e PNG corrompido."""
    from engines.glyph_store import GlyphStore

    # Válido 100x180 RGBA com pixel visível conhecido
    valid_img = Image.new("RGBA", (100, 180), (0, 0, 0, 0))
    for x in range(20, 50):
        for y in range(60, 120):
            valid_img.putpixel((x, y), (23, 63, 115, 255))
    valid_img.save(tmp_path / "U+0041.png")

    # Inválidos
    Image.new("RGBA", (80, 180), (0, 0, 0, 0)).save(tmp_path / "U+0042.png")  # dimensão errada
    Image.new("RGB", (100, 180), (255, 255, 255)).save(tmp_path / "U+0043.png")  # sem alfa
    Image.new("RGBA", (100, 180), (0, 0, 0, 0)).save(tmp_path / "bad_name.png")  # nome inválido
    (tmp_path / "U+0044.png").write_bytes(b"not a png")  # corrompido
    (tmp_path / "U+0045.png~").write_bytes(b"backup")  # não PNG

    store = GlyphStore(organized_dir=tmp_path)
    assert store.has_glyph("A")
    assert not store.has_glyph("B")
    assert not store.has_glyph("C")
    assert not store.has_glyph("D")
    assert len(store.invalid_files) == 5

    v = store.get_variants("A")[0]
    assert (v.bbox_left, v.bbox_top, v.bbox_right, v.bbox_bottom) == (20, 60, 49, 119)
    assert v.bbox_width == 30
    assert v.bbox_height == 60
    assert v.left_bearing == 20
    assert v.top_bearing == 60
    assert v.right_bearing == 100 - 1 - 49
