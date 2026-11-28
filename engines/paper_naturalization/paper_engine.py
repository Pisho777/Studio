#!/usr/bin/env python3
"""
PISHO STUDIO — PAPER NATURALIZATION ENGINE (v2)
Motor orgânico de naturalização de papel preservando integralmente:
- A identidade do papel oficial D_recycled_fibers.png
- As 23 coordenadas reais de pautas (baseline_positions.json)
- A legibilidade da escrita e contraste da tinta azul #173F73

Zero dependências de Qt/PySide6 e zero caminhos absolutos hardcoded.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

from engines.paper_models import PaperModelSpec, get_paper_model
from engines.paths import MARGIN_LEFT_PX, MARGIN_RIGHT_PX, PAGE_W_PX, get_baseline_path, get_paper_path
from .config import PaperNaturalizationConfig, get_profile
from .noise_generator import (
    generate_chromatic_variation,
    generate_fiber_noise,
    generate_particle_mask,
    generate_surface_noise,
    generate_tonal_noise,
)
from .paper_generator import render_model_base_and_mask


class PaperNaturalizationEngine:
    """
    Motor de naturalização de papel v2 com suporte multi-modelo (Agenda e Caderno Universitário),
    cache por (model_id, escala) e composição direta com camada de escrita RGBA.
    """

    def __init__(
        self,
        paper_path: Optional[Path] = None,
        baseline_path: Optional[Path] = None,
        seed: int = 42,
    ):
        self.paper_path = Path(paper_path) if paper_path else get_paper_path()
        self.baseline_path = Path(baseline_path) if baseline_path else get_baseline_path()
        self.seed = seed

        if not self.paper_path.exists():
            raise FileNotFoundError(f"Papel oficial não encontrado: {self.paper_path}")

        with Image.open(self.paper_path) as opened:
            self._base_pil = opened.convert("RGBA")
        self._original_paper = np.asarray(self._base_pil)
        self._baseline_positions = self._load_baselines()
        self._scaled_cache: Dict[Tuple[str, float], Tuple[np.ndarray, np.ndarray]] = {}

    def _load_baselines(self) -> List[int]:
        if self.baseline_path.exists():
            with open(self.baseline_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return [int(c) for c in data.get("centers", [])]
        return [
            210, 351, 492, 633, 774, 915, 1056, 1197, 1337, 1477,
            1617, 1757, 1897, 2037, 2177, 2317, 2457, 2597, 2737,
            2877, 3017, 3157, 3297,
        ]

    def _get_scaled_base_and_pauta_mask(
        self,
        render_scale: float,
        model_id: str = "agenda",
    ) -> Tuple[np.ndarray, np.ndarray]:
        key = (model_id, round(float(render_scale), 4))
        if key in self._scaled_cache:
            return self._scaled_cache[key]

        model: PaperModelSpec = get_paper_model(model_id)
        s = float(render_scale)

        if model.uses_external_asset:
            if abs(s - 1.0) < 1e-4:
                paper_arr = self._original_paper
            else:
                nw = max(1, int(round(self._base_pil.width * s)))
                nh = max(1, int(round(self._base_pil.height * s)))
                scaled = self._base_pil.resize((nw, nh), Image.Resampling.LANCZOS)
                paper_arr = np.asarray(scaled)

            h, w = paper_arr.shape[:2]
            pauta_mask = np.zeros((h, w), dtype=np.float64)
            x0 = max(0, int(round(MARGIN_LEFT_PX * s)))
            x1 = min(w, int(round((PAGE_W_PX - MARGIN_RIGHT_PX) * s)) + 1)
            n_lines = len(self._baseline_positions)
            for idx, y_center in enumerate(self._baseline_positions):
                yc = int(round(y_center * s))
                is_boundary = (idx == 0 or idx == n_lines - 1)
                half_t = 1 if (s >= 0.8 or is_boundary) else 0
                y0 = max(0, yc - half_t)
                y1 = min(h, yc + half_t + 1)
                pauta_mask[y0:y1, x0:x1] = 1.0
        else:
            paper_arr, pauta_mask = render_model_base_and_mask(model, render_scale=s)

        self._scaled_cache[key] = (paper_arr, pauta_mask)
        return paper_arr, pauta_mask

    def get_paper_base(self, render_scale: float = 1.0, model_id: str = "agenda") -> np.ndarray:
        arr, _ = self._get_scaled_base_and_pauta_mask(render_scale, model_id=model_id)
        return arr.copy()

    def get_pauta_mask(self, render_scale: float = 1.0, model_id: str = "agenda") -> np.ndarray:
        _, mask = self._get_scaled_base_and_pauta_mask(render_scale, model_id=model_id)
        return mask.copy()

    def naturalize(
        self,
        config: PaperNaturalizationConfig,
        seed: Optional[int] = None,
        protect_pautas: bool = True,
        protect_writing: bool = True,  # mantido na assinatura por retrocompatibilidade
        page_number: int = 0,
        render_scale: float = 1.0,
        model_id: str = "agenda",
    ) -> np.ndarray:
        """
        Gera folha naturalizada para o modelo selecionado preservando integralmente
        pautas/margens e aplicando variação reproduzível por seed e página.
        """
        model = get_paper_model(model_id)
        base_arr, pauta_mask = self._get_scaled_base_and_pauta_mask(render_scale, model_id=model_id)
        if config.effect_opacity <= 0.0 or config.name == "A_original":
            return base_arr.copy()

        base_seed = self.seed if seed is None else int(seed)
        page_seed = base_seed + int(page_number) * 10000
        h, w = base_arr.shape[:2]
        result = base_arr.astype(np.float64)

        protection = (1.0 - pauta_mask) if protect_pautas else np.ones((h, w), dtype=np.float64)
        eff = float(config.effect_opacity) * float(model.naturalization_scale) * protection

        # 1. Variação tonal suave (iluminação / tom global)
        if config.tonal_variation_strength > 0.0:
            tonal = generate_tonal_noise((h, w), page_seed, config.noise_scale, config.tonal_variation_strength)
            result[:, :, :3] *= (1.0 + tonal[:, :, None] * eff[:, :, None])

        # 2. Variação de superfície (variações sutis sem manchas escuras)
        if config.surface_variation_strength > 0.0 and model.naturalization_scale >= 0.5:
            surface = generate_surface_noise((h, w), page_seed + 1000, config.noise_scale, config.surface_variation_strength)
            result[:, :, :3] *= (1.0 + surface[:, :, None] * eff[:, :, None])

        # 3. Fibras orgânicas sutis (apenas quando permitido pelo modelo)
        if config.fiber_variation_strength > 0.0 and model.allow_fibers:
            fibers = generate_fiber_noise((h, w), page_seed + 2000, config.noise_scale, config.fiber_variation_strength)
            result[:, :, :3] *= (1.0 + fibers[:, :, None] * eff[:, :, None])

        # 4. Variação cromática discreta
        if config.chromatic_variation_strength > 0.0 and model.naturalization_scale >= 0.5:
            r_v, g_v, b_v = generate_chromatic_variation((h, w), page_seed + 3000, config.chromatic_variation_strength)
            result[:, :, 0] *= (1.0 + r_v * eff)
            result[:, :, 1] *= (1.0 + g_v * eff)
            result[:, :, 2] *= (1.0 + b_v * eff)

        # 5. Micro-pigmentação orgânica sutil (apenas quando permitido pelo modelo)
        if config.particle_variation_strength > 0.0 and model.allow_particles:
            particles = generate_particle_mask((h, w), page_seed + 4000, density=0.00012, strength=config.particle_variation_strength)
            result[:, :, :3] *= (1.0 - particles[:, :, None] * eff[:, :, None])

        return np.clip(result, 0, 255).astype(np.uint8)

    def naturalize_profile(
        self,
        profile_name: str,
        seed: Optional[int] = None,
        protect_pautas: bool = True,
        protect_writing: bool = True,
        page_number: int = 0,
        render_scale: float = 1.0,
        model_id: str = "agenda",
    ) -> np.ndarray:
        return self.naturalize(
            get_profile(profile_name),
            seed=seed,
            protect_pautas=protect_pautas,
            protect_writing=protect_writing,
            page_number=page_number,
            render_scale=render_scale,
            model_id=model_id,
        )

    def compose_page_with_writing(
        self,
        writing_rgba: Image.Image,
        profile_name: str = "C_natural",
        seed: Optional[int] = None,
        page_number: int = 0,
        render_scale: float = 1.0,
        model_id: str = "agenda",
    ) -> Image.Image:
        """
        Naturaliza o papel para o modelo e página específicos e compõe a camada
        de escrita RGBA pigmentada sobre ele, preservando pautas e tinta.
        """
        paper_arr = self.naturalize_profile(
            profile_name=profile_name,
            seed=seed,
            protect_pautas=True,
            page_number=page_number,
            render_scale=render_scale,
            model_id=model_id,
        )
        paper_img = Image.fromarray(paper_arr, mode="RGBA")
        if writing_rgba.size != paper_img.size:
            writing_rgba = writing_rgba.resize(paper_img.size, Image.Resampling.LANCZOS)
        return Image.alpha_composite(paper_img, writing_rgba.convert("RGBA"))


def naturalize_paper(
    paper_image: np.ndarray,
    config: PaperNaturalizationConfig,
    seed: int = 42,
    page_number: int = 0,
    pauta_mask: Optional[np.ndarray] = None,
    protect_mask: Optional[np.ndarray] = None,
) -> np.ndarray:
    """Função utilitária para naturalizar uma imagem de papel em array numpy."""
    if config.effect_opacity <= 0.0 or config.name == "A_original":
        return paper_image.copy()
    h, w = paper_image.shape[:2]
    page_seed = seed + page_number * 10000
    result = paper_image.astype(np.float64)
    protection = np.ones((h, w), dtype=np.float64)
    if pauta_mask is not None:
        protection *= (1.0 - pauta_mask)
    if protect_mask is not None:
        protection *= protect_mask
    eff = float(config.effect_opacity) * protection

    if config.tonal_variation_strength > 0.0:
        tonal = generate_tonal_noise((h, w), page_seed, config.noise_scale, config.tonal_variation_strength)
        result[:, :, :3] *= (1.0 + tonal[:, :, None] * eff[:, :, None])
    if config.surface_variation_strength > 0.0:
        surf = generate_surface_noise((h, w), page_seed + 1000, config.noise_scale, config.surface_variation_strength)
        result[:, :, :3] *= (1.0 + surf[:, :, None] * eff[:, :, None])
    if config.fiber_variation_strength > 0.0:
        fib = generate_fiber_noise((h, w), page_seed + 2000, config.noise_scale, config.fiber_variation_strength)
        result[:, :, :3] *= (1.0 + fib[:, :, None] * eff[:, :, None])
    return np.clip(result, 0, 255).astype(np.uint8)
