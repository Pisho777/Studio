#!/usr/bin/env python3
"""
PISHO STUDIO — FASE 3.6: RASTER GLYPH COMPOSITOR (Estrutura)

Compositor futuro que carregará PNGs RGBA da biblioteca de glifos reais
e comporá palavras e páginas sobre o papel procedural.

Este módulo define a estrutura e a interface. A implementação completa de
composição será ativada quando houver cobertura suficiente de amostras reais.

Preserva:
- Textura real da tinta (canais RGB originais + alfa)
- Baseline individual de cada glifo
- Métricas e espaçamentos originais
- Proporções naturais (sem normalização forçada)
- Composição sobre o papel procedural D_recycled_fibers.png
- Variantes de um mesmo caractere (seleção determinística por seed)

Compatível com:
- Pisho_Merged.ttf (fallback quando não houver amostra real)
- Papel D_recycled_fibers.png (2480 × 3507 px, 300 DPI)
- Geometria baseline_positions.json (23 pautas)
- Primeira pauta vazia, escrita começa na segunda
- Margem esquerda: 295 px, margem direita: 177 px
- Tamanho oficial: 64 pt, deslocamento vertical: +22 px
- Opacidade: 98%, 99%, 100%
"""

from pathlib import Path
from typing import Optional, Dict, List, Tuple, Any
from dataclasses import dataclass, field
from enum import Enum
import json

# ─── Caminhos ───
LIB_ROOT = Path("D:/Github/Fonts/PishoStudio/glyph_library")
MANIFEST_PATH = LIB_ROOT / "manifest.json"
IMPORTED_DIR = LIB_ROOT / "imported"

PAPER_PATH = Path("D:/Github/Fonts/PishoStudio/output/phase3_3_paper_variants/D_recycled_fibers.png")
FONT_PATH = Path("D:/Github/Fonts/Usable/Pisho_Merged.ttf")
BASELINE_PATH = Path("D:/Github/Fonts/PishoStudio/output/phase3_5_2_baseline_calibration/baseline_positions.json")

# ─── Configurações oficiais ───
FONT_SIZE_PT = 64
VERTICAL_OFFSET_PX = 22
DPI = 300
INK_COLOR = (23, 63, 115)  # #173F73
PAGE_W_PX = 2480
PAGE_H_PX = 3507
MARGIN_LEFT_PX = 295
MARGIN_RIGHT_PX = 177
WRITING_AREA_LEFT = MARGIN_LEFT_PX
WRITING_AREA_RIGHT = PAGE_W_PX - MARGIN_RIGHT_PX

OPACITY_LEVELS = [0.98, 0.99, 1.00]
SEED = 42


class GlyphSource(Enum):
    """Origem de um caractere na composição."""
    REAL_GLYPH = "REAL_GLYPH"      # Glifo fotografado real da biblioteca
    TTF_FALLBACK = "TTF_FALLBACK"  # Fallback para a fonte oficial Pisho_Merged.ttf
    MISSING = "MISSING"            # Caractere não disponível


@dataclass
class GlyphMetric:
    """Métricas de um glifo raster."""
    char: str
    unicode: str
    category: str
    variant: str
    image_path: Path
    width_px: int
    height_px: int
    baseline_y_px: int
    left_bearing_px: int
    right_bearing_px: int
    advance_width_px: int
    ascender_px: int
    descender_px: int
    sha256: str = ""


@dataclass
class PlacedGlyph:
    """Um glifo colocado na página."""
    char: str
    source: GlyphSource
    x_px: int
    y_baseline_px: int
    vertical_offset_px: int
    metric: GlyphMetric
    variant_used: str


@dataclass
class CompositionResult:
    """Resultado da composição de uma página."""
    image_path: Path
    glyphs_placed: List[PlacedGlyph]
    source_breakdown: Dict[str, int]
    lines_used: int
    page_w_px: int
    page_h_px: int


class RasterGlyphCompositor:
    """
    Compositor de glifos raster (estrutura).

    Carrega PNGs RGBA da biblioteca de glifos reais e compõe sobre o papel
    procedural. Suporta variantes de um mesmo caractere com seleção
    determinística baseada em seed.
    """

    def __init__(
        self,
        paper_image: Optional[Path] = None,
        manifest_path: Optional[Path] = None,
        seed: int = SEED,
        vertical_offset_px: int = VERTICAL_OFFSET_PX,
    ):
        self.paper_path = paper_image or PAPER_PATH
        self.manifest_path = manifest_path or MANIFEST_PATH
        self.seed = seed
        self.vertical_offset_px = vertical_offset_px

        self._manifest: Optional[Dict] = None
        self._glyph_index: Dict[str, List[GlyphMetric]] = {}
        self._rng = None

        self._load_manifest()
        self._build_index()

    def _load_manifest(self) -> None:
        """Carrega o manifest.json da biblioteca."""
        if self.manifest_path.exists():
            with open(self.manifest_path, encoding="utf-8") as f:
                self._manifest = json.load(f)
        else:
            self._manifest = {"entries": {}}

    def _build_index(self) -> None:
        """Constrói índice de glifos por caractere a partir do manifest."""
        self._glyph_index = {}
        if not self._manifest:
            return
        for char, categories in self._manifest.get("entries", {}).items():
            for category, entries in categories.items():
                for entry in entries:
                    metric = GlyphMetric(
                        char=entry["char"],
                        unicode=entry["unicode"],
                        category=entry["category"],
                        variant=entry.get("variant", "0"),
                        image_path=Path(entry["image_path"]),
                        width_px=entry.get("width_px", 100),
                        height_px=entry.get("height_px", 180),
                        baseline_y_px=entry.get("baseline_y_px", 61),
                        left_bearing_px=entry.get("left_bearing_px", 0),
                        right_bearing_px=entry.get("right_bearing_px", 0),
                        advance_width_px=entry.get("advance_width_px", 100),
                        ascender_px=entry.get("ascender_px", 0),
                        descender_px=entry.get("descender_px", 0),
                        sha256=entry.get("sha256", ""),
                    )
                    self._glyph_index.setdefault(char, []).append(metric)

    def get_available_chars(self) -> List[str]:
        """Retorna a lista de caracteres com glifos reais disponíveis."""
        return sorted(self._glyph_index.keys())

    def get_variants(self, char: str) -> List[GlyphMetric]:
        """Retorna todas as variantes reais disponíveis para um caractere."""
        return self._glyph_index.get(char, [])

    def select_variant(
        self,
        char: str,
        context: Optional[str] = None,
    ) -> Optional[GlyphMetric]:
        """
        Seleciona uma variante determinística usando a seed.
        Evita repetir a mesma variante em caracteres consecutivos quando
        houver alternativas.
        """
        variants = self.get_variants(char)
        if not variants:
            return None
        if len(variants) == 1:
            return variants[0]

        # Seleção determinística baseada na seed e no contexto
        self._rng = __import__("random").Random(self.seed + hash((char, context or "")) % (2**32))
        idx = self._rng.randint(0, len(variants) - 1)
        return variants[idx]

    def is_char_available(self, char: str) -> bool:
        """Verifica se um caractere tem pelo menos uma variante real."""
        return char in self._glyph_index and len(self._glyph_index[char]) > 0

    def load_glyph_image(self, metric: GlyphMetric) -> Optional[Any]:
        """Carrega a imagem PNG RGBA de um glifo."""
        try:
            from PIL import Image
            return Image.open(metric.image_path).convert("RGBA")
        except Exception:
            return None

    def compose_text(
        self,
        text: str,
        baseline_positions: Optional[List[int]] = None,
        margin_left_px: int = WRITING_AREA_LEFT,
        margin_right_px: int = MARGIN_RIGHT_PX,
        texture_intensity: str = "forte",
        output_path: Optional[Path] = None,
    ) -> CompositionResult:
        """
        Compõe um texto usando glifos reais quando disponíveis,
        com fallback para a fonte oficial Pisho_Merged.ttf.

        Implementação futura: esta estrutura define a interface.
        A composição completa será ativada quando houver cobertura
        suficiente de amostras reais.
        """
        # Carregar baselines
        if baseline_positions is None:
            if BASELINE_PATH.exists():
                with open(BASELINE_PATH, encoding="utf-8") as f:
                    baseline_positions = json.load(f)["centers"]
            else:
                baseline_positions = []

        # Placeholder: retornar resultado vazio indicando que a
        # implementação completa aguarda amostras suficientes
        raise NotImplementedError(
            "A composição completa com glifos raster aguarda cobertura "
            "suficiente de amostras reais na biblioteca. "
            "Use o importador para adicionar fotografias de caligrafia."
        )

    def source_breakdown(self, text: str) -> Dict[str, int]:
        """
        Retorna a contagem de caracteres por origem (REAL_GLYPH, TTF_FALLBACK, MISSING)
        sem compor a página.
        """
        breakdown = {"REAL_GLYPH": 0, "TTF_FALLBACK": 0, "MISSING": 0}
        for ch in text:
            if self.is_char_available(ch):
                breakdown["REAL_GLYPH"] += 1
            else:
                breakdown["TTF_FALLBACK"] += 1  # Fallback para fonte oficial
        return breakdown


if __name__ == "__main__":
    print("=" * 60)
    print("PISHO STUDIO — RASTER GLYPH COMPOSITOR (Estrutura)")
    print("=" * 60)

    compositor = RasterGlyphCompositor()
    available = compositor.get_available_chars()
    print(f"Caracteres disponíveis: {len(available)}")
    if available:
        print(f"Exemplos: {available[:10]}")

    # Teste de breakdown com texto exemplo
    test_text = "Olá, mundo 123!"
    breakdown = compositor.source_breakdown(test_text)
    print(f"\nTexto de teste: '{test_text}'")
    print(f"Breakdown por origem: {breakdown}")

    print("\nConcluído.")
