#!/usr/bin/env python3
"""
PISHO STUDIO — INK TEXTURE (Geração de ruído e irregularidades)
Cria padrões de ruído espacialmente correlacionados para simular
variações naturais na deposição de tinta esferográfica.
"""

from pathlib import Path
from typing import Tuple, Optional
import math

import numpy as np
from PIL import Image


def generate_value_noise(shape: Tuple[int, int], scale: float = 1.0,
                         seed: Optional[int] = None) -> np.ndarray:
    """
    Gera ruído de valor espacialmente correlacionado (value noise).

    Usa upsampling bilinear de uma grade aleatória pequena via PIL,
    evitando problemas de broadcasting do NumPy.

    Args:
        shape: (altura, largura) da saída.
        scale: Escala do ruído (maior = variações mais suaves).
        seed: Semente para reproduzibilidade.

    Retorna:
        Array numpy (H, W) com valores entre 0 e 1.
    """
    rng = np.random.default_rng(seed)
    h, w = shape

    # Grade de pontos de controle espaçados por `scale`
    cell_size = max(1, int(scale))
    nx = max(2, w // cell_size + 2)
    ny = max(2, h // cell_size + 2)

    # Valores aleatórios nos pontos de controle
    grid = rng.random((ny, nx)).astype(np.float32)

    # Upsampling bilinear via PIL (evita problemas de broadcasting)
    grid_img = Image.fromarray((grid * 255).astype(np.uint8), mode="L")
    grid_img = grid_img.resize((w, h), Image.BILINEAR)
    noise = np.array(grid_img).astype(np.float64) / 255.0

    return noise


def generate_fbm_noise(shape: Tuple[int, int], octaves: int = 4,
                       persistence: float = 0.5, lacunarity: float = 2.0,
                       seed: Optional[int] = None) -> np.ndarray:
    """
    Gera ruído fractal browniano (fBm) somando múltiplas oitavas de value noise.

    Produz variações orgânicas em múltiplas escalas.

    Args:
        shape: (altura, largura).
        octaves: Número de oitavas.
        persistence: Quanto cada oitava contribui (0-1).
        lacunarity: Aumento de frequência por oitava.
        seed: Semente para reproduzibilidade.

    Retorna:
        Array numpy (H, W) com valores entre 0 e 1.
    """
    rng = np.random.default_rng(seed)
    h, w = shape
    noise = np.zeros((h, w), dtype=np.float64)

    amplitude = 1.0
    frequency = 1.0
    max_value = 0.0

    for _ in range(octaves):
        cell_size = max(1, int(8 / frequency))
        octave_noise = generate_value_noise(
            shape, scale=cell_size, seed=int(rng.integers(0, 2**31))
        )
        noise += amplitude * octave_noise
        max_value += amplitude
        amplitude *= persistence
        frequency *= lacunarity

    # Normalizar para [0, 1]
    if max_value > 0:
        noise /= max_value

    return np.clip(noise, 0, 1)


# Production equivalent of the approved Phase 3.5.4 proof.  Its ``forte``
# profile deliberately uses 0.15 * 255 before channel weights: that is the
# executable reference that produced the accepted proof, despite the old report
# describing it as “±15”.  Reducing it to literal ±15 was the 3.5.5 regression.
_PROOF_VARIATION_PCT = {
    "solid": 0.0, "suave": 0.05, "media": 0.10, "medium": 0.10,
    "forte": 0.15, "strong": 0.15, "diagnostico": 0.25,
}


def generate_approved_additive_pigment(
    shape: Tuple[int, int], ink_color: Tuple[int, int, int],
    intensity: str = "media", seed: Optional[int] = 42,
) -> np.ndarray:
    """Generate the approved additive RGB field, independently of the mask."""
    h, w = shape
    try:
        var_pct = _PROOF_VARIATION_PCT[intensity.lower()]
    except KeyError as exc:
        raise ValueError(f"Unknown ink intensity: {intensity}") from exc
    s = 42 if seed is None else int(seed)
    low = generate_fbm_noise((h, w), octaves=3, persistence=0.5,
                             lacunarity=2.0, seed=s)
    med = generate_fbm_noise((h, w), octaves=4, persistence=0.4,
                             lacunarity=2.2, seed=s + 1)
    high = generate_value_noise((h, w), scale=2.0, seed=s + 2)
    texture = (0.03 * low + 0.02 * med + 0.01 * high) / 0.06
    additive = (texture - 0.5) * 2.0 * var_pct * 255.0
    pigment = np.empty((h, w, 3), dtype=np.float64)
    pigment[:, :, 0] = ink_color[0] + additive
    pigment[:, :, 1] = ink_color[1] + additive * 0.85
    pigment[:, :, 2] = ink_color[2] + additive * 0.60
    return np.clip(pigment, 0, 255).astype(np.uint8)


def generate_approved_opacity_map(
    shape: Tuple[int, int], intensity: str = "media", seed: Optional[int] = 43,
) -> np.ndarray:
    """Generate the separate 96–100% opacity field used by the proof."""
    if intensity.lower() == "solid":
        return np.ones(shape, dtype=np.float64)
    s = 43 if seed is None else int(seed)
    opacity_noise = generate_fbm_noise(
        shape, octaves=3, persistence=0.6, lacunarity=2.0, seed=s
    )
    return np.clip(0.96 + opacity_noise * 0.04, 0.96, 1.00)


class InkTextureGenerator:
    """
    Gera texturas de pigmento para aplicar dentro da máscara de escrita.

    Combina ruído de baixa, média e alta frequência para produzir
    irregularidades orgânicas na deposição da tinta.
    """

    def __init__(self, seed: Optional[int] = 42):
        self.seed = seed if seed is not None else 42
        self.rng = np.random.default_rng(self.seed)

    def generate_texture(self, shape: Tuple[int, int],
                         low_freq: float = 0.03,
                         med_freq: float = 0.02,
                         high_freq: float = 0.01,
                         seed: Optional[int] = None) -> np.ndarray:
        """
        Gera uma textura composta combinando múltiplas escalas de ruído.

        Args:
            shape: (altura, largura) da textura.
            low_freq: Intensidade do ruído de baixa frequência.
            med_freq: Intensidade do ruído de média frequência.
            high_freq: Intensidade do ruído fino.
            seed: Semente para esta textura específica.

        Retorna:
            Array numpy (H, W) com valores entre 0 e 1.
        """
        s = seed if seed is not None else self.rng.integers(0, 2**31)
        h, w = shape

        # Garantir dimensao mínima para evitar problemas com PIL resize
        min_h = max(h, 2)
        min_w = max(w, 2)
        work_shape = (min_h, min_w)

        # Ruído de baixa frequência: variações suaves de densidade
        low = generate_fbm_noise(
            work_shape, octaves=3, persistence=0.5, lacunarity=2.0, seed=s
        )

        # Ruído de média frequência: irregularidades locais
        med = generate_fbm_noise(
            work_shape, octaves=4, persistence=0.4, lacunarity=2.2, seed=int(s + 1)
        )

        # Ruído fino: pequenas variações de deposição
        high = generate_value_noise(
            work_shape, scale=2.0, seed=int(s + 2)
        )

        # Combinar com pesos controlados
        texture = (low_freq * low +
                   med_freq * med +
                   high_freq * high)

        # Normalizar para [0, 1] centrado em 0.5
        total = low_freq + med_freq + high_freq
        if total > 0:
            texture = texture / total * 0.5 + 0.5

        texture = np.clip(texture, 0, 1)

        # Redimensionar de volta para o shape original se necessário
        if (h, w) != work_shape:
            from PIL import Image as PILImage
            tex_img = PILImage.fromarray((texture * 255).astype(np.uint8), mode="L")
            tex_img = tex_img.resize((w, h), PILImage.BILINEAR)
            texture = np.array(tex_img).astype(np.float64) / 255.0

        return texture

    def apply_texture_to_mask(self, mask: Image.Image,
                              texture: np.ndarray,
                              ink_color: Tuple[int, int, int],
                              opacity: float = 1.0) -> Image.Image:
        """
        Aplica textura de pigmento exclusivamente dentro da máscara de tinta.

        A textura afeta apenas os pixels onde a máscara tem alpha > 0.
        Fora da máscara, o resultado é totalmente transparente.

        Args:
            mask: Máscara RGBA onde alpha é a intensidade do traço.
            texture: Array numpy (H, W) com valores 0-1.
            ink_color: Cor base da tinta (R, G, B).
            opacity: Opacidade global (0-1).

        Retorna:
            Imagem RGBA com pigmento texturizado dentro da máscara.
        """
        mask_arr = np.array(mask)
        h, w = mask_arr.shape[:2]

        # Garantir que textura seja 2D (remover dimensoes extras se houver)
        texture = np.squeeze(texture)
        if texture.ndim != 2:
            texture = texture.reshape(h, w)

        # Redimensionar textura se necessário
        if texture.shape != (h, w):
            tex_img = Image.fromarray((texture * 255).astype(np.uint8), mode="L")
            tex_img = tex_img.resize((w, h), Image.LANCZOS)
            texture = np.array(tex_img).astype(np.float64) / 255.0

        # Extrair alpha da máscara (intensidade do traço)
        alpha = mask_arr[:, :, 3].astype(np.float64) / 255.0

        # Criar camada de pigmento com cor base
        r, g, b = ink_color
        pigment = np.zeros((h, w, 4), dtype=np.float64)
        pigment[:, :, 0] = r
        pigment[:, :, 1] = g
        pigment[:, :, 2] = b

        # Aplicar textura como modulador de intensidade dentro da máscara
        intensity = texture * alpha  # Textura só onde há tinta

        pigment[:, :, 3] = intensity * 255.0 * opacity

        # Modular RGB levemente pela textura (variação de tonalidade)
        variation = 1.0 + (texture - 0.5) * 0.1  # ±5% de variação de cor
        pigment[:, :, 0] = np.clip(pigment[:, :, 0] * variation, 0, 255)
        pigment[:, :, 1] = np.clip(pigment[:, :, 1] * variation, 0, 255)
        pigment[:, :, 2] = np.clip(pigment[:, :, 2] * variation, 0, 255)

        return Image.fromarray(pigment.astype(np.uint8), mode="RGBA")
