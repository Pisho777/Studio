#!/usr/bin/env python3
"""
PISHO STUDIO — FASE 3.9: PAPER NATURALIZATION — TONAL VARIATION
Variação de tonalidade (luminosidade) do papel.
"""

import numpy as np
from .noise_generator import generate_tonal_noise


def apply_tonal_variation(
    image: np.ndarray,
    seed: int,
    strength: float = 0.1,
    scale: float = 1.0,
) -> np.ndarray:
    """
    Aplica variação suave de tonalidade (luminosidade) ao papel.
    
    Args:
        image: Imagem RGBA ou RGB (H, W, C) ou (H, W)
        seed: Semente para reproduzibilidade
        strength: Intensidade da variação (0.0 = nenhum)
        scale: Escala do ruído
    
    Returns:
        Imagem com variação de tonalidade aplicada
    """
    if strength <= 0.0:
        return image.copy()

    h, w = image.shape[:2]
    tonal_field = generate_tonal_noise((h, w), seed, scale=scale, strength=strength)

    result = image.copy().astype(np.float64)

    # Aplicar variação como multiplicador na luminosidade
    # Apenas nos canais de cor, preservar alfa se existir
    for c in range(min(3, image.shape[2] if image.ndim == 3 else 1)):
        if image.ndim == 3:
            result[:, :, c] *= (1.0 + tonal_field)
        else:
            result[:, :] *= (1.0 + tonal_field)

    # Clip para manter valores válidos
    result = np.clip(result, 0, 255)

    if image.dtype == np.uint8:
        result = result.astype(np.uint8)

    return result


def apply_tonal_variation_to_grayscale(
    image: np.ndarray,
    seed: int,
    strength: float = 0.1,
    scale: float = 1.0,
) -> np.ndarray:
    """
    Aplica variação de tonalidade especificamente em imagem em tons de cinza.
    """
    return apply_tonal_variation(image, seed, strength, scale)