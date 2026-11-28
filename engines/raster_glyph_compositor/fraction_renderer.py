#!/usr/bin/env python3
"""
PISHO STUDIO — FASE 3.12.3: FRACTION RENDERER (DUAS PAUTAS VERTICAIS)
Composição de frações usando pauta real + pauta intermediária (metade do intervalo).

Geometria:
- P = pauta real inferior (baseline_positions.json)
- D = distância entre pautas consecutivas (140 ou 141 px)
- T = P - D/2 = pauta intermediária
- Numerador: baseline = T
- Divisor U+2500: centro do traço (Y=116 local) = T
- Denominador: baseline = P
- Números: escala 100% (tamanho original)
"""

from pathlib import Path
from typing import Optional, Dict, List, Tuple, Any
from dataclasses import dataclass, field
import json
import random

from PIL import Image
import numpy as np

# ─── Caminhos ───
ORGANIZED_DIR = Path("D:/Github/Fonts/PishoStudio/glyph_library/input/Organizados")
PAPER_PATH = Path("D:/Github/Fonts/PishoStudio/output/phase3_3_paper_variants/D_recycled_fibers.png")
BASELINE_PATH = Path("D:/Github/Fonts/PishoStudio/output/phase3_5_2_baseline_calibration/baseline_positions.json")

# ─── Configurações oficiais ───
PAGE_W_PX = 2480
PAGE_H_PX = 3507
DPI = 300
MARGIN_LEFT_PX = 295
MARGIN_RIGHT_PX = 177
WRITING_AREA_LEFT = MARGIN_LEFT_PX
WRITING_AREA_RIGHT = PAGE_W_PX - MARGIN_RIGHT_PX
SPEC_BASELINE_Y = 119
SPEC_WIDTH = 100
SPEC_HEIGHT = 180

# ─── Parâmetros de fração (100% escala) ───
FRACTION_NUMBER_SCALE = 1.0        # 100% - tamanho original
DIVISOR_HORIZONTAL_SCALE = 1.0     # Divisor escala só horizontal
VERTICAL_GAP_PX = 0                # Gap extra (0 = usar fórmula exata)
LETTER_SPACING_PX = 4              # Espaçamento entre dígitos (em px escala original)
DIVISOR_EXTRA_WIDTH_PX = 10        # Margem lateral extra do divisor
DIVISOR_H_OFFSET_PX = 30           # Deslocamento horizontal do divisor para a direita


@dataclass
class GlyphMetric:
    """Métricas reais de um glifo carregado do PNG."""
    char: str
    unicode: str
    variant: int
    image: Image.Image
    image_path: Path
    bbox_left: int
    bbox_right: int
    bbox_top: int
    bbox_bottom: int
    bbox_width: int
    bbox_height: int
    left_bearing: int
    right_bearing: int
    center_x: float
    center_y: float
    stroke_center_y: Optional[float] = None  # Para U+2500


@dataclass
class ScaledGlyph:
    """Um glifo já escalado e pronto para composição."""
    char: str
    image: Image.Image
    bbox_width: int
    bbox_height: int
    bbox_left: int
    bbox_top: int
    scaled_baseline_y: int  # Onde Y=119 original cai na imagem escalada


@dataclass
class ComposedFraction:
    """Uma fração completamente composta e posicionada."""
    numerator_text: str
    denominator_text: str
    x_center: int
    pauta_y: int           # P = pauta real inferior
    distance_to_prev: int  # D = distância da pauta anterior
    scale: float
    # Posições calculadas
    intermediate_y: float = 0  # T = P - D/2
    numerator_glyphs: List[dict] = field(default_factory=list)
    divisor_glyph: Optional[dict] = None
    denominator_glyphs: List[dict] = field(default_factory=list)
    total_width: int = 0
    total_height: int = 0


class FractionRenderer:
    """
    Renderizador de frações - Fase 3.12.3 (Duas Pautas Verticais).

    - Numerador na pauta intermediária T = P - D/2
    - Divisor U+2500 com traço central em T
    - Denominador na pauta real P
    - Números em escala 100%
    - Posicionamento por BBox real
    """

    def __init__(
        self,
        organized_dir: Optional[Path] = None,
        paper_path: Optional[Path] = None,
        baseline_path: Optional[Path] = None,
        seed: int = 42,
        number_scale: float = FRACTION_NUMBER_SCALE,
    ):
        self.organized_dir = organized_dir or ORGANIZED_DIR
        self.paper_path = paper_path or PAPER_PATH
        self.baseline_path = baseline_path or BASELINE_PATH
        self.seed = seed
        self.number_scale = number_scale

        self._rng = random.Random(seed)

        self.glyph_metrics: Dict[str, List[GlyphMetric]] = {}
        self.pauta_centers: List[int] = []
        self.writing_centers: List[int] = []
        self.pauta_spacings: List[int] = []

        self._load_glyph_metrics()
        self._load_baselines()

    def _load_glyph_metrics(self) -> None:
        """Carrega e analisa TODOS os glifos da pasta Organizados/."""
        self.glyph_metrics = {}

        for png_file in sorted(self.organized_dir.glob("*.png")):
            stem = png_file.stem
            if "_v" in stem:
                unicode_part, variant_part = stem.split("_v")
                variant = int(variant_part)
            else:
                unicode_part = stem
                variant = 0

            if unicode_part.startswith("U+"):
                hex_val = unicode_part[2:].split("_")[0]
                char = chr(int(hex_val, 16))
            else:
                char = "?"

            img = Image.open(png_file).convert("RGBA")
            alpha = np.array(img.getchannel("A"))
            non_transparent = alpha > 0

            if np.any(non_transparent):
                ys, xs = np.where(non_transparent)
                left = int(xs.min())
                right = int(xs.max())
                top = int(ys.min())
                bottom = int(ys.max())
                bbox_width = right - left + 1
                bbox_height = bottom - top + 1
                left_bearing = left
                right_bearing = img.width - right - 1
                center_x = (left + right) / 2
                center_y = (top + bottom) / 2

                stroke_center_y = None
                if char == "─":
                    row_sums = np.sum(non_transparent, axis=1)
                    stroke_center_y = float(np.argmax(row_sums))
            else:
                left = right = top = bottom = 0
                bbox_width = bbox_height = 0
                left_bearing = right_bearing = 0
                center_x = center_y = 0
                stroke_center_y = None

            metric = GlyphMetric(
                char=char,
                unicode=unicode_part,
                variant=variant,
                image=img,
                image_path=png_file,
                bbox_left=left,
                bbox_right=right,
                bbox_top=top,
                bbox_bottom=bottom,
                bbox_width=bbox_width,
                bbox_height=bbox_height,
                left_bearing=left_bearing,
                right_bearing=right_bearing,
                center_x=center_x,
                center_y=center_y,
                stroke_center_y=stroke_center_y,
            )

            if char not in self.glyph_metrics:
                self.glyph_metrics[char] = []
            self.glyph_metrics[char].append(metric)

        print(f"Glyph metrics carregadas: {len(self.glyph_metrics)} caracteres")

    def _load_baselines(self) -> None:
        """Carrega pautas reais e espaçamentos."""
        with open(self.baseline_path, encoding="utf-8") as f:
            data = json.load(f)
        self.pauta_centers = data["centers"]
        self.pauta_spacings = data.get("spacings", [])
        self.writing_centers = self.pauta_centers[1:-1]  # sem boundaries

    def is_available(self, char: str) -> bool:
        return char in self.glyph_metrics and len(self.glyph_metrics[char]) > 0

    def get_metric(self, char: str, variant: int = 0) -> Optional[GlyphMetric]:
        if char not in self.glyph_metrics:
            return None
        variants = self.glyph_metrics[char]
        for v in variants:
            if v.variant == variant:
                return v
        return variants[0]

    def scale_glyph(self, metric: GlyphMetric, scale: float) -> ScaledGlyph:
        """Escala um glifo e recalcula métricas do BBox escalado."""
        base_img = metric.image
        new_w = max(1, int(base_img.width * scale))
        new_h = max(1, int(base_img.height * scale))
        scaled_img = base_img.resize((new_w, new_h), Image.LANCZOS)

        scaled_bbox_w = int(metric.bbox_width * scale)
        scaled_bbox_h = int(metric.bbox_height * scale)
        scaled_bbox_left = int(metric.bbox_left * scale)
        scaled_bbox_top = int(metric.bbox_top * scale)
        scaled_baseline_y = int(SPEC_BASELINE_Y * scale)

        return ScaledGlyph(
            char=metric.char,
            image=scaled_img,
            bbox_width=scaled_bbox_w,
            bbox_height=scaled_bbox_h,
            bbox_left=scaled_bbox_left,
            bbox_top=scaled_bbox_top,
            scaled_baseline_y=scaled_baseline_y,
        )

    def measure_text_width(self, text: str, scale: float) -> int:
        """Mede largura total de um texto na escala dada (usando BBox reais)."""
        total = 0
        for i, ch in enumerate(text):
            if not self.is_available(ch):
                total += int(SPEC_WIDTH * scale)
                continue
            metric = self.get_metric(ch)
            scaled = self.scale_glyph(metric, scale)
            total += scaled.bbox_width
            if i < len(text) - 1:
                total += int(LETTER_SPACING_PX * scale)
        return total

    def compose_fraction(
        self,
        numerator: str,
        denominator: str,
        x_center: int,
        pauta_index: int,
        scale: Optional[float] = None,
    ) -> ComposedFraction:
        """
        Compõe uma fração na pauta especificada.

        Args:
            numerator: Texto do numerador (ex: "125")
            denominator: Texto do denominador (ex: "256")
            x_center: Centro horizontal da fração na folha
            pauta_index: Índice da pauta REAL inferior (0-20 para writing_centers)
            scale: Escala dos números (padrão: self.number_scale = 1.0)

        Returns:
            ComposedFraction com todos os glifos posicionados
        """
        if scale is None:
            scale = self.number_scale

        # P = pauta real inferior
        P = self.writing_centers[pauta_index]
        # D = distância da pauta anterior
        D = self.pauta_spacings[pauta_index]  # spacings[i] = centers[i+1] - centers[i]
        # T = pauta intermediária
        T = P - D / 2.0

        # ─── 1. Preparar glifos do numerador (escala 100%) ───
        num_glyphs = []
        num_total_width = 0
        max_num_bbox_height = 0
        max_num_bbox_bottom = 0

        for i, ch in enumerate(numerator):
            if not self.is_available(ch):
                num_total_width += int(SPEC_WIDTH * scale)
                continue
            metric = self.get_metric(ch)
            scaled = self.scale_glyph(metric, scale)
            num_glyphs.append(scaled)
            num_total_width += scaled.bbox_width
            max_num_bbox_height = max(max_num_bbox_height, scaled.bbox_height)
            max_num_bbox_bottom = max(max_num_bbox_bottom, scaled.bbox_top + scaled.bbox_height)
            if i < len(numerator) - 1:
                num_total_width += int(LETTER_SPACING_PX * scale)

        # ─── 2. Preparar glifos do denominador ───
        den_glyphs = []
        den_total_width = 0
        max_den_bbox_height = 0
        min_den_bbox_top = 9999

        for i, ch in enumerate(denominator):
            if not self.is_available(ch):
                den_total_width += int(SPEC_WIDTH * scale)
                continue
            metric = self.get_metric(ch)
            scaled = self.scale_glyph(metric, scale)
            den_glyphs.append(scaled)
            den_total_width += scaled.bbox_width
            max_den_bbox_height = max(max_den_bbox_height, scaled.bbox_height)
            min_den_bbox_top = min(min_den_bbox_top, scaled.bbox_top)
            if i < len(denominator) - 1:
                den_total_width += int(LETTER_SPACING_PX * scale)

        # ─── 3. Divisor U+2500 ───
        div_metric = self.get_metric("─")
        if not div_metric or div_metric.stroke_center_y is None:
            raise ValueError("Divisor U+2500 não disponível ou sem stroke_center_y")

        content_width = max(num_total_width, den_total_width)
        divisor_target_width = content_width + DIVISOR_EXTRA_WIDTH_PX

        # Escalar divisor APENAS horizontalmente
        div_scale_x = divisor_target_width / div_metric.bbox_width
        div_scale_y = 1.0  # NÃO escalar verticalmente

        div_img = div_metric.image
        div_new_w = max(1, int(div_img.width * div_scale_x))
        div_new_h = div_img.height  # manter 180px original
        div_scaled = div_img.resize((div_new_w, div_new_h), Image.LANCZOS)

        # Centro do traço no divisor (horizontal escalou, vertical não)
        div_stroke_center_x = div_new_w / 2
        div_stroke_center_y = div_metric.stroke_center_y  # Y=116 original

        # ─── 4. Posicionamento Vertical (FÓRMULAS EXATAS) ───
        # Numerador: topo da imagem = T - 119
        numerator_img_top = T - SPEC_BASELINE_Y

        # Divisor: topo da imagem = T - 116 (centro do traço em T)
        divisor_img_top = T - div_stroke_center_y

        # Denominador: topo da imagem = P - 119
        denominator_img_top = P - SPEC_BASELINE_Y

        # ─── 5. Posicionamento Horizontal (Centralização) ───
        num_start_x = x_center - num_total_width // 2
        den_start_x = x_center - den_total_width // 2
        div_start_x = x_center - div_new_w // 2

        # ─── 6. Montar glifos posicionados ───
        composed = ComposedFraction(
            numerator_text=numerator,
            denominator_text=denominator,
            x_center=x_center,
            pauta_y=P,
            distance_to_prev=D,
            scale=scale,
            intermediate_y=T,
        )

        # Numerador - alinhar bottoms (base dos números na pauta intermediária T)
        for i, scaled in enumerate(num_glyphs):
            # A baseline do glifo escalado deve ficar em T
            # Topo da imagem = T - scaled_baseline_y
            glyph_y = T - scaled.scaled_baseline_y
            composed.numerator_glyphs.append({
                "char": scaled.char,
                "image": scaled.image,
                "x": int(num_start_x),
                "y": int(glyph_y),
                "width": scaled.image.width,
                "height": scaled.image.height,
            })
            num_start_x += scaled.bbox_width
            if i < len(num_glyphs) - 1:
                num_start_x += int(LETTER_SPACING_PX * scale)

        # Divisor - topo em T - 116
        composed.divisor_glyph = {
            "char": "─",
            "image": div_scaled,
            "x": int(div_start_x + DIVISOR_H_OFFSET_PX),
            "y": int(divisor_img_top),
            "width": div_new_w,
            "height": div_new_h,
        }

        # Denominador - baseline em P
        for i, scaled in enumerate(den_glyphs):
            glyph_y = P - scaled.scaled_baseline_y
            composed.denominator_glyphs.append({
                "char": scaled.char,
                "image": scaled.image,
                "x": int(den_start_x),
                "y": int(glyph_y),
                "width": scaled.image.width,
                "height": scaled.image.height,
            })
            den_start_x += scaled.bbox_width
            if i < len(den_glyphs) - 1:
                den_start_x += int(LETTER_SPACING_PX * scale)

        # Dimensões totais
        composed.total_width = max(num_total_width, den_total_width, div_new_w)
        # Altura: do topo do numerador até base do denominador
        num_top = min(g["y"] for g in composed.numerator_glyphs) if composed.numerator_glyphs else int(T)
        den_bottom = max(g["y"] + g["height"] for g in composed.denominator_glyphs) if composed.denominator_glyphs else int(P)
        composed.total_height = den_bottom - num_top

        return composed

    def render_fraction_to_layer(
        self,
        fraction: ComposedFraction,
        writing_layer: Image.Image,
    ) -> List[dict]:
        """Desenha uma fração composta na camada de escrita."""
        all_glyphs = []

        opacity_levels = [0.98, 0.99, 1.00]

        # Numerador
        for g in fraction.numerator_glyphs:
            img = g["image"]
            opacity = self._rng.choice(opacity_levels)
            if opacity < 1.0:
                alpha = img.getchannel("A")
                alpha = alpha.point(lambda a: int(a * opacity))
                img = img.copy()
                img.putalpha(alpha)

            writing_layer.paste(img, (g["x"], g["y"]), img)
            all_glyphs.append({**g, "role": "numerator"})

        # Divisor
        if fraction.divisor_glyph:
            g = fraction.divisor_glyph
            img = g["image"]
            opacity = self._rng.choice(opacity_levels)
            if opacity < 1.0:
                alpha = img.getchannel("A")
                alpha = alpha.point(lambda a: int(a * opacity))
                img = img.copy()
                img.putalpha(alpha)

            writing_layer.paste(img, (g["x"], g["y"]), img)
            all_glyphs.append({**g, "role": "divisor"})

        # Denominador
        for g in fraction.denominator_glyphs:
            img = g["image"]
            opacity = self._rng.choice(opacity_levels)
            if opacity < 1.0:
                alpha = img.getchannel("A")
                alpha = alpha.point(lambda a: int(a * opacity))
                img = img.copy()
                img.putalpha(alpha)

            writing_layer.paste(img, (g["x"], g["y"]), img)
            all_glyphs.append({**g, "role": "denominator"})

        return all_glyphs

    def render_text_on_baseline(
        self,
        text: str,
        x_start: int,
        baseline_y: int,
        scale: float = 1.0,
        writing_layer: Optional[Image.Image] = None,
    ) -> Tuple[List[dict], int]:
        """Renderiza texto simples na baseline especificada (operadores)."""
        glyphs = []
        x = x_start

        for ch in text:
            if ch == " ":
                x += int(40 * scale)
                continue

            if not self.is_available(ch):
                x += int(SPEC_WIDTH * scale)
                continue

            metric = self.get_metric(ch)
            scaled = self.scale_glyph(metric, scale)

            glyph_y = baseline_y - scaled.scaled_baseline_y

            glyph_data = {
                "char": ch,
                "image": scaled.image,
                "x": int(x),
                "y": int(glyph_y),
                "width": scaled.image.width,
                "height": scaled.image.height,
            }
            glyphs.append(glyph_data)

            if writing_layer:
                opacity = self._rng.choice([0.98, 0.99, 1.00])
                img = scaled.image
                if opacity < 1.0:
                    alpha = img.getchannel("A")
                    alpha = alpha.point(lambda a: int(a * opacity))
                    img = img.copy()
                    img.putalpha(alpha)
                writing_layer.paste(img, (glyph_data["x"], glyph_data["y"]), img)

            x += scaled.bbox_width + int(LETTER_SPACING_PX * scale)

        return glyphs, x - x_start


if __name__ == "__main__":
    print("=" * 60)
    print("PISHO STUDIO — FRACTION RENDERER (Fase 3.12.3 - Duas Pautas)")
    print("=" * 60)

    renderer = FractionRenderer(seed=42, number_scale=1.0)

    for ch in "0123456789─+-=×÷":
        status = "✅" if renderer.is_available(ch) else "❌"
        print(f"  {ch}: {status}")

    # Teste: 1/2 na primeira pauta de escrita (índice 0 = Y=351)
    pauta_idx = 0
    P = renderer.writing_centers[pauta_idx]
    D = renderer.pauta_spacings[pauta_idx]
    T = P - D / 2.0

    print(f"\nPauta {pauta_idx+1}: P={P}, D={D}, T={T}")
    print(f"  Numerador baseline (T): {T}")
    print(f"  Divisor traço em: {T}")
    print(f"  Denominador baseline (P): {P}")

    frac = renderer.compose_fraction("1", "2", x_center=1240, pauta_index=pauta_idx)
    print(f"\nFração 1/2 composta:")
    print(f"  Numerador: {len(frac.numerator_glyphs)} glifos")
    print(f"  Divisor: {'✅' if frac.divisor_glyph else '❌'}")
    print(f"  Denominador: {len(frac.denominator_glyphs)} glifos")
    print(f"  Largura total: {frac.total_width} px")
    print(f"  Altura total: {frac.total_height} px")
    print(f"  Pauta intermediária T: {frac.intermediate_y}")

    if frac.divisor_glyph:
        div = frac.divisor_glyph
        stroke_y = div["y"] + 116
        print(f"  Divisor topo Y: {div['y']}")
        print(f"  Centro do traço Y: {stroke_y} (T = {T}, diff = {stroke_y - T})")

    print("\n✅ FractionRenderer 3.12.3 inicializado.")