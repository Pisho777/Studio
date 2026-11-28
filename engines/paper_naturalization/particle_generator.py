#!/usr/bin/env python3
"""
PISHO STUDIO — FASE 3.9: PAPER NATURALIZATION — PARTICLE GENERATOR
Gera partículas discretas e fragmentos de fibra no papel.
"""

import numpy as np
from .noise_generator import generate_particle_mask


def apply_particle_variation(
    image: np.ndarray,
    seed: int,
    strength: float = 0.1,
    density: float = 0.02,
) -> np.ndarray:
    """
    Aplica partículas discretas e fragmentos de fibra ao papel.
    
    Adiciona pequenos pontos e fragmentos orgânicos típicos de papel reciclado.
    
    Args:
        image: Imagem RGBA ou RGB (H, W, C)
        seed: Semente para reproduzibilidade
        strength: Intensidade das partículas (0.0 = nenhum)
        density: Densidade de partículas (fração de pixels)
    
    Returns:
        Imagem com partículas aplicadas
    """
    if strength <= 0.0:
        return image.copy()

    h, w = image.shape[:2]
    particle_mask = generate_particle_mask((h, w), seed, density=density, strength=strength)

    result = image.copy().astype(np.float64)

    # Partículas são mais escuras que o papel (fragmentos de fibra)
    # Aplicar como subtração sutil nos canais de cor
    for c in range(min(3, image.shape[2] if image.ndim == 3 else 1)):
        if image.ndim == 3:
            result[:, :, c] *= (1.0 - particle_mask)
        else:
            result[:, :] *= (1.0 - particle_mask)

    result = np.clip(result, 0, 255)

    if image.dtype == np.uint8:
        result = result.astype(np.uint8)

    return result


def apply_particle_variation_light(
    image: np.ndarray,
    seed: int,
    strength: float = 0.1,
    density: float = 0.02,
) -> np.ndarray:
    """
    Aplica partículas mais claras (pontos de fibra exposta) ao papel.
    """
    if strength <= 0.0:
        return image.copy()

    h, w = image.shape[:2]
    particle_mask = generate_particle_mask((h, w), seed, density=density, strength=strength)

    result = image.copy().astype(np.float64)

    # Partículas claras aumentam levemente o brilho local
    for c in range(min(3, image.shape[2] if image.ndim == 3 else 1)):
        if image.ndim == 3:
            result[:, :, c] *= (1.0 + particle_mask * 0.5)
        else:
            result[:, :] *= (1.0 + particle_mask * 0.5)

    result = np.clip(result, 0, 255)

    if image.dtype == np.uint8:
        result = result.astype(np.uint8)

    return result