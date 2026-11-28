#!/usr/bin/env python3
"""
PISHO STUDIO — PAPER NATURALIZATION ENGINE CONFIG (v2)
Configurações centrais e perfis de naturalização do papel oficial.
Sem caminhos absolutos hardcoded e sem dependência de PySide6.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

from engines.paths import (
    DEFAULT_SEED,
    DPI,
    INK_COLOR,
    MARGIN_LEFT_PX,
    MARGIN_RIGHT_PX,
    OPACITY_LEVELS,
    PAGE_H_PX,
    PAGE_W_PX,
    WRITING_AREA_LEFT,
    WRITING_AREA_RIGHT,
    get_baseline_path,
    get_paper_path,
)

# Compatibilidade com constantes de módulo (avaliadas via engines.paths)
PAPER_PATH: Path = get_paper_path()
BASELINE_PATH: Path = get_baseline_path()
NUM_PAUTAS = 23
FIRST_PAUTA_Y = 210
LAST_PAUTA_Y = 3297


@dataclass(frozen=True)
class PaperNaturalizationConfig:
    """Configuração individual de um perfil de naturalização orgânica."""
    name: str
    tonal_variation_strength: float = 0.0
    fiber_variation_strength: float = 0.0
    particle_variation_strength: float = 0.0
    surface_variation_strength: float = 0.0
    chromatic_variation_strength: float = 0.0
    noise_scale: float = 1.0
    effect_opacity: float = 0.0


PROFILE_A_ORIGINAL = PaperNaturalizationConfig(
    name="A_original",
    tonal_variation_strength=0.0,
    fiber_variation_strength=0.0,
    particle_variation_strength=0.0,
    surface_variation_strength=0.0,
    chromatic_variation_strength=0.0,
    noise_scale=1.0,
    effect_opacity=0.0,
)

PROFILE_B_SUBTLE = PaperNaturalizationConfig(
    name="B_subtle",
    tonal_variation_strength=0.012,
    fiber_variation_strength=0.008,
    particle_variation_strength=0.0,
    surface_variation_strength=0.010,
    chromatic_variation_strength=0.005,
    noise_scale=1.1,
    effect_opacity=0.55,
)

PROFILE_C_NATURAL = PaperNaturalizationConfig(
    name="C_natural",
    tonal_variation_strength=0.018,
    fiber_variation_strength=0.014,
    particle_variation_strength=0.004,
    surface_variation_strength=0.015,
    chromatic_variation_strength=0.008,
    noise_scale=1.0,
    effect_opacity=0.68,
)

PROFILE_D_INTENSE = PaperNaturalizationConfig(
    name="D_intense",
    tonal_variation_strength=0.026,
    fiber_variation_strength=0.020,
    particle_variation_strength=0.007,
    surface_variation_strength=0.022,
    chromatic_variation_strength=0.012,
    noise_scale=0.95,
    effect_opacity=0.80,
)

PROFILES: Dict[str, PaperNaturalizationConfig] = {
    "A_original": PROFILE_A_ORIGINAL,
    "B_subtle": PROFILE_B_SUBTLE,
    "C_natural": PROFILE_C_NATURAL,
    "D_intense": PROFILE_D_INTENSE,
}


def get_profile(name: str) -> PaperNaturalizationConfig:
    if name not in PROFILES:
        available = ", ".join(PROFILES.keys())
        raise ValueError(f"Perfil '{name}' não encontrado. Disponíveis: {available}")
    return PROFILES[name]


def list_profiles() -> List[str]:
    return list(PROFILES.keys())
