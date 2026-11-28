#!/usr/bin/env python3
"""
PISHO STUDIO — CENTRALIZED PAPER MODELS
Configuração centralizada e única de modelos de folha (Agenda e Caderno Universitário).
Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from engines.paths import (
    DPI,
    MARGIN_LEFT_PX,
    MARGIN_RIGHT_PX,
    PAGE_H_PX,
    PAGE_W_PX,
    get_baseline_path,
)


def _mm_to_px(mm: float, dpi: int = DPI) -> int:
    return int(round((mm / 25.4) * dpi))


@dataclass(frozen=True)
class PaperModelSpec:
    """Especificação completa e imutável de um modelo de papel."""
    id: str
    name: str
    description: str
    width_mm: float
    height_mm: float
    dpi: int
    width_px: int
    height_px: int
    background_hex: str
    background_rgb: Tuple[int, int, int]
    num_pautas: int
    all_baselines: Tuple[int, ...]
    usable_baselines: Tuple[int, ...]
    pauta_color_common: Tuple[int, int, int]
    pauta_color_boundary: Tuple[int, int, int]
    pauta_thickness_common: int
    pauta_thickness_boundary: int
    pauta_x_start: int
    pauta_x_end: int
    has_vertical_margin_line: bool
    vertical_margin_x_px: int
    vertical_margin_color: Tuple[int, int, int]
    vertical_margin_thickness: int
    margin_left_px: int
    margin_right_px: int
    margin_top_px: int
    margin_bottom_px: int
    writing_area_left: int
    writing_area_right: int
    writing_area_top: int
    writing_area_bottom: int
    default_pauta_distance_px: int
    writing_scale_multiplier: float
    uses_external_asset: bool
    naturalization_scale: float
    allow_fibers: bool
    allow_particles: bool


def load_agenda_baselines(baseline_path: Optional[Path] = None) -> Tuple[int, ...]:
    """Carrega as 23 coordenadas oficiais de baseline_positions.json."""
    path = Path(baseline_path) if baseline_path else get_baseline_path()
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        centers = tuple(int(c) for c in data.get("centers", []))
        if len(centers) == 23:
            return centers
    return (
        210, 351, 492, 633, 774, 915, 1056, 1197, 1337, 1477,
        1617, 1757, 1897, 2037, 2177, 2317, 2457, 2597, 2737,
        2877, 3017, 3157, 3297,
    )


def build_agenda_model(baseline_path: Optional[Path] = None) -> PaperModelSpec:
    """Constrói a especificação oficial da Agenda (210×297 mm, 23 pautas, 21 úteis)."""
    centers = load_agenda_baselines(baseline_path)
    return PaperModelSpec(
        id="agenda",
        name="Agenda",
        description="Agenda A4 (210 × 297 mm • 23 pautas • papel branco quente limpo)",
        width_mm=210.0,
        height_mm=297.0,
        dpi=DPI,
        width_px=PAGE_W_PX,
        height_px=PAGE_H_PX,
        background_hex="#FAF7F0",
        background_rgb=(250, 247, 240),
        num_pautas=23,
        all_baselines=centers,
        usable_baselines=centers[1:-1],  # 21 pautas úteis entre linha 1 e linha 23
        pauta_color_common=(57, 56, 49),
        pauta_color_boundary=(45, 44, 37),
        pauta_thickness_common=1,
        pauta_thickness_boundary=2,
        pauta_x_start=MARGIN_LEFT_PX,
        pauta_x_end=PAGE_W_PX - MARGIN_RIGHT_PX,
        has_vertical_margin_line=False,
        vertical_margin_x_px=0,
        vertical_margin_color=(0, 0, 0),
        vertical_margin_thickness=0,
        margin_left_px=MARGIN_LEFT_PX,
        margin_right_px=MARGIN_RIGHT_PX,
        margin_top_px=centers[0],
        margin_bottom_px=PAGE_H_PX - centers[-1],
        writing_area_left=MARGIN_LEFT_PX,
        writing_area_right=PAGE_W_PX - MARGIN_RIGHT_PX,
        writing_area_top=centers[0],
        writing_area_bottom=centers[-1],
        default_pauta_distance_px=140,
        writing_scale_multiplier=1.0,
        uses_external_asset=True,
        naturalization_scale=1.0,
        allow_fibers=True,
        allow_particles=True,
    )


def build_caderno_universitario_model() -> PaperModelSpec:
    """
    Constrói a especificação do Caderno Universitário Brasileiro (FNDE ref.):
    200 × 275 mm @ 300 DPI (2362 × 3248 px), 30 pautas de 8 mm, margem vertical esquerda de 20 mm.
    """
    width_mm = 200.0
    height_mm = 275.0
    width_px = _mm_to_px(width_mm, DPI)    # 2362 px
    height_px = _mm_to_px(height_mm, DPI)  # 3248 px

    margin_left_px = _mm_to_px(20.0, DPI)   # 236 px
    margin_right_px = _mm_to_px(10.0, DPI)  # 118 px
    margin_top_px = _mm_to_px(15.0, DPI)    # 177 px
    margin_bottom_px = _mm_to_px(15.0, DPI) # 177 px

    # 30 pautas com espaçamento exato de 8 mm (~94.49 px) distribuídas uniformemente
    num_pautas = 30
    spacing_px_f = (8.0 / 25.4) * DPI       # 94.4882 px
    total_span = (num_pautas - 1) * spacing_px_f  # 2740.16 px
    first_y = (height_px - total_span) / 2.0      # ~253.9 px (cabeçalho e rodapé simétricos)
    centers = tuple(int(round(first_y + i * spacing_px_f)) for i in range(num_pautas))

    return PaperModelSpec(
        id="caderno_universitario",
        name="Caderno Universitário",
        description="Caderno Universitário (200 × 275 mm • 30 pautas de 8 mm • offset branco)",
        width_mm=width_mm,
        height_mm=height_mm,
        dpi=DPI,
        width_px=width_px,
        height_px=height_px,
        background_hex="#FCFCFA",
        background_rgb=(252, 252, 250),
        num_pautas=num_pautas,
        all_baselines=centers,
        usable_baselines=centers,  # Todas as 30 pautas dentro da área útil (15 mm topo/fundo)
        pauta_color_common=(169, 201, 223),   # #A9C9DF
        pauta_color_boundary=(169, 201, 223), # #A9C9DF uniforme
        pauta_thickness_common=2,
        pauta_thickness_boundary=2,
        pauta_x_start=0,
        pauta_x_end=width_px - 1,
        has_vertical_margin_line=True,
        vertical_margin_x_px=margin_left_px,
        vertical_margin_color=(229, 165, 165), # #E5A5A5
        vertical_margin_thickness=2,
        margin_left_px=margin_left_px,
        margin_right_px=margin_right_px,
        margin_top_px=margin_top_px,
        margin_bottom_px=margin_bottom_px,
        writing_area_left=margin_left_px + 20,  # Folga limpa após a linha rosa de 20 mm
        writing_area_right=width_px - margin_right_px,
        writing_area_top=margin_top_px,
        writing_area_bottom=height_px - margin_bottom_px,
        default_pauta_distance_px=int(round(spacing_px_f)),  # 94 px
        writing_scale_multiplier=round(spacing_px_f / 140.0, 4),  # ~0.6749 proporcional à pauta de 8 mm
        uses_external_asset=False,
        naturalization_scale=0.18,
        allow_fibers=False,
        allow_particles=False,
    )


_MODELS_CACHE: Optional[Dict[str, PaperModelSpec]] = None


def get_paper_models() -> Dict[str, PaperModelSpec]:
    global _MODELS_CACHE
    if _MODELS_CACHE is None:
        agenda = build_agenda_model()
        caderno = build_caderno_universitario_model()
        _MODELS_CACHE = {
            agenda.id: agenda,
            caderno.id: caderno,
        }
    return _MODELS_CACHE


def get_paper_model(model_id: str) -> PaperModelSpec:
    models = get_paper_models()
    if model_id in models:
        return models[model_id]
    return models["agenda"]


def list_paper_models() -> List[PaperModelSpec]:
    return list(get_paper_models().values())
