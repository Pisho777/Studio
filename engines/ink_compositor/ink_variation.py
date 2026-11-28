#!/usr/bin/env python3
"""
PISHO STUDIO — INK VARIATION (Variações por caractere e dentro do traço)
Implementa variações sutis de tonalidade, opacidade e densidade da tinta,
tanto entre caracteres quanto dentro de uma mesma letra.
"""

from typing import Tuple, Optional
import random

import numpy as np


class InkVariation:
    """
    Gerencia variações de tinta para composição realista.

    Fornece:
    - Variação entre caracteres (cada letra ligeiramente diferente).
    - Variação intra-caractere (mesma letra com trechos mais/menos intensos).
    - Controle de faixa de opacidade (96% a 100%).
    """

    def __init__(self, seed: Optional[int] = None):
        self.seed = seed if seed is not None else 42
        self.rng = random.Random(self.seed)

    def char_opacity(self, min_opacity: float = 0.96, max_opacity: float = 1.00) -> float:
        """
        Retorna opacidade para um caractere, dentro da faixa 96%-100%.
        """
        return self.rng.uniform(min_opacity, max_opacity)

    def char_color_variation(self, base_color: Tuple[int, int, int],
                             variation_pct: float = 0.015) -> Tuple[int, int, int]:
        """
        Aplica variação sutil de tonalidade à cor base de um caractere.

        Varia cada canal RGB independentemente por ±variation_pct.
        """
        r, g, b = base_color
        r_var = self.rng.uniform(-variation_pct, variation_pct)
        g_var = self.rng.uniform(-variation_pct, variation_pct)
        b_var = self.rng.uniform(-variation_pct, variation_pct)

        return (
            max(0, min(255, int(r * (1 + r_var)))),
            max(0, min(255, int(g * (1 + g_var)))),
            max(0, min(255, int(b * (1 + b_var)))),
        )

    def char_density_variation(self, base_density: float = 1.0,
                               variation_pct: float = 0.02) -> float:
        """
        Retorna um fator de densidade para um caractere (±variation_pct).
        """
        return base_density * self.rng.uniform(1 - variation_pct, 1 + variation_pct)

    def intra_char_intensity_map(self, width: int, height: int,
                                 seed: Optional[int] = None,
                                 variation_strength: float = 0.15) -> np.ndarray:
        """
        Gera um mapa de intensidade intra-caractere (0-1) para aplicar
        variações dentro de uma mesma letra.

        O mapa produz variações suaves ao longo do traçado da letra:
        - Regiões ligeiramente mais intensas.
        - Regiões ligeiramente mais claras.
        - Transições suaves, sem buracos ou manchas artificiais.

        Args:
            width: Largura da máscara.
            height: Altura da máscara.
            seed: Semente para este caractere específico.
            variation_strength: Força da variação (0-1).

        Retorna:
            Array numpy (H, W) com valores entre 0 e 1.
        """
        rng = np.random.default_rng(seed if seed is not None else self.rng.integers(0, 2**31))

        # Garantir dimensão mínima
        min_w = max(width, 2)
        min_h = max(height, 2)

        # Grade de pontos de controle
        cell_w = max(1, min_w // 4)
        cell_h = max(1, min_h // 4)
        nx = max(2, min_w // cell_w + 2)
        ny = max(2, min_h // cell_h + 2)

        grid = rng.random((ny, nx)).astype(np.float32)

        # Upsampling bilinear via PIL (evita problemas de broadcasting)
        from PIL import Image as PILImage
        grid_img = PILImage.fromarray((grid * 255).astype(np.uint8), mode="L")
        grid_img = grid_img.resize((min_w, min_h), PILImage.BILINEAR)
        noise = np.array(grid_img).astype(np.float64) / 255.0

        # Redimensionar de volta se necessário
        if (height, width) != (min_h, min_w):
            grid_img = PILImage.fromarray((noise * 255).astype(np.uint8), mode="L")
            grid_img = grid_img.resize((width, height), PILImage.BILINEAR)
            noise = np.array(grid_img).astype(np.float64) / 255.0

        # Mapear para [1 - strength, 1 + strength]
        intensity_map = 1.0 + (noise - 0.5) * 2 * variation_strength
        intensity_map = np.clip(intensity_map, 1.0 - variation_strength, 1.0 + variation_strength)

        return intensity_map

    def next_seed(self) -> int:
        """Retorna a próxima semente para uso em variações subsequentes."""
        return self.rng.randint(0, 2**31 - 1)