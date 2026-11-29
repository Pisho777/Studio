#!/usr/bin/env python3
"""
PISHO STUDIO — RASTER COMPOSER
Único mecanismo de composição tipográfica raster compartilhado entre
pré-visualização e renderização final.

Responsabilidades:
- Compor caracteres reais (100x180 RGBA, baseline Y=119) do GlyphStore
- Respeitar avanços canônicos e bearings sem alterar paginação do planner
- Selecionar variantes deterministicamente (evitando repetição consecutiva)
- Aplicar jitter visual apenas após o planejamento (quando habilitado)
- Compor frações verticais (FractionRenderer), potências e raízes recursivamente
- Fallback explícito para Pisho_Merged.ttf quando faltar glifo real
- Suportar composição de página inteira (2480x3507 RGBA) ou linha individual

Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import random
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from engines.fraction_renderer import FractionRenderer
from engines.glyph_store import GlyphStore, WHITESPACE_CHARS
from engines.layout_metrics import LayoutMetricsCalculator, MeasuredNode, MeasuredSequence
from engines.paper_models import get_paper_model
from engines.paths import (
    INK_COLOR,
    PAGE_H_PX,
    PAGE_W_PX,
    SPEC_BASELINE_Y,
    get_font_ttf_path,
    get_table_strokes_dir,
)
from pishostudio_app.domain.document import (
    Document,
    FractionNode,
    MissingGlyphBehavior,
    PowerNode,
    RootNode,
    SymbolNode,
    TextRun,
)
from pishostudio_app.domain.planner import (
    DocumentPlan,
    PlannedLine,
    PlannedPage,
    PlannedRule,
    PlannedTableSegment,
)


@dataclass
class CompositionStats:
    """Estatísticas auditáveis de composição (rastreia glifos reais vs fallback)."""
    real_glyphs: int = 0
    fallback_glyphs: int = 0
    missing_glyphs: int = 0
    fallback_chars: List[str] = field(default_factory=list)
    missing_chars: List[str] = field(default_factory=list)


class RasterComposer:
    """
    Compositor tipográfico raster único (preview e renderização final).
    Produz camadas RGBA transparentes.
    """

    def __init__(
        self,
        glyph_store: Optional[GlyphStore] = None,
        font_ttf_path: Optional[Path] = None,
        table_strokes_dir: Optional[Path] = None,
    ):
        self.glyph_store = glyph_store or GlyphStore()
        self.metrics = LayoutMetricsCalculator(self.glyph_store)
        self.fraction_renderer = FractionRenderer(self.glyph_store, self.metrics)
        self.font_ttf_path = Path(font_ttf_path) if font_ttf_path else get_font_ttf_path()
        self.table_strokes_dir = Path(table_strokes_dir) if table_strokes_dir else get_table_strokes_dir()
        self._ttf_cache: Dict[int, ImageFont.FreeTypeFont] = {}
        self._table_h_strokes: List[Image.Image] = []
        self._table_v_strokes: List[Image.Image] = []
        self._load_table_strokes()

    def _load_table_strokes(self) -> None:
        if not self.table_strokes_dir.exists():
            return
        for p in sorted(self.table_strokes_dir.glob("table_hline_v*.png")):
            try:
                with Image.open(p) as im:
                    self._table_h_strokes.append(im.convert("RGBA"))
            except Exception:
                continue
        for p in sorted(self.table_strokes_dir.glob("table_vline_v*.png")):
            try:
                with Image.open(p) as im:
                    self._table_v_strokes.append(im.convert("RGBA"))
            except Exception:
                continue

    def _get_ttf_font(self, size_px: int) -> Optional[ImageFont.FreeTypeFont]:
        size_px = max(8, int(size_px))
        if size_px not in self._ttf_cache and self.font_ttf_path.exists():
            self._ttf_cache[size_px] = ImageFont.truetype(str(self.font_ttf_path), size_px)
        return self._ttf_cache.get(size_px)

    def compose_page(
        self,
        doc: Document,
        plan: DocumentPlan,
        page_number: int,
        seed: int = 42,
        apply_jitter: bool = True,
        render_scale: float = 1.0,
    ) -> Tuple[Image.Image, CompositionStats]:
        """
        Compõe uma página planejada em camada RGBA transparente.
        `render_scale < 1.0` permite gerar preview em resolução reduzida usando a mesma lógica.
        """
        if page_number < 1 or page_number > len(plan.pages):
            raise IndexError(f"Página fora do intervalo: {page_number}")

        page_plan = plan.pages[page_number - 1]
        model = get_paper_model(doc.render.paper_model)
        out_w = max(1, int(round(model.width_px * render_scale)))
        out_h = max(1, int(round(model.height_px * render_scale)))
        canvas = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
        stats = CompositionStats()

        for line in page_plan.lines:
            self._compose_planned_line(
                canvas=canvas,
                doc=doc,
                line=line,
                page_number=page_number,
                seed=seed,
                apply_jitter=apply_jitter,
                render_scale=render_scale,
                stats=stats,
            )

        for tbl_seg in getattr(page_plan, "tables", ()):
            self._compose_table_segment(
                canvas=canvas,
                doc=doc,
                seg=tbl_seg,
                page_number=page_number,
                seed=seed,
                apply_jitter=apply_jitter,
                render_scale=render_scale,
                stats=stats,
            )

        for rule_idx, rule in enumerate(getattr(page_plan, "rules", ())):
            self._compose_handwritten_rule(
                canvas=canvas,
                doc=doc,
                x0=int(round(rule.x0_px * render_scale)),
                y0=int(round(rule.y0_px * render_scale)),
                x1=int(round(rule.x1_px * render_scale)),
                y1=int(round(rule.y1_px * render_scale)),
                render_scale=render_scale,
                variant_seed=seed + page_number * 31 + rule.seed_offset + rule_idx * 7,
            )

        return canvas, stats

    def _compose_handwritten_rule(
        self,
        canvas: Image.Image,
        doc: Document,
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        render_scale: float,
        variant_seed: int,
    ) -> None:
        """Desenha um traço horizontal ou vertical usando imagens reais de risco de caneta."""
        model = get_paper_model(doc.render.paper_model)
        eff_scale = doc.writing.global_scale * model.writing_scale_multiplier * render_scale
        horizontal = abs(x1 - x0) >= abs(y1 - y0)

        if horizontal:
            lx0, lx1 = min(x0, x1), max(x0, x1)
            span = max(4, lx1 - lx0)
            if self._table_h_strokes:
                strip = self._table_h_strokes[variant_seed % len(self._table_h_strokes)]
                src_len = max(12, min(strip.width, int(round(span / max(0.25, render_scale)))))
                max_off = max(0, strip.width - src_len)
                off = ((variant_seed * 97) % (max_off + 1)) if max_off > 0 else 0
                crop = strip.crop((off, 0, off + src_len, strip.height))
                target_h = max(6, int(round(strip.height * eff_scale)))
                scaled = crop.resize((span, target_h), Image.Resampling.LANCZOS)
                paste_y = int(round((y0 + y1) / 2.0 - target_h / 2.0))
                if lx0 < canvas.width and paste_y < canvas.height and lx0 + span > 0 and paste_y + target_h > 0:
                    canvas.alpha_composite(scaled, dest=(max(0, lx0), max(0, paste_y)))
                return
            glyph = self.glyph_store.get_image("\u2500")
            if glyph is not None:
                target_h = max(6, int(round(glyph.height * eff_scale)))
                scaled = glyph.resize((span, target_h), Image.Resampling.LANCZOS)
                paste_y = int(round((y0 + y1) / 2.0 - 118.0 * eff_scale))
                canvas.alpha_composite(scaled, dest=(max(0, lx0), max(0, paste_y)))
                return
        else:
            ly0, ly1 = min(y0, y1), max(y0, y1)
            span = max(4, ly1 - ly0)
            if self._table_v_strokes:
                strip = self._table_v_strokes[variant_seed % len(self._table_v_strokes)]
                src_len = max(12, min(strip.height, int(round(span / max(0.25, render_scale)))))
                max_off = max(0, strip.height - src_len)
                off = ((variant_seed * 113) % (max_off + 1)) if max_off > 0 else 0
                crop = strip.crop((0, off, strip.width, off + src_len))
                target_w = max(6, int(round(strip.width * eff_scale)))
                scaled = crop.resize((target_w, span), Image.Resampling.LANCZOS)
                paste_x = int(round((x0 + x1) / 2.0 - target_w / 2.0))
                if paste_x < canvas.width and ly0 < canvas.height and paste_x + target_w > 0 and ly0 + span > 0:
                    canvas.alpha_composite(scaled, dest=(max(0, paste_x), max(0, ly0)))
                return
            glyph = self.glyph_store.get_image("\u2502") or self.glyph_store.get_image("|")
            if glyph is not None:
                target_w = max(6, int(round(glyph.width * eff_scale)))
                scaled = glyph.resize((target_w, span), Image.Resampling.LANCZOS)
                paste_x = int(round((x0 + x1) / 2.0 - target_w / 2.0))
                canvas.alpha_composite(scaled, dest=(max(0, paste_x), max(0, ly0)))
                return

        draw = ImageDraw.Draw(canvas)
        draw.line([(x0, y0), (x1, y1)], fill=(*INK_COLOR, 255), width=max(2, int(round(4 * eff_scale))))

    def _compose_table_segment(
        self,
        canvas: Image.Image,
        doc: Document,
        seg: PlannedTableSegment,
        page_number: int,
        seed: int,
        apply_jitter: bool,
        render_scale: float,
        stats: CompositionStats,
    ) -> None:
        """Compõe células e grade manuscrita de tinta de um segmento de tabela."""
        model = get_paper_model(doc.render.paper_model)
        scale = doc.writing.global_scale * model.writing_scale_multiplier * render_scale
        scaled_pauta_d = max(10, int(round(model.default_pauta_distance_px * render_scale)))
        tbl_rng = random.Random((seed * 48611) ^ (page_number * 991) ^ (seg.block_index * 193))
        prev_variants: Dict[str, str] = {}
        char_counter = 0

        def render_sequence(
            target_canvas: Image.Image,
            inlines: list,
            seq: MeasuredSequence,
            origin_x: int,
            origin_baseline_y: int,
            seq_scale: float,
        ) -> None:
            nonlocal char_counter
            for node, m_node in zip(inlines, seq.items):
                nx = origin_x + m_node.rel_x_px
                ny = origin_baseline_y + m_node.rel_baseline_y_px
                self._render_single_node(
                    target_canvas, node, m_node, nx, ny, seq_scale,
                    doc, tbl_rng, prev_variants, char_counter, apply_jitter, stats, render_sequence
                )
                char_counter += 1

        # 1. Conteúdo manuscrito de cada célula (inclusive matemática embutida)
        for cell in seg.cells:
            if not cell.inlines:
                continue
            seq = self.metrics.measure_inlines(
                list(cell.inlines),
                scale,
                doc.writing.letter_spacing_px,
                doc.writing.word_spacing_px,
                pauta_distance_px=scaled_pauta_d,
            )
            ox = int(round(cell.content_x_px * render_scale))
            oy = int(round(cell.baseline_y_px * render_scale))
            render_sequence(canvas, list(cell.inlines), seq, ox, oy, scale)

        # 2. Grade e bordas manuscritas com imagens reais de risco de caneta
        if not seg.row_tops_px or not seg.row_bottoms_px:
            return
        tx0 = int(round(seg.x_px * render_scale))
        tx1 = int(round((seg.x_px + seg.width_px) * render_scale))
        ty0 = int(round(seg.row_tops_px[0] * render_scale))
        ty1 = int(round(seg.row_bottoms_px[-1] * render_scale))

        # Linhas horizontais: borda superior + divisórias internas + borda inferior
        h_ys: List[int] = []
        if seg.show_outer_border:
            h_ys.append(ty0)
        if seg.show_grid:
            for r_bot in seg.row_bottoms_px[:-1]:
                h_ys.append(int(round(r_bot * render_scale)))
        elif seg.row_bottoms_px:
            # Ao menos separa cabeçalho se show_grid estiver desligado
            h_ys.append(int(round(seg.row_bottoms_px[0] * render_scale)))
        if seg.show_outer_border:
            h_ys.append(ty1)

        for idx, hy in enumerate(h_ys):
            self._compose_handwritten_rule(
                canvas, doc, tx0, hy, tx1, hy, render_scale,
                variant_seed=seed + seg.block_index * 13 + idx * 5,
            )

        # Linhas verticais: bordas laterais + separadores de coluna
        v_xs: List[int] = []
        cur_x = seg.x_px
        if seg.show_outer_border:
            v_xs.append(int(round(cur_x * render_scale)))
        for c_idx, cw in enumerate(seg.col_widths_px):
            cur_x += cw
            is_outer_right = (c_idx == len(seg.col_widths_px) - 1)
            if (is_outer_right and seg.show_outer_border) or (not is_outer_right and seg.show_grid):
                v_xs.append(int(round(cur_x * render_scale)))

        for idx, vx in enumerate(v_xs):
            self._compose_handwritten_rule(
                canvas, doc, vx, ty0, vx, ty1, render_scale,
                variant_seed=seed + seg.block_index * 29 + idx * 11,
            )

    def compose_line_image(
        self,
        doc: Document,
        line: PlannedLine,
        seed: int = 42,
        apply_jitter: bool = False,
        render_scale: float = 1.0,
    ) -> Tuple[Image.Image, int, int, CompositionStats]:
        """
        Compõe uma única linha planejada em faixa RGBA transparente para cache incremental.
        Retorna (imagem_linha, top_y_px, baseline_local_y, stats).
        """
        model = get_paper_model(doc.render.paper_model)
        strip_w = max(1, int(round(model.width_px * render_scale)))
        strip_top_px = max(0, line.baseline_y_px - 150)
        strip_bottom_px = min(model.height_px, line.baseline_y_px + 75)
        strip_h = max(1, int(round((strip_bottom_px - strip_top_px) * render_scale)))

        canvas = Image.new("RGBA", (strip_w, strip_h), (0, 0, 0, 0))
        stats = CompositionStats()

        self._compose_planned_line(
            canvas=canvas,
            doc=doc,
            line=line,
            page_number=line.page_number,
            seed=seed,
            apply_jitter=apply_jitter,
            render_scale=render_scale,
            y_offset_px=-strip_top_px,
            stats=stats,
        )
        return canvas, strip_top_px, int(round((line.baseline_y_px - strip_top_px) * render_scale)), stats

    def _compose_planned_line(
        self,
        canvas: Image.Image,
        doc: Document,
        line: PlannedLine,
        page_number: int,
        seed: int,
        apply_jitter: bool,
        render_scale: float,
        stats: CompositionStats,
        y_offset_px: int = 0,
    ) -> None:
        if line.is_empty:
            return

        model = get_paper_model(doc.render.paper_model)
        line_rng = random.Random((seed * 31337) ^ (page_number * 997) ^ (line.line_index_on_page * 131))
        prev_variants: Dict[str, str] = {}
        char_counter = 0
        scale = doc.writing.global_scale * model.writing_scale_multiplier * render_scale

        def render_sequence(
            target_canvas: Image.Image,
            inlines: list,
            seq: MeasuredSequence,
            origin_x: int,
            origin_baseline_y: int,
            seq_scale: float,
        ) -> None:
            nonlocal char_counter
            for node, m_node in zip(inlines, seq.items):
                nx = origin_x + m_node.rel_x_px
                ny = origin_baseline_y + m_node.rel_baseline_y_px
                self._render_single_node(
                    target_canvas, node, m_node, nx, ny, seq_scale,
                    doc, line_rng, prev_variants, char_counter, apply_jitter, stats, render_sequence
                )
                char_counter += 1

        for elem in line.elements:
            ex = int(round(elem.x_px * render_scale))
            ey = int(round((elem.baseline_y_px + y_offset_px) * render_scale))

            if elem.kind in ("text", "space"):
                self._render_text_string(
                    canvas, elem.text, ex, ey, scale, doc,
                    line_rng, prev_variants, char_counter, apply_jitter, stats
                )
                char_counter += len(elem.text)
            elif elem.kind == "symbol" and isinstance(elem.node, SymbolNode):
                self._render_text_string(
                    canvas, elem.node.symbol, ex, ey, scale, doc,
                    line_rng, prev_variants, char_counter, apply_jitter, stats
                )
                char_counter += 1
            elif elem.kind in ("fraction", "power", "root") and elem.node is not None:
                elem_scale = scale * getattr(elem, "scale_factor", 1.0)
                scaled_pauta_d = max(10, int(round(model.default_pauta_distance_px * render_scale)))
                m_node = self.metrics.measure_node(
                    elem.node,
                    elem_scale,
                    doc.writing.letter_spacing_px,
                    doc.writing.word_spacing_px,
                    pauta_distance_px=scaled_pauta_d,
                )
                self._render_single_node(
                    canvas, elem.node, m_node, ex, ey, elem_scale,
                    doc, line_rng, prev_variants, char_counter, apply_jitter, stats, render_sequence
                )
                char_counter += 1

    def _render_single_node(
        self,
        canvas: Image.Image,
        node: object,
        m_node: MeasuredNode,
        x_left: int,
        baseline_y: int,
        scale: float,
        doc: Document,
        rng: random.Random,
        prev_variants: Dict[str, str],
        char_counter: int,
        apply_jitter: bool,
        stats: CompositionStats,
        render_sequence_fn,
    ) -> None:
        if isinstance(node, TextRun):
            self._render_text_string(
                canvas, node.text, x_left, baseline_y, scale, doc,
                rng, prev_variants, char_counter, apply_jitter, stats
            )
            return
        if isinstance(node, SymbolNode):
            self._render_text_string(
                canvas, node.symbol, x_left, baseline_y, scale, doc,
                rng, prev_variants, char_counter, apply_jitter, stats
            )
            return
        if isinstance(node, FractionNode):
            self.fraction_renderer.render_fraction(
                canvas, node, m_node, x_left, baseline_y, render_sequence_fn
            )
            return
        if isinstance(node, PowerNode) and m_node.slot_a is not None and m_node.slot_b is not None:
            render_sequence_fn(canvas, node.base, m_node.slot_a, x_left, baseline_y, scale)
            exp_x = x_left + m_node.slot_a.width_px
            exp_y = baseline_y + m_node.divisor_y_offset_px
            exp_scale = scale * self.metrics.SUPERSCRIPT_SCALE
            render_sequence_fn(canvas, node.exponent, m_node.slot_b, exp_x, exp_y, exp_scale)
            return
        if isinstance(node, RootNode) and m_node.slot_b is not None:
            cur_x = x_left
            if m_node.slot_a is not None and m_node.slot_a.width_px > 0:
                idx_scale = scale * self.metrics.ROOT_INDEX_SCALE
                idx_y = baseline_y + int(round(self.metrics.ROOT_INDEX_V_OFFSET_PX * scale))
                render_sequence_fn(canvas, node.index, m_node.slot_a, cur_x, idx_y, idx_scale)
                cur_x += m_node.slot_a.width_px

            rad_sym_w, _, _, _ = self.metrics.measure_char(
                "√", scale, doc.writing.letter_spacing_px, doc.writing.word_spacing_px
            )
            rad_x = cur_x + rad_sym_w
            render_sequence_fn(canvas, node.radicand, m_node.slot_b, rad_x, baseline_y, scale)

            # Geometria real do glifo U+221A: ponta superior direita em (x=95, y=56.5) com baseline=119
            # Regiões: topo [0:62], haste diagonal pura [62:76], gancho inferior [76:180]
            natural_tip_above = 62.5 * scale
            needed_above = float(m_node.slot_b.ascent_px + int(round(self.metrics.ROOT_OVERLINE_GAP_PX * scale)))
            target_above = max(natural_tip_above, needed_above)
            bar_y = int(round(baseline_y - target_above))

            rad_img = self.glyph_store.get_image("√")
            if rad_img is not None:
                rad_w = max(1, int(round(rad_img.width * scale)))
                if target_above <= natural_tip_above + 1.0:
                    rad_h = max(1, int(round(rad_img.height * scale)))
                    scaled_rad = rad_img.resize((rad_w, rad_h), Image.Resampling.LANCZOS)
                    paste_y = int(round(baseline_y - SPEC_BASELINE_Y * scale))
                else:
                    # 3-slice vertical: preserva espessura do topo (0..62) e do gancho (76..180),
                    # esticando apenas a haste diagonal pura (62..76)
                    top_h = max(1, int(round(62 * scale)))
                    bot_h = max(1, int(round((rad_img.height - 76) * scale)))
                    extra_px = max(0, int(round(target_above - natural_tip_above)))
                    mid_h = max(1, int(round(14 * scale)) + extra_px)

                    top_crop = rad_img.crop((0, 0, rad_img.width, 62)).resize((rad_w, top_h), Image.Resampling.LANCZOS)
                    mid_crop = rad_img.crop((0, 62, rad_img.width, 76)).resize((rad_w, mid_h), Image.Resampling.LANCZOS)
                    bot_crop = rad_img.crop((0, 76, rad_img.width, rad_img.height)).resize((rad_w, bot_h), Image.Resampling.LANCZOS)

                    scaled_rad = Image.new("RGBA", (rad_w, top_h + mid_h + bot_h), (0, 0, 0, 0))
                    scaled_rad.paste(top_crop, (0, 0))
                    scaled_rad.paste(mid_crop, (0, top_h))
                    scaled_rad.paste(bot_crop, (0, top_h + mid_h))
                    paste_y = int(round(bar_y - 56.5 * scale))

                paste_x = int(round(cur_x))
                canvas.alpha_composite(scaled_rad, dest=(max(0, paste_x), max(0, paste_y)))
                stats.real_glyphs += 1
            else:
                self._render_text_string(
                    canvas, "√", cur_x, baseline_y, scale, doc,
                    rng, prev_variants, char_counter, False, stats
                )

            # Vínculo superior construído com o glifo real U+2500 conectado à ponta do √
            vinculum_x0 = int(round(cur_x + 91.0 * scale))
            vinculum_x1 = int(round(rad_x + m_node.slot_b.width_px + 4.0 * scale))
            vinculum_w = max(2, vinculum_x1 - vinculum_x0)
            div_img = self.glyph_store.get_image("\u2500")
            if div_img is not None:
                new_h = max(1, int(round(div_img.height * scale)))
                scaled_div = div_img.resize((vinculum_w, new_h), Image.Resampling.LANCZOS)
                stroke_center_y = int(round(118.0 * scale))
                paste_bar_y = bar_y - stroke_center_y
                canvas.alpha_composite(scaled_div, dest=(max(0, vinculum_x0), max(0, paste_bar_y)))
            else:
                draw = ImageDraw.Draw(canvas)
                draw.line(
                    [(vinculum_x0, bar_y), (vinculum_x1, bar_y)],
                    fill=(*INK_COLOR, 255),
                    width=max(2, int(round(3 * scale))),
                )

    def _render_text_string(
        self,
        canvas: Image.Image,
        text: str,
        x_start: int,
        baseline_y: int,
        scale: float,
        doc: Document,
        rng: random.Random,
        prev_variants: Dict[str, str],
        char_counter: int,
        apply_jitter: bool,
        stats: CompositionStats,
    ) -> None:
        x = x_start
        ws = doc.writing
        for idx, ch in enumerate(text):
            adv_px, _, _, is_miss = self.metrics.measure_char(
                ch, scale, ws.letter_spacing_px, ws.word_spacing_px
            )
            if ch in WHITESPACE_CHARS:
                x += adv_px
                continue

            if not is_miss and self.glyph_store.has_glyph(ch):
                prev_id = prev_variants.get(ch)
                variant = self.glyph_store.select_variant(
                    ch, seed=doc.render.paper_seed, position_index=char_counter + idx, previous_variant_id=prev_id
                )
                if variant is not None:
                    prev_variants[ch] = variant.variant_id
                    img = self.glyph_store.get_image(ch, variant.variant_id)
                    if img is not None:
                        self._paste_real_glyph(
                            canvas, img, variant.left_bearing, x, baseline_y, scale, doc, rng, apply_jitter
                        )
                        stats.real_glyphs += 1
                        x += adv_px
                        continue

            # Caractere ausente na biblioteca real
            if ws.missing_glyph_behavior == MissingGlyphBehavior.TTF_FALLBACK:
                self._paste_ttf_fallback(canvas, ch, x, baseline_y, scale)
                stats.fallback_glyphs += 1
                if ch not in stats.fallback_chars:
                    stats.fallback_chars.append(ch)
            else:
                stats.missing_glyphs += 1
                if ch not in stats.missing_chars:
                    stats.missing_chars.append(ch)
            x += adv_px

    def _paste_real_glyph(
        self,
        canvas: Image.Image,
        glyph_img: Image.Image,
        left_bearing: int,
        x_cursor: int,
        baseline_y: int,
        scale: float,
        doc: Document,
        rng: random.Random,
        apply_jitter: bool,
    ) -> None:
        ws = doc.writing
        eff_scale = scale
        h_jit = 0
        v_jit = 0
        rot = 0.0

        if apply_jitter:
            eff_scale = scale * (1.0 + rng.uniform(-ws.scale_jitter, ws.scale_jitter))
            h_jit = rng.randint(-ws.char_pos_jitter_px, ws.char_pos_jitter_px)
            v_jit = rng.randint(-ws.baseline_jitter_px, ws.baseline_jitter_px)
            rot = rng.uniform(-ws.rotation_jitter_deg, ws.rotation_jitter_deg)

        new_w = max(1, int(round(glyph_img.width * eff_scale)))
        new_h = max(1, int(round(glyph_img.height * eff_scale)))
        scaled = glyph_img.resize((new_w, new_h), Image.Resampling.LANCZOS)

        if apply_jitter and abs(rot) > 1e-3:
            scaled = scaled.rotate(rot, resample=Image.Resampling.BICUBIC, expand=False, fillcolor=(0, 0, 0, 0))

        # Alinha left_bearing ao cursor X e baseline local Y=119 à pauta
        paste_x = int(round(x_cursor - left_bearing * eff_scale + h_jit))
        paste_y = int(round(baseline_y - SPEC_BASELINE_Y * eff_scale + v_jit))

        if paste_x >= canvas.width or paste_y >= canvas.height or paste_x + new_w <= 0 or paste_y + new_h <= 0:
            return
        canvas.alpha_composite(scaled, dest=(paste_x, paste_y))

    def _paste_ttf_fallback(
        self,
        canvas: Image.Image,
        ch: str,
        x_cursor: int,
        baseline_y: int,
        scale: float,
    ) -> None:
        font_px = int(round(64 * (300 / 72.0) * 0.36 * scale))
        font = self._get_ttf_font(font_px)
        if font is None:
            return
        draw = ImageDraw.Draw(canvas)
        draw.text((x_cursor, baseline_y), ch, font=font, fill=(*INK_COLOR, 255), anchor="ls")
