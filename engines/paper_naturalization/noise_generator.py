#!/usr/bin/env python3
"""
PISHO STUDIO — PAPER NATURALIZATION NOISE GENERATOR (v2)
Gerador orgânico multi-escala (baixa e média frequência, fibras anisotrópicas
e micro-manchas suaves) sem aspecto de ruído digital.

Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

from typing import Optional, Tuple

import numpy as np
from PIL import Image, ImageFilter


def _upsample_field(
    grid: np.ndarray,
    target_shape: Tuple[int, int],
    blur_radius: float = 0.0,
) -> np.ndarray:
    """Faz upsampling bicúbico suave de uma grade pequena para target_shape (H, W)."""
    h, w = target_shape
    img = Image.fromarray(np.clip(grid * 255.0, 0, 255).astype(np.uint8), mode="L")
    up = img.resize((w, h), Image.Resampling.BICUBIC)
    if blur_radius > 0.0:
        up = up.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    return np.asarray(up, dtype=np.float64) / 255.0


def _fbm_low_freq(
    shape: Tuple[int, int],
    seed: int,
    base_cells: Tuple[int, int] = (5, 7),
    octaves: int = 4,
    persistence: float = 0.55,
    scale: float = 1.0,
) -> np.ndarray:
    """fBm verdadeiro de baixa frequência (grades pequenas -> upsampling bicúbico)."""
    h, w = shape
    acc = np.zeros((h, w), dtype=np.float64)
    amp = 1.0
    norm = 0.0
    cells_w, cells_h = base_cells

    for oct_idx in range(octaves):
        factor = (2 ** oct_idx) / max(0.3, scale)
        gw = max(3, min(w // 4, int(round(cells_w * factor))))
        gh = max(3, min(h // 4, int(round(cells_h * factor))))
        rng = np.random.default_rng(seed + oct_idx * 1013)
        grid = rng.random((gh, gw))
        field = _upsample_field(grid, shape)
        acc += field * amp
        norm += amp
        amp *= persistence

    out = acc / max(norm, 1e-8)
    # Centraliza média em 0.5 com amplitude normalizada
    mean = float(out.mean())
    std = float(out.std()) or 1.0
    normalized = 0.5 + (out - mean) / (std * 4.5)
    return np.clip(normalized, 0.0, 1.0)


def generate_tonal_noise(
    shape: Tuple[int, int],
    seed: int,
    scale: float = 1.0,
    strength: float = 0.05,
) -> np.ndarray:
    """Variação tonal suave e iluminação não uniforme em toda a folha."""
    if strength <= 0.0:
        return np.zeros(shape, dtype=np.float64)
    field = _fbm_low_freq(shape, seed, base_cells=(4, 5), octaves=3, persistence=0.6, scale=scale)
    return (field - 0.5) * 2.0 * strength


def generate_surface_noise(
    shape: Tuple[int, int],
    seed: int,
    scale: float = 1.0,
    strength: float = 0.04,
) -> np.ndarray:
    """Pequenas manchas irregulares e densidade não uniforme da polpa do papel."""
    if strength <= 0.0:
        return np.zeros(shape, dtype=np.float64)
    field = _fbm_low_freq(shape, seed + 17, base_cells=(12, 16), octaves=4, persistence=0.55, scale=scale)
    return (field - 0.5) * 2.0 * strength


def generate_fiber_noise(
    shape: Tuple[int, int],
    seed: int,
    scale: float = 1.0,
    strength: float = 0.035,
) -> np.ndarray:
    """Fibras orgânicas anisotrópicas (horizontal + vertical + diagonal suave)."""
    if strength <= 0.0:
        return np.zeros(shape, dtype=np.float64)
    h, w = shape
    rng1 = np.random.default_rng(seed + 31)
    rng2 = np.random.default_rng(seed + 79)

    # Fibras alongadas em duas direções cruzadas
    gh1 = max(8, min(h // 6, int(round(h / (28 * max(0.4, scale))))))
    gw1 = max(8, min(w // 12, int(round(w / (85 * max(0.4, scale))))))
    f1 = _upsample_field(rng1.random((gh1, gw1)), shape, blur_radius=0.8)

    gh2 = max(8, min(h // 12, int(round(h / (85 * max(0.4, scale))))))
    gw2 = max(8, min(w // 6, int(round(w / (28 * max(0.4, scale))))))
    f2 = _upsample_field(rng2.random((gh2, gw2)), shape, blur_radius=0.8)

    fibers = 0.5 * (f1 + f2)
    fibers = 0.5 + (fibers - float(fibers.mean())) / (max(float(fibers.std()), 1e-6) * 4.5)
    fibers = np.clip(fibers, 0.0, 1.0)
    return (fibers - 0.5) * 2.0 * strength


def generate_particle_mask(
    shape: Tuple[int, int],
    seed: int,
    density: float = 0.0003,
    strength: float = 0.03,
) -> np.ndarray:
    """Micro-imperfeições esparsas e suaves (nunca pontos digitais duros)."""
    if strength <= 0.0:
        return np.zeros(shape, dtype=np.float64)
    h, w = shape
    rng = np.random.default_rng(seed + 97)
    # Limita quantidade para permanecer discreto e orgânico
    num = min(2500, max(10, int(h * w * min(density, 0.00035))))
    ys = rng.integers(0, h, size=num)
    xs = rng.integers(0, w, size=num)
    vals = rng.uniform(0.35, 1.0, size=num) * strength

    raw = np.zeros((h, w), dtype=np.float64)
    raw[ys, xs] = vals
    img = Image.fromarray(np.clip(raw * 255.0 / max(strength, 1e-6), 0, 255).astype(np.uint8), mode="L")
    soft = img.filter(ImageFilter.GaussianBlur(radius=1.4))
    return (np.asarray(soft, dtype=np.float64) / 255.0) * strength


def generate_chromatic_variation(
    shape: Tuple[int, int],
    seed: int,
    strength: float = 0.02,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Variação cromática quente/fria muito sutil ao longo da folha."""
    if strength <= 0.0:
        z = np.zeros(shape, dtype=np.float64)
        return z, z, z
    r_f = (_fbm_low_freq(shape, seed + 211, base_cells=(4, 6), octaves=3) - 0.5) * 2.0 * strength
    g_f = (_fbm_low_freq(shape, seed + 313, base_cells=(4, 6), octaves=3) - 0.5) * 2.0 * (strength * 0.7)
    b_f = (_fbm_low_freq(shape, seed + 419, base_cells=(4, 6), octaves=3) - 0.5) * 2.0 * strength
    return r_f, g_f, b_f
