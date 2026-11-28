#!/usr/bin/env python3
"""
PISHO STUDIO — FASE 3.9: PAPER NATURALIZATION ENGINE
Sistema procedural de variação natural de folhas de papel.

Módulo principal que expõe todas as funcionalidades de naturalização.
"""

from .config import (
    PAPER_PATH,
    BASELINE_PATH,
    PAGE_W_PX,
    PAGE_H_PX,
    DPI,
    MARGIN_LEFT_PX,
    MARGIN_RIGHT_PX,
    WRITING_AREA_LEFT,
    WRITING_AREA_RIGHT,
    INK_COLOR,
    NUM_PAUTAS,
    FIRST_PAUTA_Y,
    LAST_PAUTA_Y,
    OPACITY_LEVELS,
    DEFAULT_SEED,
    PaperNaturalizationConfig,
    PROFILE_A_ORIGINAL,
    PROFILE_B_SUBTLE,
    PROFILE_C_NATURAL,
    PROFILE_D_INTENSE,
    PROFILES,
    get_profile,
    list_profiles,
)
from .paper_engine import PaperNaturalizationEngine, naturalize_paper
from .noise_generator import (
    generate_tonal_noise,
    generate_fiber_noise,
    generate_particle_mask,
    generate_surface_noise,
    generate_chromatic_variation,
)
from .tonal_variation import apply_tonal_variation
from .fiber_variation import apply_fiber_variation, apply_fiber_variation_masked
from .particle_generator import apply_particle_variation, apply_particle_variation_light
from .surface_variation import apply_surface_variation

__all__ = [
    # Config
    "PAPER_PATH",
    "BASELINE_PATH",
    "PAGE_W_PX",
    "PAGE_H_PX",
    "DPI",
    "MARGIN_LEFT_PX",
    "MARGIN_RIGHT_PX",
    "WRITING_AREA_LEFT",
    "WRITING_AREA_RIGHT",
    "INK_COLOR",
    "NUM_PAUTAS",
    "FIRST_PAUTA_Y",
    "LAST_PAUTA_Y",
    "OPACITY_LEVELS",
    "DEFAULT_SEED",
    "PaperNaturalizationConfig",
    "PROFILE_A_ORIGINAL",
    "PROFILE_B_SUBTLE",
    "PROFILE_C_NATURAL",
    "PROFILE_D_INTENSE",
    "PROFILES",
    "get_profile",
    "list_profiles",
    # Engine
    "PaperNaturalizationEngine",
    "naturalize_paper",
    # Noise
    "generate_tonal_noise",
    "generate_fiber_noise",
    "generate_particle_mask",
    "generate_surface_noise",
    "generate_chromatic_variation",
    # Variations
    "apply_tonal_variation",
    "apply_fiber_variation",
    "apply_fiber_variation_masked",
    "apply_particle_variation",
    "apply_particle_variation_light",
    "apply_surface_variation",
]