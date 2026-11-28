#!/usr/bin/env python3
"""
PISHO STUDIO — FASE 3.9: PAPER NATURALIZATION — FIBER VARIATION
Variação de fibras do papel (textura orgânica de média frequência).
"""

import numpy as np
from .noise_generator import generate_fiber_noise


def apply_fiber_variation(
    image: np.ndarray,
    seed: int,
    strength: float = 0.1,
    scale: float = 1.0,
) -> np.ndarray:
    """
    Aplica variação de fibras ao papel.
    
    Simula diferenças na densidade e visibilidade das fibras de papel reciclado.
    
    Args:
        image: Imagem RGBA ou RGB (H, W, C)
        seed: Semente para reproduzibilidade
        strength: Intensidade da variação (0.0 = nenhum)
        scale: Escala do ruído
    
    Returns:
        Imagem com variação de fibras aplicada
    """
    if strength <= 0.0:
        return image.copy()

    h, w = image.shape[:2]
    fiber_field = generate_fiber_noise((h, w), seed, scale=scale, strength=strength)

    result = image.copy().astype(np.float64)

    # Aplicar variação como multiplicador sutil
    for c in range(min(3, image.shape[2] if image.ndim == 3 else 1)):
        if image.ndim == 3:
            result[:, :, c] *= (1.0 + fiber_field)
        else:
            result[:, :] *= (1.0 + fiber_field)

    result = np.clip(result, 0, 255)

    if image.dtype == np.uint8:
        result = result.astype(np.uint8)

    return result


def apply_fiber_variation_masked(
    image: np.ndarray,
    seed: int,
    strength: float = 0.1,
    scale: float = 1.0,
    mask: np.ndarray = None,
) -> np.ndarray:
    """
    Aplica variação de fibras com máscara opcional para evitar áreas específicas
    (como pautas e escrita).
    """
    if strength <= 0.0:
        return image.copy()

    h, w = image.shape[:2]
    fiber_field = generate_fiber_noise((h, w), seed, scale=scale, strength=strength)

    result = image.copy().astype(np.float64)

    if mask is not None:
        # Aplicar apenas onde a máscara permite
        mask_float = mask.astype(np.float64) / 255.0 if mask.max() > 1 else mask.astype(np.float64)
        for c in range(min(3, image.shape[2])):
            if image.ndim == 3:
                result[:, :, c] *= (1.0 + fiber_field * mask_float)

        result = np.clip(result, 0, 255)
    else:
        for c in range(min(3, image.shape[2])):
            if image.ndim == 3:
                result[:, :, c] *= (1.0 + fiber_field)
            else:
                result[:, :] *= (1.0 + fiber_field)
        result = np.clip(result, 0, 255)

    if image.dtype == np.uint8:
        result = result.astype(np.uint8)

    return result