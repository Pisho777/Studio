#!/usr/bin/env python3
"""
PISHO STUDIO — TESTE A: TTF FONT RENDERER

Renderiza texto usando Pisho_Merged.ttf com variação por glifo:
- Pequena variação de escala (±1.5%)
- Pequena variação de posição horizontal e vertical
- Pequena variação de rotação (simulada via deslocamento)
- Variação discreta da tinta (luminosidade, opacidade)
- Baseline natural (wander)
- Preserva avanços horizontais e kerning da fonte

Saída: PNG de comparação.
"""

from pathlib import Path
from typing import Optional, List, Tuple, Dict, Any
import random
import re
import math
import io

from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter
from fontTools.ttLib import TTFont

# ─── Configurações ───
FONT_PATH = Path("D:/Github/Fonts/Usable/Pisho_Merged.ttf")
FONT_SIZE_PT = 36
LINE_SPACING_MM = 8
INK_COLOR = (23, 74, 139)  # #174A8B BIC Blue
PAPER_COLOR = (255, 254, 250)  # #FFFEFA
PAGE_W_MM = 210
PAGE_H_MM = 297
DPI = 300

MM_PER_PT = 25.4 / 72
PT_PER_MM = 72 / 25.4


class TTFGlyphRenderer:
    """
    Renderizador de fonte TTF com variação por glifo.
    Cada caractere é renderizado separadamente com pequenas variações
    de escala, posição, rotação (simulada) e tinta.
    Preserva avanços horizontais e kerning da fonte original.
    """

    def __init__(
        self,
        font_path: Path = FONT_PATH,
        font_size_pt: int = FONT_SIZE_PT,
        dpi: int = DPI,
        seed: Optional[int] = None,
    ):
        self.font_path = font_path
        self.font_size_pt = font_size_pt
        self.dpi = dpi
        self.rng = random.Random(seed)

        # Carregar fonte PIL para rasterização
        font_px = int(font_size_pt * dpi / 72)
        self.pil_font = ImageFont.truetype(str(font_path), font_px)

        # Carregar fonte fontTools para métricas
        self.ft_font = TTFont(str(font_path))
        self.cmap = self.ft_font.getBestCmap()
        self.upm = self.ft_font["head"].unitsPerEm

        # Converter tamanho pt para pixels na escala da imagem
        self.scale_px_per_pt = dpi / 72.0
        self.scale_px_per_mm = dpi / 25.4

        # Cache de larguras de caractere (em unidades da fonte)
        self._width_cache: Dict[str, int] = {}

    def get_char_width_units(self, char: str) -> int:
        """Largura de um caractere em unidades da fonte (UPM)."""
        if char in self._width_cache:
            return self._width_cache[char]

        glyph_name = self.cmap.get(ord(char))
        if glyph_name is None:
            # Espaço ou caractere não mapeado
            width = int(self.upm * 0.5)  # largura padrão aproximada
            self._width_cache[char] = width
            return width

        try:
            glyph_set = self.ft_font.getGlyphSet()
            glyph = glyph_set[glyph_name]
            width = glyph.width
        except Exception:
            width = int(self.upm * 0.5)

        self._width_cache[char] = width
        return width

    def get_char_width_px(self, char: str, scale: float = 1.0) -> int:
        """Largura de um caractere em pixels na renderização atual."""
        units = self.get_char_width_units(char)
        pt_width = units / self.upm * self.font_size_pt
        px_width = pt_width * self.scale_px_per_pt * scale
        return max(1, int(px_width))

    def render_char(
        self,
        char: str,
        scale: float = 1.0,
        offset_x_px: float = 0.0,
        offset_y_px: float = 0.0,
        rotation_deg: float = 0.0,
        ink_color: Optional[Tuple[int, int, int]] = None,
        opacity: float = 1.0,
    ) -> Tuple[Image.Image, int, int]:
        """
        Renderiza um único caractere com variações.

        Retorna: (imagem RGBA do caractere, largura_px, altura_px)
        """
        if ink_color is None:
            ink_color = INK_COLOR

        # Aplicar variação de cor (luminosidade)
        if ink_color == INK_COLOR:
            # Variação sutil de luminosidade ±3%
            lum_var = self.rng.uniform(-0.03, 0.03)
            ink_color = tuple(
                max(0, min(255, int(c * (1 + lum_var)))) for c in ink_color
            )

        # Renderizar caractere no PIL
        font_px = int(self.font_size_pt * scale * self.scale_px_per_pt)
        font_px = max(1, font_px)

        # Criar fonte temporária no tamanho ajustado
        temp_font = ImageFont.truetype(str(self.font_path), font_px)

        # Medir tamanho do caractere
        bbox = temp_font.getbbox(char)
        char_w = bbox[2] - bbox[0]
        char_h = bbox[3] - bbox[1]

        # Adicionar padding para rotação e deslocamento
        pad = max(4, int(char_w * 0.2))
        canvas_w = char_w + pad * 2
        canvas_h = char_h + pad * 2

        # Criar imagem transparente
        img = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Desenhar texto
        # O PIL desenha com a origem no topo-esquerdo da caixa de bounding
        text_x = pad - bbox[0]
        text_y = pad - bbox[1]

        # Aplicar opacidade
        r, g, b = ink_color
        a = int(255 * max(0.0, min(1.0, opacity)))
        draw.text((text_x, text_y), char, font=temp_font, fill=(r, g, b, a))

        # Aplicar deslocamento (offset já foi aplicado na posição do canvas)
        # A rotação é simulada via deslocamento sutil (PIL não rotaciona texto individual facilmente
        # sem perder qualidade; usamos rotação da imagem inteira se necessário)
        if abs(rotation_deg) > 0.01:
            img = img.rotate(
                rotation_deg,
                resample=Image.BICUBIC,
                expand=False,
                fillcolor=(0, 0, 0, 0),
                center=(canvas_w / 2, canvas_h / 2),
            )

        # Aplicar offset
        # O offset será aplicado ao colar na imagem principal

        return img, canvas_w, canvas_h


class TTFRenderer:
    """
    Renderizador completo de texto usando TTF com variação por glifo.
    """

    def __init__(
        self,
        font_path: Path = FONT_PATH,
        font_size_pt: int = FONT_SIZE_PT,
        dpi: int = DPI,
        seed: Optional[int] = None,
    ):
        self.renderer = TTFGlyphRenderer(font_path, font_size_pt, dpi, seed)
        self.rng = random.Random(seed)

    def _split_text_preserving_kerning(self, text: str) -> List[str]:
        """Divide texto em segmentos preservando espaçamento."""
        pattern = r"(\S+\s*)|(\s+)"
        segments = []
        for match in re.finditer(pattern, text):
            seg = match.group(0)
            if seg:
                segments.append(seg)
        return segments

    def render_text(
        self,
        text: str,
        page_w_mm: float = PAGE_W_MM,
        page_h_mm: float = PAGE_H_MM,
        margin_left_mm: float = 25,
        margin_right_mm: float = 15,
        margin_top_mm: float = 20,
        margin_bottom_mm: float = 20,
        line_spacing_mm: float = LINE_SPACING_MM,
        ink_color: Tuple[int, int, int] = INK_COLOR,
        paper_color: Tuple[int, int, int] = PAPER_COLOR,
        scale_variation: float = 0.015,
        offset_x_mm: float = 0.08,
        offset_y_mm: float = 0.06,
        rotation_deg: float = 0.15,
        opacity_min: float = 0.95,
        opacity_max: float = 1.00,
    ) -> Image.Image:
        """
        Renderiza texto completo com variação por glifo.

        Retorna: Imagem RGBA da página renderizada.
        """
        # Converter mm para pixels
        page_w_px = int(page_w_mm * self.renderer.scale_px_per_mm)
        page_h_px = int(page_h_mm * self.renderer.scale_px_per_mm)
        margin_left_px = int(margin_left_mm * self.renderer.scale_px_per_mm)
        margin_right_px = int(margin_right_mm * self.renderer.scale_px_per_mm)
        margin_top_px = int(margin_top_mm * self.renderer.scale_px_per_mm)
        margin_bottom_px = int(margin_bottom_mm * self.renderer.scale_px_per_mm)
        line_spacing_px = int(line_spacing_mm * self.renderer.scale_px_per_mm)

        # Criar imagem de fundo
        img = Image.new("RGBA", (page_w_px, page_h_px), paper_color + (255,))

        # Dividir texto em linhas (quebra automática)
        lines = self._wrap_text(text, page_w_px - margin_left_px - margin_right_px)

        y = margin_top_px
        for line in lines:
            if not line.strip():
                y += line_spacing_px
                continue

            # Renderizar segmento por segmento (palavra por palavra)
            segments = self._split_text_preserving_kerning(line)
            x = margin_left_px

            for seg in segments:
                if not seg.strip() and seg.isspace():
                    # Espaço: apenas avançar
                    space_w = self.renderer.get_char_width_px(" ", 1.0)
                    x += int(space_w * self.renderer.scale_px_per_pt / self.renderer.scale_px_per_pt)
                    continue

                # Variações por segmento (palavra)
                scale = 1.0 + self.rng.uniform(-scale_variation, scale_variation)
                seg_offset_x = self.rng.uniform(-offset_x_mm, offset_x_mm) * self.renderer.scale_px_per_mm
                seg_offset_y = self.rng.uniform(-offset_y_mm, offset_y_mm) * self.renderer.scale_px_per_mm
                seg_rotation = self.rng.uniform(-rotation_deg, rotation_deg)
                seg_opacity = self.rng.uniform(opacity_min, opacity_max)

                # Variação de tinta por segmento
                seg_ink = (
                    max(0, min(255, int(ink_color[0] * (1 + self.rng.uniform(-0.03, 0.03))))),
                    max(0, min(255, int(ink_color[1] * (1 + self.rng.uniform(-0.03, 0.03))))),
                    max(0, min(255, int(ink_color[2] * (1 + self.rng.uniform(-0.03, 0.03))))),
                )

                # Largura do segmento
                seg_w = sum(
                    self.renderer.get_char_width_px(ch, scale) for ch in seg if not ch.isspace()
                )

                # Verificar quebra de linha dentro do segmento
                if x + seg_w > page_w_px - margin_right_px:
                    y += line_spacing_px
                    if y > page_h_px - margin_bottom_px - int(self.renderer.font_size_pt * self.renderer.scale_px_per_pt * 0.35):
                        break  # Página cheia
                    x = margin_left_px

                # Renderizar cada caractere do segmento com variação individual
                char_x = x + seg_offset_x
                for ch in seg:
                    if ch.isspace():
                        char_w = self.renderer.get_char_width_px(ch, scale)
                        char_x += char_w
                        continue

                    # Variação individual por caractere
                    char_scale = scale * (1 + self.rng.uniform(-0.01, 0.01))
                    char_offset_x = self.rng.uniform(-0.04, 0.04) * self.renderer.scale_px_per_mm
                    char_offset_y = self.rng.uniform(-0.03, 0.03) * self.renderer.scale_px_per_mm
                    char_rotation = self.rng.uniform(-rotation_deg * 0.5, rotation_deg * 0.5)
                    char_opacity = self.rng.uniform(opacity_min, opacity_max)

                    char_img, cw, ch_h = self.renderer.render_char(
                        ch,
                        scale=char_scale,
                        offset_x_px=char_offset_x,
                        offset_y_px=char_offset_y,
                        rotation_deg=char_rotation,
                        ink_color=seg_ink,
                        opacity=char_opacity,
                    )

                    # Colar caractere na imagem principal
                    paste_x = int(char_x)
                    paste_y = int(y + char_offset_y)

                    if 0 <= paste_x < page_w_px and 0 <= paste_y < page_h_px:
                        # Colar com alpha
                        if paste_x + cw <= page_w_px and paste_y + ch_h <= page_h_px:
                            region = img.crop((paste_x, paste_y, paste_x + cw, paste_y + ch_h))
                            region = Image.alpha_composite(region, char_img)
                            img.paste(region, (paste_x, paste_y))
                        else:
                            # Colar parcial (caractere na borda)
                            img.paste(char_img, (paste_x, paste_y), char_img)

                    char_x += self.renderer.get_char_width_px(ch, char_scale)

                x = char_x

            y += line_spacing_px

        return img

    def _wrap_text(self, text: str, max_width_px: int) -> List[str]:
        """Quebra texto em linhas respeitando a largura máxima."""
        words = text.split(" ")
        lines = []
        current_line = ""

        for word in words:
            test_line = current_line + (" " if current_line else "") + word
            # Estimar largura da linha
            line_w = sum(
                self.renderer.get_char_width_px(ch, 1.0)
                for ch in test_line if not ch.isspace()
            )
            # Adicionar largura dos espaços
            space_w = self.renderer.get_char_width_px(" ", 1.0)
            line_w += test_line.count(" ") * space_w

            if line_w > max_width_px and current_line:
                lines.append(current_line)
                current_line = word
            else:
                current_line = test_line

        if current_line:
            lines.append(current_line)

        return lines


# ─── Demonstração ───
if __name__ == "__main__":
    output_dir = Path("D:/Github/Fonts/PishoStudio/output/test_a_ttf")
    output_dir.mkdir(parents=True, exist_ok=True)

    renderer = TTFRenderer(seed=42)

    texto = """Pisho Handwriting Studio — Teste A: TTF Font Renderer

Este teste demonstra a renderização individual de glifos usando a fonte
Pisho_Merged.ttf com variação por caractere.

Palavras com letras repetidas: mamada, pepino, laranja, livro, escola, sessão, sucesso.

Fundamentos Matematicos

A equacao fundamental segue uma distribuicao gaussiana:
u = 0,97    sigma = 0,015

Resolucao Passo a Passo

Dada a equacao linear: 3x - 7 = 2x + 5

Passo 1: Agrupar termos com x
3x - 2x = 5 + 7

Passo 2: Simplificar
x = 12

Conclusao

A fonte TTF sozinha tem limites: caracteres identicos se repetem exatamente,
sem a naturalidade de amostras manuscritas reais."""

    img = renderer.render_text(texto)
    output_path = output_dir / "test_a_ttf_renderer.png"
    img.save(output_path, dpi=(DPI, DPI))
    print(f"Teste A salvo em: {output_path}")
    print(f"Tamanho da imagem: {img.size[0]}x{img.size[1]} px")
    print(f"Tamanho físico: {img.size[0] * 25.4 / DPI:.1f} x {img.size[1] * 25.4 / DPI:.1f} mm")