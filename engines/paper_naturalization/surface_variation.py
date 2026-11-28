#!/usr/bin/env python3
"""
PISHO STUDIO — FASE 3.9: PAPER NATURALIZATION — SURFACE VARIATION
Variação de superfície do papel (baixa frequência, grandes áreas).
"""

import numpy as np
from .noise_generator import generate_surface_noise


def apply_surface_variation(
    image: np.ndarray,
    seed: int,
    strength: float = 0.1,
    scale: float = 1.0,
) -> np.ndarray:
    """
    Aplica variação de superfície ao papel.
    
    Simula diferenças de textura em larga escala, típicas de papel reciclado
    com diferentes densidades de fibras em áreas distintas.
    
    Args:
        image: Imagem RGBA ou RGB (H, W, C)
        seed: Semente para reproduzibilidade
        strength: Intensidade da variação (0.0 = nenhum)
        scale: Escala do ruído
    
    Returns:
        Imagem com variação de superfície aplicada
    """
    if strength <= 0.0:
        return image.copy()

    h, w = image.shape[:2]
    surface_field = generate_surface_noise((h, w), seed, scale=scale, strength=strength)

    result = image.copy().astype(np.float64)

    # Aplicar como multiplicador suave
    for c in range(min(3, image.shape[2] if image.ndim == 3 else 1)):
        if image.ndim == 3:
            result[:, :, c] *= (1.0 + surface_field)
        else:
            result[:, :] *= (1.0 + surface_field)

    result = np.clip(result, 0, 255)

    if image.dtype == np.uint8:
        result = result.astype(np.uint8)

    return result