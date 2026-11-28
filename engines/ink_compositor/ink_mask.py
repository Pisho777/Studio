#!/usr/bin/env python3
"""
PISHO STUDIO — INK MASK (Geração de máscaras de caracteres)
Renderiza cada caractere como máscara de escala de cinza preservando
contornos, espessura original e antialiasing.
"""

from pathlib import Path
from typing import Tuple, Optional
import math

from PIL import Image, ImageDraw, ImageFont

from .ink_config import InkConfig, FONT_PATH, FONT_SIZE_PT, MM_PER_PT


class InkMask:
    """
    Gera máscaras de escala de cinza para caracteres individuais.

    A máscara preserva:
    - Contornos do glifo.
    - Espessura original dos traços.
    - Antialiasing nas bordas.
    - Posição e dimensões.
    """

    def __init__(self, font_path: Path = FONT_PATH, font_size_pt: int = FONT_SIZE_PT,
                 dpi: int = 300):
        self.font_path = font_path
        self.font_size_pt = font_size_pt
        self.dpi = dpi
        self.font_px = int(font_size_pt * dpi / 72)

        # Carregar fonte PIL
        self.font = ImageFont.truetype(str(font_path), self.font_px)

        # Escala px por pt e mm
        self.scale_px_per_pt = dpi / 72.0
        self.scale_px_per_mm = dpi / 25.4

    def render_char_mask(self, char: str) -> Tuple[Image.Image, int, int]:
        """
        Renderiza um único caractere como máscara de escala de cinza (L mode).

        Retorna: (máscara RGBA onde alpha é a intensidade, largura, altura)
        O canal alpha contém os valores de antialiasing (0-255).
        """
        # Medir tamanho do caractere
        bbox = self.font.getbbox(char)
        char_w = bbox[2] - bbox[0]
        char_h = bbox[3] - bbox[1]

        # Padding para evitar cortes nas bordas
        pad = max(4, int(char_w * 0.15))
        canvas_w = char_w + pad * 2
        canvas_h = char_h + pad * 2

        # Criar imagem em escala de cinza (L) — 0 = transparente, 255 = opaco
        mask = Image.new("L", (canvas_w, canvas_h), 0)
        draw = ImageDraw.Draw(mask)

        # Desenhar caractere em branco (255) sobre fundo preto (0)
        text_x = pad - bbox[0]
        text_y = pad - bbox[1]
        draw.text((text_x, text_y), char, font=self.font, fill=255)

        # Converter para RGBA com alpha = intensidade da máscara
        mask_rgba = Image.new("RGBA", mask.size, (255, 255, 255, 0))
        mask_rgba.putalpha(mask)

        return mask_rgba, canvas_w, canvas_h

    def render_char_mask_with_spacing(self, char: str, scale: float = 1.0) -> Tuple[
        Image.Image, int, int, int, int
    ]:
        """
        Renderiza caractere com escala ajustada e retorna mais métricas.

        Retorna: (máscara RGBA, largura_px, altura_px, bearing_x, bearing_y)
        bearing_x/y = deslocamento da origem do glifo em relação à caixa.
        """
        font_px = max(1, int(self.font_size_pt * scale * self.scale_px_per_pt))
        temp_font = ImageFont.truetype(str(self.font_path), font_px)

        bbox = temp_font.getbbox(char)
        char_w = bbox[2] - bbox[0]
        char_h = bbox[3] - bbox[1]

        pad = max(4, int(char_w * 0.15))
        canvas_w = char_w + pad * 2
        canvas_h = char_h + pad * 2

        mask = Image.new("L", (canvas_w, canvas_h), 0)
        draw = ImageDraw.Draw(mask)

        text_x = pad - bbox[0]
        text_y = pad - bbox[1]
        draw.text((text_x, text_y), char, font=temp_font, fill=255)

        mask_rgba = Image.new("RGBA", mask.size, (255, 255, 255, 0))
        mask_rgba.putalpha(mask)

        return mask_rgba, canvas_w, canvas_h, -bbox[0], -bbox[1]

    def get_char_advance_px(self, char: str, scale: float = 1.0) -> int:
        """Avanço horizontal do caractere em pixels."""
        font_px = max(1, int(self.font_size_pt * scale * self.scale_px_per_pt))
        temp_font = ImageFont.truetype(str(self.font_path), font_px)
        bbox = temp_font.getbbox(char)
        return max(1, bbox[2] - bbox[0])

    def get_space_width_px(self, scale: float = 1.0) -> int:
        """Largura de um espaço em pixels."""
        return self.get_char_advance_px(" ", scale)
