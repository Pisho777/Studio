#!/usr/bin/env python3
"""
PISHO STUDIO — INK COMPOSITOR (Composição final de tinta sobre papel)
Orquestra máscara de escrita + textura de pigmento + variação de cor/opacidade
para produzir escrita com aparência de caneta esferográfica.
"""

from pathlib import Path
from typing import Tuple, Optional, List, Dict, Any
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .ink_config import InkConfig, FONT_PATH, FONT_SIZE_PT, DPI, PAGE_W_MM, PAGE_H_MM
from .ink_mask import InkMask
from .ink_texture import InkTextureGenerator
from .ink_variation import InkVariation


class InkCompositor:
    """
    Compositor de tinta esferográfica sobre papel procedural.

    Separa o processo em:
    1. Máscara de escrita (contornos, antialiasing, posição).
    2. Camada de pigmento (cor, opacidade, textura interna).
    3. Composição sobre o papel base.

    Suporta 4 modos:
    - A: Controle (renderização simples, sem melhorias).
    - B: Azul escurecido + opacidade variável (96-100%).
    - C: Pigmento com textura (baixa + média frequência).
    - D: Pigmento completo (múltiplas escalas + variação intra-caractere).
    """

    def __init__(self, paper_image: Image.Image, config: InkConfig,
                 mode: str = "D", seed: Optional[int] = None):
        """
        Args:
            paper_image: Imagem base da folha procedural (RGBA).
            config: Configurações de tinta.
            mode: 'A', 'B', 'C' ou 'D'.
            seed: Semente para reproduzibilidade.
        """
        self.paper = paper_image.convert("RGBA")
        self.config = config
        self.mode = mode.upper()
        self.seed = seed if seed is not None else config.seed

        self.mask_engine = InkMask(
            font_path=FONT_PATH,
            font_size_pt=config.font_size_pt,
            dpi=DPI,
        )

        self.texture_engine = InkTextureGenerator(seed=self.seed)
        self.variation = InkVariation(seed=self.seed)

        # Dimensões
        self.page_w_px = self.paper.size[0]
        self.page_h_px = self.paper.size[1]
        self.scale_px_per_mm = DPI / 25.4

        # Contador de sementes para variações por caractere
        self._char_seed_counter = 0

    def _next_char_seed(self) -> int:
        """Retorna uma semente única para cada caractere."""
        self._char_seed_counter += 1
        return self.seed + self._char_seed_counter * 7919  # primo para boa dispersão

    def render_texto(self, texto: str,
                     margin_left_mm: float = 25.0,
                     margin_right_mm: float = 15.0,
                     margin_top_px: Optional[int] = None,
                     margin_bottom_px: Optional[int] = None,
                     line_spacing_px: int = 141,
                     start_line: int = 1,
                     end_line: int = 23) -> Image.Image:
        """
        Renderiza texto sobre a folha procedural respeitando a área de escrita.

        Args:
            texto: Texto a renderizar.
            margin_left_mm: Margem esquerda em mm.
            margin_right_mm: Margem direita em mm.
            margin_top_px: Margem superior em pixels (usa linha 1 se None).
            margin_bottom_px: Margem inferior em pixels (usa linha 23 se None).
            line_spacing_px: Espaçamento entre linhas em pixels (141 aprovado).
            start_line: Primeira linha a usar (1-indexed).
            end_line: Última linha a usar (1-indexed).

        Retorna:
            Imagem RGBA com a composição final.
        """
        # Calcular posições das linhas (geometria Fase 3.2/3.3)
        # Linha 1 em y=210, espaçamento 141px
        line_1_y = 210  # primeira pauta (aprovada)
        line_positions = {}
        for i in range(start_line, end_line + 1):
            line_positions[i] = line_1_y + (i - 1) * line_spacing_px

        # Margens laterais em pixels
        margin_left_px = int(margin_left_mm * self.scale_px_per_mm)
        margin_right_px = int(margin_right_mm * self.scale_px_per_mm)

        # Imagem de saída (cópia do papel)
        output = self.paper.copy()

        # Quebrar texto em linhas simples (por quebra explícita \n)
        text_lines = texto.split("\n")

        line_idx = 0
        for text_line in text_lines:
            if line_idx >= len(line_positions):
                break  # Não há mais linhas disponíveis

            line_num = start_line + line_idx
            y_baseline = line_positions[line_num]

            if text_line.strip():
                self._render_line(output, text_line, margin_left_px,
                                  margin_right_px, y_baseline)

            line_idx += 1

        return output

    def _render_line(self, output: Image.Image, line: str,
                     margin_left_px: int, margin_right_px: int,
                     y_baseline: int) -> None:
        """
        Renderiza uma única linha de texto sobre a imagem de saída.
        """
        draw = ImageDraw.Draw(output)

        x = margin_left_px
        max_x = self.page_w_px - margin_right_px

        # Dividir linha em palavras (preservando espaços)
        words = line.split(" ")
        for word_idx, word in enumerate(words):
            if not word:
                # Espaço: apenas avançar
                space_w = self.mask_engine.get_space_width_px(1.0)
                x += space_w
                continue

            # Calcular largura da palavra
            word_w = sum(
                self.mask_engine.get_char_advance_px(ch, 1.0)
                for ch in word if not ch.isspace()
            )

            # Verificar quebra de linha (não esperado para linhas curtas)
            if x + word_w > max_x:
                continue  # Pular palavra que não cabe (simplificado)

            # Variações por palavra (modo C e D)
            word_opacity = self.variation.char_opacity(
                self.config.opacity_min, self.config.opacity_max
            )
            word_color = self.config.ink_color
            if self.mode in ("C", "D") and self.config.inter_char_variation:
                word_color = self.variation.char_color_variation(
                    self.config.ink_color, self.config.hue_variation_pct
                )

            # Renderizar cada caractere da palavra
            char_x = x
            for ch in word:
                if ch.isspace():
                    char_w = self.mask_engine.get_char_advance_px(ch, 1.0)
                    char_x += char_w
                    continue

                # Variações individuais por caractere (modo B, C, D)
                char_opacity = word_opacity
                char_color = word_color

                if self.mode in ("B", "C", "D"):
                    char_opacity = self.variation.char_opacity(
                        self.config.opacity_min, self.config.opacity_max
                    )
                    if self.config.inter_char_variation:
                        char_color = self.variation.char_color_variation(
                            self.config.ink_color, self.config.hue_variation_pct
                        )

                char_seed = self._next_char_seed()

                # Renderizar máscara do caractere
                mask_img, cw, ch_h = self.mask_engine.render_char_mask(ch)

                # Aplicar textura (modos C e D)
                if self.mode in ("C", "D") and self.config.enable_texture:
                    texture = self.texture_engine.generate_texture(
                        (ch_h, cw),
                        low_freq=self.config.noise_low_freq,
                        med_freq=self.config.noise_med_freq,
                        high_freq=self.config.noise_high_freq,
                        seed=char_seed,
                    )

                    # Variação intra-caractere (modo D)
                    if self.mode == "D" and self.config.intra_char_variation:
                        intra_map = self.variation.intra_char_intensity_map(
                            cw, ch_h, seed=char_seed,
                            variation_strength=0.15,
                        )
                        texture = texture * intra_map

                    pigment = self.texture_engine.apply_texture_to_mask(
                        mask_img, texture, char_color, opacity=char_opacity
                    )
                else:
                    # Modo A e B: máscara simples com cor sólida
                    mask_arr = np.array(mask_img)
                    alpha = mask_arr[:, :, 3].astype(np.float64) / 255.0

                    pigment = np.zeros((ch_h, cw, 4), dtype=np.float64)
                    pigment[:, :, 0] = char_color[0]
                    pigment[:, :, 1] = char_color[1]
                    pigment[:, :, 2] = char_color[2]
                    pigment[:, :, 3] = alpha * 255.0 * char_opacity
                    pigment = Image.fromarray(pigment.astype(np.uint8), mode="RGBA")

                # Colar o pigmento sobre o papel
                # A posicao y da linha e a coordenada da pauta (baseline aproximada).
                # O topo do glifo e alinhado na posicao da linha (como na ttf_renderer).
                paste_x = int(char_x)
                paste_y = int(y_baseline)

                if 0 <= paste_x < self.page_w_px and 0 <= paste_y < self.page_h_px:
                    # Calcular região válida
                    region_x1 = max(0, paste_x)
                    region_y1 = max(0, paste_y)
                    region_x2 = min(self.page_w_px, paste_x + cw)
                    region_y2 = min(self.page_h_px, paste_y + ch_h)

                    if region_x2 > region_x1 and region_y2 > region_y1:
                        # Extrair região do papel
                        region = output.crop((region_x1, region_y1, region_x2, region_y2))

                        # Extrair região correspondente do pigmento
                        pig_x1 = region_x1 - paste_x
                        pig_y1 = region_y1 - paste_y
                        pig_x2 = pig_x1 + (region_x2 - region_x1)
                        pig_y2 = pig_y1 + (region_y2 - region_y1)
                        pig_region = pigment.crop((pig_x1, pig_y1, pig_x2, pig_y2))

                        # Compor com alpha
                        composed = Image.alpha_composite(region.convert("RGBA"), pig_region)
                        output.paste(composed, (region_x1, region_y1))

                char_x += self.mask_engine.get_char_advance_px(ch, 1.0)

            x = char_x + self.mask_engine.get_space_width_px(1.0)

    def save(self, image: Image.Image, path: Path, dpi: int = DPI) -> None:
        """Salva a imagem composta."""
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(str(path), dpi=(dpi, dpi))