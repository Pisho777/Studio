#!/usr/bin/env python3
"""
PISHO STUDIO — INK COMPOSITOR FIXED (v2)
Corrige os problemas da Fase 3.5:
1. Textura de tinta agora visível dentro dos caracteres
2. Alinhamento de baseline correto (texto repousa sobre as pautas)
3. Suporte a tamanhos maiores de fonte
"""

from pathlib import Path
from typing import Tuple, Optional, List, Dict, Any
import random
import json

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from engines.ink_compositor.ink_config import InkConfig, FONT_PATH, FONT_SIZE_PT, DPI, PAGE_W_MM, PAGE_H_MM
from engines.ink_compositor.ink_mask import InkMask
from engines.ink_compositor.ink_texture import (
    generate_approved_additive_pigment,
    generate_approved_opacity_map,
)


def generate_correlated_noise(shape: Tuple[int, int], scale: float = 1.0,
                              seed: Optional[int] = None) -> np.ndarray:
    """
    Gera ruído espacialmente correlacionado usando PIL bilinear upsampling.

    Evita problemas de broadcasting do NumPy com imagem pequena upsampled.
    """
    rng = np.random.default_rng(seed)
    h, w = shape

    cell_size = max(1, int(scale))
    nx = max(2, w // cell_size + 2)
    ny = max(2, h // cell_size + 2)

    grid = rng.random((ny, nx)).astype(np.float32)

    grid_img = Image.fromarray((grid * 255).astype(np.uint8), mode="L")
    grid_img = grid_img.resize((w, h), Image.BILINEAR)
    noise = np.array(grid_img).astype(np.float64) / 255.0

    return noise


def generate_fbm_noise(shape: Tuple[int, int], octaves: int = 4,
                       persistence: float = 0.5, lacunarity: float = 2.0,
                       seed: Optional[int] = None) -> np.ndarray:
    """
    Ruído fractal browniano (fBm) — variações orgânicas em múltiplas escalas.
    """
    rng = np.random.default_rng(seed)
    h, w = shape
    noise = np.zeros((h, w), dtype=np.float64)

    amplitude = 1.0
    frequency = 1.0
    max_value = 0.0

    for _ in range(octaves):
        cell_size = max(1, int(8 / frequency))
        octave_noise = generate_correlated_noise(
            shape, scale=cell_size, seed=int(rng.integers(0, 2**31))
        )
        noise += amplitude * octave_noise
        max_value += amplitude
        amplitude *= persistence
        frequency *= lacunarity

    if max_value > 0:
        noise /= max_value

    return np.clip(noise, 0, 1)


class FixedInkCompositor:
    """
    Compositor de tinta esferográfica com:
    - Alinhamento de baseline nas pautas (anchor='ls')
    - Textura de pigmento visível dentro dos traços
    - Suporte a tamanhos de fonte maiores
    - Deslocamento vertical aprovado (+22 px)
    """

    # Deslocamento vertical oficial aprovado (eixo Y positivo = para baixo)
    VERTICAL_OFFSET_PX = 22

    def __init__(self, paper_image: Image.Image, config: InkConfig,
                 mode: str = "D", seed: Optional[int] = None,
                 vertical_offset_px: Optional[int] = None):
        self.paper = paper_image.convert("RGBA")
        self.config = config
        self.mode = mode.upper()
        self.seed = seed if seed is not None else config.seed

        # Deslocamento vertical aprovado (padrão: +22 px)
        self.vertical_offset_px = vertical_offset_px if vertical_offset_px is not None else self.VERTICAL_OFFSET_PX

        self.mask_engine = InkMask(
            font_path=FONT_PATH,
            font_size_pt=config.font_size_pt,
            dpi=DPI,
        )

        self.rng = random.Random(self.seed)
        self._char_seed_counter = 0

        self.page_w_px = self.paper.size[0]
        self.page_h_px = self.paper.size[1]
        self.scale_px_per_mm = DPI / 25.4

    def _next_char_seed(self) -> int:
        self._char_seed_counter += 1
        return self.seed + self._char_seed_counter * 7919

    def render_text_mask(self, texto: str, baseline_positions: List[int],
                         margin_left_px: int) -> Image.Image:
        """Render all production text as one antialiased, page-size mask."""
        if len(baseline_positions) != 23:
            raise ValueError("Production composition requires 23 real baseline coordinates")
        mask = Image.new("L", (self.page_w_px, self.page_h_px), 0)
        draw = ImageDraw.Draw(mask)
        for index, line in enumerate(texto.split("\n")):
            if index >= len(baseline_positions):
                break
            if line.strip():
                draw.text((margin_left_px, baseline_positions[index]), line,
                          font=self.mask_engine.font, fill=255, anchor="ls")
        return mask

    def compose_mask(self, glyph_mask: Image.Image,
                     texture_intensity: str = "forte") -> Image.Image:
        """Apply the approved additive RGB pigment field exactly once.

        Final = Paper * (1 - M * O) + Pigment * (M * O).  Pigment is a
        complete RGB field, never an alpha texture, and paper alpha is retained
        to prevent a second masking pass during image compositing.
        """
        if glyph_mask.size != self.paper.size:
            raise ValueError("Glyph mask and paper must have identical dimensions")
        intensity = "solid" if self.mode == "A" else texture_intensity
        mask = np.asarray(glyph_mask.convert("L"), dtype=np.float64) / 255.0
        pigment = generate_approved_additive_pigment(
            (self.page_h_px, self.page_w_px), self.config.ink_color,
            intensity=intensity, seed=self.seed,
        ).astype(np.float64) / 255.0
        opacity = generate_approved_opacity_map(
            (self.page_h_px, self.page_w_px), intensity=intensity,
            seed=self.seed + 1,
        )
        coverage = mask * opacity
        paper = np.asarray(self.paper.convert("RGBA"), dtype=np.float64) / 255.0
        result = paper.copy()
        result[:, :, :3] = (
            paper[:, :, :3] * (1.0 - coverage[:, :, None])
            + pigment * coverage[:, :, None]
        )
        result[:, :, 3] = paper[:, :, 3]
        return Image.fromarray(np.clip(result * 255.0, 0, 255).astype(np.uint8), "RGBA")

    @staticmethod
    def apply_pigment_to_writing_layer(
        writing_rgba: Image.Image,
        ink_color: Tuple[int, int, int] = (23, 63, 115),
        intensity: str = "forte",
        seed: int = 42,
    ) -> Image.Image:
        """
        Aplica pigmentação oficial (#173F73) com textura interna dentro dos traços
        de uma camada de escrita RGBA transparente, preservando antialiasing,
        opacidade natural (98%-100%) e fundo transparente intacto (alpha == 0).
        """
        rgba = writing_rgba.convert("RGBA")
        arr = np.asarray(rgba).copy()
        h, w = arr.shape[:2]

        alpha = arr[:, :, 3].astype(np.float64)
        stroke_mask = alpha > 0
        if not np.any(stroke_mask):
            return rgba

        pigment = generate_approved_additive_pigment(
            (h, w), ink_color, intensity=intensity, seed=seed
        )
        opacity = generate_approved_opacity_map(
            (h, w), intensity=intensity, seed=seed + 1
        )
        opacity = np.clip(opacity, 0.98, 1.00)

        out = np.zeros_like(arr)
        out[:, :, :3] = np.where(stroke_mask[:, :, None], pigment, 0)
        out[:, :, 3] = np.where(
            stroke_mask,
            np.clip(np.round(alpha * opacity), 1, 255).astype(np.uint8),
            0,
        )
        return Image.fromarray(out, mode="RGBA")

    def _generate_ink_texture(self, shape: Tuple[int, int],
                              intensity: str = "medium",
                              seed: Optional[int] = None) -> np.ndarray:
        """
        Gera textura de pigmento com diferentes intensidades.

        Args:
            shape: (altura, largura) da textura.
            intensity: 'suave', 'media', 'forte'.
            seed: Semente.
        """
        s = seed if seed is not None else self._next_char_seed()
        h, w = shape

        # Parâmetros por intensidade
        if intensity == "suave":
            low_freq, med_freq, high_freq = 0.02, 0.01, 0.005
            variation_pct = 0.05
        elif intensity == "forte":
            low_freq, med_freq, high_freq = 0.06, 0.04, 0.02
            variation_pct = 0.15
        else:  # media
            low_freq, med_freq, high_freq = 0.03, 0.02, 0.01
            variation_pct = 0.08

        # Gerar componentes
        low = generate_fbm_noise(
            shape, octaves=3, persistence=0.5, lacunarity=2.0, seed=s
        )
        med = generate_fbm_noise(
            shape, octaves=4, persistence=0.4, lacunarity=2.2, seed=int(s + 1)
        )
        high = generate_correlated_noise(
            shape, scale=2.0, seed=int(s + 2)
        )

        total = low_freq + med_freq + high_freq
        if total > 0:
            texture = (low_freq * low + med_freq * med + high_freq * high) / total
        else:
            texture = 0.5 * np.ones(shape)

        # Centro em 0.5, varia ±variation_pct
        texture = 0.5 + (texture - 0.5) * 2 * variation_pct
        return np.clip(texture, 0, 1)

    def _apply_ink_texture_to_mask(self, mask: Image.Image,
                                   texture: np.ndarray,
                                   ink_color: Tuple[int, int, int],
                                   opacity: float) -> Image.Image:
        """
        Aplica textura de pigmento exclusivamente dentro da máscara de tinta.

        A textura afeta apenas os pixels onde alpha > 0.
        Fora da máscara, o resultado é totalmente transparente.
        """
        mask_arr = np.array(mask)
        h, w = mask_arr.shape[:2]

        # Garantir que textura seja 2D e do tamanho correto
        texture = np.squeeze(texture)
        if texture.ndim != 2:
            texture = texture.reshape(h, w)
        if texture.shape != (h, w):
            tex_img = Image.fromarray((texture * 255).astype(np.uint8), mode="L")
            tex_img = tex_img.resize((w, h), Image.LANCZOS)
            texture = np.array(tex_img).astype(np.float64) / 255.0

        # Alpha da máscara (intensidade do traço)
        alpha = mask_arr[:, :, 3].astype(np.float64) / 255.0

        # Pigmento com cor base
        r, g, b = ink_color
        pigment = np.zeros((h, w, 4), dtype=np.float64)
        pigment[:, :, 0] = r
        pigment[:, :, 1] = g
        pigment[:, :, 2] = b

        # Intensidade modulada por textura SOMENTE dentro da máscara
        intensity = texture * alpha

        pigment[:, :, 3] = intensity * 255.0 * opacity

        # Modular RGB levemente pela textura (variação de tonalidade)
        variation = 1.0 + (texture - 0.5) * 0.1  # ±5%
        pigment[:, :, 0] = np.clip(pigment[:, :, 0] * variation, 0, 255)
        pigment[:, :, 1] = np.clip(pigment[:, :, 1] * variation, 0, 255)
        pigment[:, :, 2] = np.clip(pigment[:, :, 2] * variation, 0, 255)

        return Image.fromarray(pigment.astype(np.uint8), mode="RGBA")

    def _render_char_with_texture(self, char: str,
                                  x_px: int, y_baseline: int,
                                  output: Image.Image,
                                  ink_color: Tuple[int, int, int],
                                  opacity: float,
                                  texture_intensity: str = "medium",
                                  char_seed: Optional[int] = None,
                                  vertical_offset_px: Optional[int] = None) -> int:
        """
        Renderiza um caractere com textura e retorna o avanço horizontal.
        """
        if char_seed is None:
            char_seed = self._next_char_seed()

        if vertical_offset_px is None:
            vertical_offset_px = self.vertical_offset_px

        # Renderizar máscara do caractere
        mask_img, cw, ch_h = self.mask_engine.render_char_mask(char)

        # Aplicar textura (modos B, C, D)
        if self.mode in ("B", "C", "D"):
            texture = self._generate_ink_texture(
                (ch_h, cw), intensity=texture_intensity, seed=char_seed
            )
            pigment = self._apply_ink_texture_to_mask(
                mask_img, texture, ink_color, opacity=opacity
            )
        else:
            # Modo A: cor sólida, sem textura
            mask_arr = np.array(mask_img)
            alpha = mask_arr[:, :, 3].astype(np.float64) / 255.0
            pigment = np.zeros((ch_h, cw, 4), dtype=np.float64)
            pigment[:, :, 0] = ink_color[0]
            pigment[:, :, 1] = ink_color[1]
            pigment[:, :, 2] = ink_color[2]
            pigment[:, :, 3] = alpha * 255.0 * opacity
            pigment = Image.fromarray(pigment.astype(np.uint8), mode="RGBA")

        # Posicionar: alinhar o fundo visível do glifo na baseline.
        # Cada máscara de caractere tem o preenchimento (padding) em torno do glifo,
        # então o fundo visível da tinta na máscara pode não estar na borda inferior
        # do canvas. Calculamos a posição exata do fundo de tinta para colar
        # de modo que fique alinhado com y_baseline na página de saída.
        mask_arr = np.array(mask_img.convert("RGBA"))
        alpha_channel = mask_arr[:, :, 3]
        ink_ys, _ = np.where(alpha_channel > 0)
        if len(ink_ys) > 0:
            ink_bottom_on_canvas = int(ink_ys.max())
        else:
            ink_bottom_on_canvas = ch_h - 1

        # Colar de modo que o fundo da tinta fique na baseline da pauta,
        # aplicando o deslocamento vertical aprovado (eixo Y positivo = para baixo)
        paste_x = int(x_px)
        paste_y = int(y_baseline - ink_bottom_on_canvas + vertical_offset_px)

        # Colar o pigmento sobre o papel
        if 0 <= paste_x < self.page_w_px and 0 <= paste_y + ch_h > 0 and paste_y < self.page_h_px:
            region_x1 = max(0, paste_x)
            region_y1 = max(0, paste_y)
            region_x2 = min(self.page_w_px, paste_x + cw)
            region_y2 = min(self.page_h_px, paste_y + ch_h)

            if region_x2 > region_x1 and region_y2 > region_y1:
                region = output.crop((region_x1, region_y1, region_x2, region_y2))
                pig_x1 = region_x1 - paste_x
                pig_y1 = region_y1 - paste_y
                pig_x2 = pig_x1 + (region_x2 - region_x1)
                pig_y2 = pig_y1 + (region_y2 - region_y1)
                pig_region = pigment.crop((pig_x1, pig_y1, pig_x2, pig_y2))

                composed = Image.alpha_composite(region.convert("RGBA"), pig_region)
                output.paste(composed, (region_x1, region_y1))

        # Avanço horizontal
        advance = self.mask_engine.get_char_advance_px(char, 1.0)
        return advance

    def render_texto(self, texto: str,
                     margin_left_mm: float = 25.0,
                     margin_right_mm: float = 15.0,
                     line_spacing_px: int = 141,
                     start_line: int = 2,
                     end_line: int = 23,
                     texture_intensity: str = "forte",
                     baseline_positions: Optional[List[int]] = None,
                     vertical_offset_px: Optional[int] = None) -> Image.Image:
        """
        Renderiza texto sobre a folha com margens virtuais e quebra automática de linha.

        A primeira pauta (baseline_positions[0], Y=210) é reservada e permanece vazia.
        A escrita começa na segunda pauta (baseline_positions[1], Y=351).

        Cada linha lógica (separada por \n) é quebrada em palavras que respeitam
        writing_area_left e writing_area_right. Cada linha visual resultante ocupa
        uma baseline consecutiva das 23 pautas oficiais.

        Args:
            texto: Texto a renderizar.
            margin_left_mm: Margem esquerda virtual em mm (25 mm aprovado).
            margin_right_mm: Margem direita virtual em mm (15 mm aprovado).
            line_spacing_px: Espaçamento entre linhas (141 aprovado).
            start_line: Primeira linha de escrita (1-indexado, começa em 2 porque a linha 1 é reservada).
            end_line: Última linha de escrita (1-indexado).
            texture_intensity: 'suave', 'media', 'forte'.
            baseline_positions: Lista de 23 coordenadas Y das baselines.
            vertical_offset_px: Deslocamento vertical em px (padrão: VERTICAL_OFFSET_PX = 22).

        Retorna:
            Imagem RGBA com a composição final (margens virtuais não aparecem).
        """
        margin_left_px = int(margin_left_mm * self.scale_px_per_mm)
        margin_right_px = int(margin_right_mm * self.scale_px_per_mm)

        # Área virtual de escrita (invisível na saída final)
        writing_area_left = margin_left_px
        writing_area_right = self.page_w_px - margin_right_px
        writing_area_width = writing_area_right - writing_area_left

        if baseline_positions is None:
            baseline_path = Path("output/phase3_5_2_baseline_calibration/baseline_positions.json")
            with baseline_path.open(encoding="utf-8") as source:
                baseline_positions = json.load(source)["centers"]
        if len(baseline_positions) != 23:
            raise ValueError("Expected exactly 23 baseline coordinates")

        if vertical_offset_px is None:
            vertical_offset_px = self.vertical_offset_px

        output = self.paper.copy()

        # Dividir texto em parágrafos por quebra manual de linha
        paragraphs = texto.split("\n")

        # baseline_positions[0] é a primeira pauta reservada (Y=210), sem escrita.
        # A escrita começa no índice 1 (segunda pauta, Y=351).
        # start_line é 1-indexado: start_line=2 significa "começar na linha 2/23"
        # que corresponde a baseline_positions[1] (índice 0-based = 1).
        baseline_index = start_line - 1  # índice 0-based; start_line=2 → índice 1
        max_baseline_index = end_line - 1  # inclusivo, índice 0-based

        for para in paragraphs:
            # Quebra automática de linha por palavra
            words = para.split(" ")
            line_words: List[str] = []
            line_width = 0

            def flush_line() -> None:
                nonlocal baseline_index, line_words, line_width
                if not line_words:
                    return
                if baseline_index > max_baseline_index:
                    raise ValueError(
                        "Conteúdo excede as 23 pautas disponíveis. "
                        "Reduza o texto ou crie outra página."
                    )
                line_text = " ".join(line_words)
                self._render_line(
                    output, line_text, writing_area_left, margin_right_px,
                    baseline_positions[baseline_index], texture_intensity,
                )
                baseline_index += 1
                line_words = []
                line_width = 0

            for word in words:
                if word == "":
                    # Espaço múltiplo - tratar como separador
                    continue

                word_w = sum(
                    self.mask_engine.get_char_advance_px(ch, 1.0)
                    for ch in word if not ch.isspace()
                )
                space_w = self.mask_engine.get_space_width_px(1.0) if line_words else 0

                if line_width + space_w + word_w > writing_area_width:
                    # Palavra não cabe na linha atual — encerrar linha e iniciar nova
                    flush_line()
                    # Se a palavra sozinha não cabe na largura útil, forçar mesmo assim
                    # (evita loop infinito com palavras compridas)
                    if word_w > writing_area_width:
                        line_words = [word]
                        line_width = word_w
                        flush_line()
                    else:
                        line_words = [word]
                        line_width = word_w
                else:
                    if line_words:
                        line_width += space_w
                    line_words.append(word)
                    line_width += word_w

            # Enviar palavras restantes do parágrafo
            flush_line()

            # Quebra manual de linha também consome uma pauta (linha em branco)
            if para == "" and baseline_index <= max_baseline_index:
                baseline_index += 1

        return output

    def _render_line(self, output: Image.Image, line: str,
                     margin_left_px: int, margin_right_px: int,
                     y_baseline: int, texture_intensity: str = "medium",
                     vertical_offset_px: Optional[int] = None) -> None:
        """Renderiza uma única linha com baseline na coordenada da pauta."""
        if vertical_offset_px is None:
            vertical_offset_px = self.vertical_offset_px

        x = margin_left_px
        max_x = self.page_w_px - margin_right_px

        words = line.split(" ")
        for word in words:
            if not word:
                space_w = self.mask_engine.get_space_width_px(1.0)
                x += space_w
                continue

            word_w = sum(
                self.mask_engine.get_char_advance_px(ch, 1.0)
                for ch in word if not ch.isspace()
            )

            if x + word_w > max_x:
                continue

            # Variações por palavra (modos B, C, D)
            word_opacity = self.rng.uniform(
                self.config.opacity_min, self.config.opacity_max
            )
            word_color = self.config.ink_color
            if self.mode in ("C", "D") and self.config.inter_char_variation:
                r_var = self.rng.uniform(-self.config.hue_variation_pct,
                                         self.config.hue_variation_pct)
                g_var = self.rng.uniform(-self.config.hue_variation_pct,
                                         self.config.hue_variation_pct)
                b_var = self.rng.uniform(-self.config.hue_variation_pct,
                                         self.config.hue_variation_pct)
                word_color = (
                    max(0, min(255, int(self.config.ink_color[0] * (1 + r_var)))),
                    max(0, min(255, int(self.config.ink_color[1] * (1 + g_var)))),
                    max(0, min(255, int(self.config.ink_color[2] * (1 + b_var)))),
                )

            char_x = x
            for ch in word:
                if ch.isspace():
                    char_w = self.mask_engine.get_char_advance_px(ch, 1.0)
                    char_x += char_w
                    continue

                char_opacity = word_opacity
                char_color = word_color

                if self.mode in ("B", "C", "D"):
                    char_opacity = self.rng.uniform(
                        self.config.opacity_min, self.config.opacity_max
                    )
                    if self.config.inter_char_variation:
                        r_var = self.rng.uniform(
                            -self.config.hue_variation_pct,
                            self.config.hue_variation_pct
                        )
                        g_var = self.rng.uniform(
                            -self.config.hue_variation_pct,
                            self.config.hue_variation_pct
                        )
                        b_var = self.rng.uniform(
                            -self.config.hue_variation_pct,
                            self.config.hue_variation_pct
                        )
                        char_color = (
                            max(0, min(255, int(self.config.ink_color[0] * (1 + r_var)))),
                            max(0, min(255, int(self.config.ink_color[1] * (1 + g_var)))),
                            max(0, min(255, int(self.config.ink_color[2] * (1 + b_var)))),
                        )

                char_seed = self._next_char_seed()
                char_x += self._render_char_with_texture(
                    ch, char_x, y_baseline, output, char_color,
                    opacity=char_opacity,
                    texture_intensity=texture_intensity,
                    char_seed=char_seed,
                    vertical_offset_px=vertical_offset_px,
                )

            x = char_x + self.mask_engine.get_space_width_px(1.0)

    def save(self, image: Image.Image, path: Path, dpi: int = DPI) -> None:
        """Salva a imagem composta."""
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(str(path), dpi=(dpi, dpi))
