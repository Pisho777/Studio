#!/usr/bin/env python3
"""
PISHO STUDIO — INK COMPOSITOR (Módulo de configuração)
Configurações de cor, opacidade e intensidade da tinta esferográfica.
"""

from pathlib import Path
from dataclasses import dataclass, field
from typing import Tuple, Optional


# Caminho da fonte oficial (fallback para caracteres sem amostras reais)
FONT_PATH = Path("D:/Github/Fonts/Usable/Pisho_Merged.ttf")

# Cor azul original do motor v4.1
INK_COLOR_V41 = (23, 74, 139)  # #174A8B

# Cor azul mais escura sugerida para fase 3.4 (caneta esferográfica tradicional)
INK_COLOR_DARK = (23, 63, 115)  # #173F73

# Tamanho da fonte calibrado na Fase 3
FONT_SIZE_PT = 48

# Dimensões da folha A4 aprovada (Fase 3.2/3.3)
PAGE_W_MM = 210.0
PAGE_H_MM = 297.0
DPI = 300

MM_PER_PT = 25.4 / 72
PT_PER_MM = 72 / 25.4


@dataclass
class InkConfig:
    """Configuração de cor, opacidade e intensidade da tinta."""

    # Cor base da tinta (azul escuro de esferográfica)
    ink_color: Tuple[int, int, int] = INK_COLOR_DARK

    # Faixa de opacidade adicional (96% a 100%)
    opacity_min: float = 0.96
    opacity_max: float = 1.00

    # Variação de tonalidade por caractere (±%)
    hue_variation_pct: float = 0.015  # ±1.5%

    # Variação de densidade por caractere (±%)
    density_variation_pct: float = 0.02  # ±2%

    # Variação de opacidade por caractere (±%)
    opacity_variation_pct: float = 0.01  # ±1%

    # Espessura da linha base (pt)
    font_size_pt: int = FONT_SIZE_PT

    # Semente para reproduzibilidade
    seed: Optional[int] = 42

    # Ativar textura de pigmento interna (versões C e D)
    enable_texture: bool = True

    # Intensidade do ruído de baixa frequência (variação suave de densidade)
    noise_low_freq: float = 0.03

    # Intensidade do ruído de média frequência (irregularidades locais)
    noise_med_freq: float = 0.02

    # Intensidade do ruído fino (pequenas variações de deposição)
    noise_high_freq: float = 0.01

    # Variação intra-caractere (dentro de uma mesma letra)
    intra_char_variation: bool = True

    # Variação entre caracteres
    inter_char_variation: bool = True


@dataclass
class InkCompositionResult:
    """Resultado da composição de tinta."""

    image_path: Path
    ink_color: Tuple[int, int, int]
    opacity_range: Tuple[float, float]
    texture_enabled: bool
    seed: Optional[int]
    num_chars: int
    lines_used: int
    description: str
