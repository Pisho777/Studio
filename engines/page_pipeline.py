#!/usr/bin/env python3
"""
PISHO STUDIO — PAGE RENDER PIPELINE
Orquestra de ponta a ponta (em Python puro, sem PySide6):
Document + DocumentPlan
 -> RasterComposer (glifos reais + matemática recursiva)
 -> FixedInkCompositor (#173F73)
 -> PaperNaturalizationEngine v2 (folha por seed + page_number)
 -> OpenCV Fisheye opcional (preserva original)

Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from PIL import Image

from engines.glyph_store import GlyphStore
from engines.ink_compositor_fixed import FixedInkCompositor
from engines.paper_naturalization.paper_engine import PaperNaturalizationEngine
from engines.paths import INK_COLOR
from engines.postprocess import apply_fisheye, resize_image
from engines.raster_composer import CompositionStats, RasterComposer
from pishostudio_app.domain.document import Document
from pishostudio_app.domain.planner import DocumentPlan, DocumentPlanner

_INK_MODE_TO_INTENSITY = {
    "A": "solid",
    "B": "suave",
    "C": "media",
    "D": "forte",
}


@dataclass
class PageRenderOutput:
    """Resultado completo da renderização de uma página."""
    page_number: int
    image: Image.Image
    fisheye_image: Optional[Image.Image]
    stats: CompositionStats
    plan_revision: int


class PageRenderPipeline:
    """Pipeline unificado usado tanto no preview quanto na exportação final."""

    def __init__(
        self,
        glyph_store: Optional[GlyphStore] = None,
        paper_engine: Optional[PaperNaturalizationEngine] = None,
        planner: Optional[DocumentPlanner] = None,
        composer: Optional[RasterComposer] = None,
    ):
        self.glyph_store = glyph_store or GlyphStore()
        self.paper_engine = paper_engine or PaperNaturalizationEngine()
        self.planner = planner or DocumentPlanner(glyph_store=self.glyph_store)
        self.composer = composer or RasterComposer(glyph_store=self.glyph_store)

    def render_page(
        self,
        doc: Document,
        plan: DocumentPlan,
        page_number: int,
        render_scale: float = 1.0,
        apply_paper_naturalization: bool = True,
        apply_ink_texture: bool = True,
        apply_jitter: bool = True,
        apply_postprocess: bool = True,
    ) -> PageRenderOutput:
        """Renderiza uma página completa (ou em escala reduzida para preview)."""
        writing_rgba, stats = self.composer.compose_page(
            doc=doc,
            plan=plan,
            page_number=page_number,
            seed=doc.render.paper_seed,
            apply_jitter=apply_jitter,
            render_scale=render_scale,
        )

        if apply_ink_texture:
            intensity = _INK_MODE_TO_INTENSITY.get(doc.render.ink_mode.upper(), "forte")
            writing_rgba = FixedInkCompositor.apply_pigment_to_writing_layer(
                writing_rgba,
                ink_color=INK_COLOR,
                intensity=intensity,
                seed=doc.render.ink_seed + (page_number - 1) * 1009,
            )

        profile = doc.render.paper_profile if apply_paper_naturalization else "A_original"
        composed = self.paper_engine.compose_page_with_writing(
            writing_rgba=writing_rgba,
            profile_name=profile,
            seed=doc.render.paper_seed,
            page_number=page_number - 1,
            render_scale=render_scale,
            model_id=doc.render.paper_model,
        )

        if apply_postprocess and doc.render.resize_enabled:
            composed = resize_image(
                composed,
                target_w=doc.render.resize_target_w,
                target_h=doc.render.resize_target_h,
                mode=doc.render.resize_mode,
            )

        fisheye_img: Optional[Image.Image] = None
        if apply_postprocess and doc.render.fisheye_enabled and doc.render.fisheye_strength > 0.0:
            fisheye_img = apply_fisheye(
                composed,
                strength=doc.render.fisheye_strength,
                direction=doc.render.fisheye_direction,
            )

        return PageRenderOutput(
            page_number=page_number,
            image=composed,
            fisheye_image=fisheye_img,
            stats=stats,
            plan_revision=doc.revision,
        )
