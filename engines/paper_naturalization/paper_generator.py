#!/usr/bin/env python3
"""
PISHO STUDIO — CLEAN PAPER ASSET & MODEL GENERATOR
Gera:
1. O ativo reconstruído limpo da Agenda (2480×3507, 23 pautas exatas de baseline_positions.json).
2. A folha programática do Caderno Universitário (2362×3248, 30 pautas de 8 mm, margem 20 mm).

Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

from pathlib import Path
from typing import Tuple

import numpy as np
from PIL import Image

from engines.paper_models import PaperModelSpec, build_agenda_model, build_caderno_universitario_model
from engines.paths import DPI


def render_model_base_and_mask(
    model: PaperModelSpec,
    render_scale: float = 1.0,
    base_seed: int = 101,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Gera a imagem RGBA base limpa e a máscara de proteção de pautas/margem
    para qualquer `PaperModelSpec` na escala informada.
    """
    scale = float(render_scale)
    w = max(1, int(round(model.width_px * scale)))
    h = max(1, int(round(model.height_px * scale)))

    arr = np.empty((h, w, 4), dtype=np.uint8)
    arr[:, :, 0] = model.background_rgb[0]
    arr[:, :, 1] = model.background_rgb[1]
    arr[:, :, 2] = model.background_rgb[2]
    arr[:, :, 3] = 255

    # Micro-textura intrínseca muito sutil para evitar aparência plástica na Agenda
    if model.id == "agenda":
        rng = np.random.default_rng(base_seed)
        low_h = max(8, h // 48)
        low_w = max(8, w // 48)
        low = rng.normal(0.0, 1.3, size=(low_h, low_w))
        low_img = Image.fromarray(np.clip(128.0 + low * 8.0, 0, 255).astype(np.uint8), mode="L")
        low_up = (np.asarray(low_img.resize((w, h), Image.Resampling.BICUBIC), dtype=np.float32) - 128.0) / 8.0
        fine = rng.normal(0.0, 0.75, size=(h, w)).astype(np.float32)
        delta = low_up + fine
        for c in range(3):
            arr[:, :, c] = np.clip(arr[:, :, c].astype(np.float32) + delta, 0, 255).astype(np.uint8)

    pauta_mask = np.zeros((h, w), dtype=np.float64)

    # Pautas horizontais
    x0 = max(0, int(round(model.pauta_x_start * scale)))
    x1 = min(w, int(round(model.pauta_x_end * scale)) + 1)
    n_lines = len(model.all_baselines)

    for idx, y_center in enumerate(model.all_baselines):
        is_boundary = (idx == 0 or idx == n_lines - 1)
        color = model.pauta_color_boundary if is_boundary else model.pauta_color_common
        thick_1x = model.pauta_thickness_boundary if is_boundary else model.pauta_thickness_common
        thick_px = max(1, int(round(thick_1x * scale))) if scale >= 0.45 else 1
        yc = int(round(y_center * scale))
        y_start = max(0, yc - (thick_px - 1) // 2)
        y_end = min(h, y_start + thick_px)
        arr[y_start:y_end, x0:x1, 0] = color[0]
        arr[y_start:y_end, x0:x1, 1] = color[1]
        arr[y_start:y_end, x0:x1, 2] = color[2]
        pauta_mask[y_start:y_end, x0:x1] = 1.0

    # Margem vertical esquerda (Caderno Universitário)
    if model.has_vertical_margin_line:
        mx = int(round(model.vertical_margin_x_px * scale))
        m_thick = max(1, int(round(model.vertical_margin_thickness * scale))) if scale >= 0.45 else 1
        mx0 = max(0, mx - (m_thick - 1) // 2)
        mx1 = min(w, mx0 + m_thick)
        arr[:, mx0:mx1, 0] = model.vertical_margin_color[0]
        arr[:, mx0:mx1, 1] = model.vertical_margin_color[1]
        arr[:, mx0:mx1, 2] = model.vertical_margin_color[2]
        pauta_mask[:, mx0:mx1] = 1.0

    return arr, pauta_mask


def generate_clean_agenda_asset(
    output_path: Path,
    baseline_path: Path | None = None,
) -> Path:
    """Gera e salva o novo ativo limpo da Agenda (RGB 2480×3507 @ 300 DPI)."""
    model = build_agenda_model(baseline_path)
    rgba, _ = render_model_base_and_mask(model, render_scale=1.0)
    rgb = Image.fromarray(rgba[:, :, :3], mode="RGB")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rgb.save(output_path, dpi=(DPI, DPI))
    return output_path


def generate_caderno_preview_asset(output_path: Path) -> Path:
    """Opcional: salva uma amostra do Caderno Universitário em PNG."""
    model = build_caderno_universitario_model()
    rgba, _ = render_model_base_and_mask(model, render_scale=1.0)
    rgb = Image.fromarray(rgba[:, :, :3], mode="RGB")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rgb.save(output_path, dpi=(DPI, DPI))
    return output_path
