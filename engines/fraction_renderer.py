#!/usr/bin/env python3
"""
PISHO STUDIO — FRACTION RENDERER (v2 / Integrado)
Compõe frações verdadeiramente verticais usando:
- Glifos reais do GlyphStore (incluindo divisor U+2500 real)
- Regra das duas pautas (T = P - D/2, numerador em T, denominador em P)
- Suporte recursivo a expressões matemáticas dentro de numerador e denominador
- Mesma geometria exata de LayoutMetricsCalculator

Zero dependências de Qt/PySide6 e zero caminhos absolutos hardcoded.
"""

from __future__ import annotations

from typing import Callable, Optional

from PIL import Image, ImageDraw

from engines.glyph_store import GlyphStore
from engines.layout_metrics import LayoutMetricsCalculator, MeasuredNode
from engines.paths import INK_COLOR


class FractionRenderer:
    """Renderizador de frações verticais em camada RGBA transparente."""

    DIVISOR_CHAR = "\u2500"  # ─
    DIVISOR_STROKE_CENTER_Y = 116

    def __init__(
        self,
        glyph_store: GlyphStore,
        metrics_calc: Optional[LayoutMetricsCalculator] = None,
    ):
        self.glyph_store = glyph_store
        self.metrics = metrics_calc or LayoutMetricsCalculator(glyph_store)

    def render_fraction(
        self,
        canvas: Image.Image,
        fraction_node: object,
        measured: MeasuredNode,
        x_left: int,
        baseline_y: int,
        render_sequence_fn: Callable[[Image.Image, list, object, int, int, float], None],
    ) -> None:
        """
        Compõe a fração vertical diretamente sobre `canvas` RGBA transparente.

        Args:
            canvas: Imagem RGBA destino.
            fraction_node: FractionNode com `numerator` e `denominator` (List[InlineNode]).
            measured: MeasuredNode calculado pelo LayoutMetricsCalculator.
            x_left: Coordenada X esquerda da caixa da fração.
            baseline_y: Coordenada Y da pauta inferior P.
            render_sequence_fn: Callback do RasterComposer para compor sublistas recursivas.
        """
        num_seq = measured.slot_a
        den_seq = measured.slot_b
        if num_seq is None or den_seq is None:
            return

        total_w = measured.width_px
        scale = measured.scale
        t_y = baseline_y + measured.divisor_y_offset_px  # T = P - D/2

        # 1. Numerador alinhado logo acima do traço divisor em T
        num_gap = max(2, int(round(8 * scale)))
        num_baseline_y = t_y - num_gap
        num_x = x_left + max(0, (total_w - num_seq.width_px) // 2)
        render_sequence_fn(canvas, fraction_node.numerator, num_seq, num_x, num_baseline_y, scale)

        # 2. Divisor real U+2500 com centro visual (Y=116 local) alinhado em T + 2px
        self._draw_divisor(canvas, x_left, total_w, t_y + int(round(2 * scale)), scale)

        # 3. Denominador alinhado na pauta real inferior P
        den_x = x_left + max(0, (total_w - den_seq.width_px) // 2)
        render_sequence_fn(canvas, fraction_node.denominator, den_seq, den_x, baseline_y, scale)

    def _draw_divisor(
        self,
        canvas: Image.Image,
        x_left: int,
        width_px: int,
        center_y: int,
        scale: float,
    ) -> None:
        div_img = self.glyph_store.get_image(self.DIVISOR_CHAR)
        if div_img is None:
            draw = ImageDraw.Draw(canvas)
            thickness = max(2, int(round(4 * scale)))
            draw.line(
                [(x_left, center_y), (x_left + width_px, center_y)],
                fill=(*INK_COLOR, 255),
                width=thickness,
            )
            return

        # Estica horizontalmente preservando a espessura vertical natural escalada
        new_w = max(1, int(width_px))
        new_h = max(1, int(round(div_img.height * scale)))
        scaled_div = div_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        stroke_y = int(round(self.DIVISOR_STROKE_CENTER_Y * scale))
        paste_y = center_y - stroke_y
        canvas.alpha_composite(scaled_div, dest=(int(x_left), int(paste_y)))
