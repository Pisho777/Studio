#!/usr/bin/env python3
"""
PISHO STUDIO — SHARED LAYOUT METRICS
Cálculo determinístico compartilhado entre DocumentPlanner e RasterComposer/FractionRenderer.
Garante paridade geométrica exata entre planejamento e composição final.

Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple

from engines.glyph_store import GlyphStore, WHITESPACE_CHARS
from engines.paths import SPEC_BASELINE_Y


@dataclass(frozen=True)
class MeasuredNode:
    """Geometria determinística de um nó (ou trecho de TextRun) relativo à baseline da linha."""
    kind: str  # "text", "space", "symbol", "fraction", "power", "root"
    width_px: int
    ascent_px: int   # pixels acima da baseline
    descent_px: int  # pixels abaixo da baseline
    rel_x_px: int = 0
    rel_baseline_y_px: int = 0  # offset em relação à baseline pai (0 = mesma linha)
    scale: float = 1.0
    missing_chars: Tuple[str, ...] = ()
    # Sub-layouts recursivos
    slot_a: Optional["MeasuredSequence"] = None  # numerator / base / index
    slot_b: Optional["MeasuredSequence"] = None  # denominator / exponent / radicand
    divisor_y_offset_px: int = 0  # para fração: T - P = -D/2
    char_widths: Tuple[int, ...] = ()


@dataclass(frozen=True)
class MeasuredSequence:
    """Sequência medida de nós inline."""
    width_px: int
    ascent_px: int
    descent_px: int
    items: Tuple[MeasuredNode, ...] = ()

    @property
    def height_px(self) -> int:
        return self.ascent_px + self.descent_px


class LayoutMetricsCalculator:
    """
    Única fonte de verdade geométrica para Planner, FractionRenderer e RasterComposer.
    """

    FALLBACK_CHAR_ADVANCE_PX = 44
    DEFAULT_PAUTA_DISTANCE_PX = 140
    DIVISOR_EXTRA_WIDTH_PX = 10
    DIVISOR_STROKE_CENTER_Y = 116
    SUPERSCRIPT_SCALE = 0.72
    SUPERSCRIPT_V_OFFSET_PX = -38
    ROOT_INDEX_SCALE = 0.60
    ROOT_INDEX_V_OFFSET_PX = -34
    ROOT_OVERLINE_GAP_PX = 6

    def __init__(self, glyph_store: GlyphStore):
        self.glyph_store = glyph_store

    def measure_char(
        self,
        ch: str,
        scale: float,
        letter_spacing_px: int,
        word_spacing_px: int,
    ) -> Tuple[int, int, int, bool]:
        """Retorna (advance_px, ascent_px, descent_px, is_missing)."""
        if ch in WHITESPACE_CHARS:
            adv = self.glyph_store.get_advance_width(ch, word_spacing_px=word_spacing_px)
            w = max(1, int(round((adv or word_spacing_px) * scale)))
            return w, int(round(50 * scale)), int(round(20 * scale)), False

        adv = self.glyph_store.get_advance_width(ch, letter_spacing_px=letter_spacing_px)
        entry = self.glyph_store.get_entry(ch)
        if adv is None or entry is None:
            w = max(1, int(round((self.FALLBACK_CHAR_ADVANCE_PX + letter_spacing_px) * scale)))
            return w, int(round(65 * scale)), int(round(25 * scale)), True

        v0 = entry.primary_variant
        if v0 is not None and v0.bbox_height > 0:
            ascent = max(10, int(round((SPEC_BASELINE_Y - v0.bbox_top) * scale)))
            descent = max(5, int(round((v0.bbox_bottom - SPEC_BASELINE_Y + 1) * scale)))
        else:
            ascent = int(round(65 * scale))
            descent = int(round(25 * scale))
        return max(1, int(round(adv * scale))), ascent, descent, False

    def measure_text(
        self,
        text: str,
        scale: float,
        letter_spacing_px: int,
        word_spacing_px: int,
    ) -> Tuple[int, int, int, Tuple[int, ...], Tuple[str, ...]]:
        total_w = 0
        max_asc = int(round(55 * scale))
        max_desc = int(round(20 * scale))
        widths: List[int] = []
        missing: List[str] = []
        for ch in text:
            w, asc, desc, is_miss = self.measure_char(ch, scale, letter_spacing_px, word_spacing_px)
            widths.append(w)
            total_w += w
            max_asc = max(max_asc, asc)
            max_desc = max(max_desc, desc)
            if is_miss and ch not in missing:
                missing.append(ch)
        return total_w, max_asc, max_desc, tuple(widths), tuple(missing)

    def measure_node(
        self,
        node: Any,
        scale: float,
        letter_spacing_px: int,
        word_spacing_px: int,
        pauta_distance_px: int = DEFAULT_PAUTA_DISTANCE_PX,
        kind_override: Optional[str] = None,
    ) -> MeasuredNode:
        kind = kind_override or getattr(node, "kind", "text")

        if kind in ("text", "space"):
            txt = getattr(node, "text", str(node))
            w, asc, desc, widths, miss = self.measure_text(txt, scale, letter_spacing_px, word_spacing_px)
            return MeasuredNode(
                kind="space" if (len(txt) == 1 and txt in WHITESPACE_CHARS) else "text",
                width_px=w,
                ascent_px=asc,
                descent_px=desc,
                scale=scale,
                missing_chars=miss,
                char_widths=widths,
            )

        if kind == "symbol":
            sym = getattr(node, "symbol", "")
            w, asc, desc, widths, miss = self.measure_text(sym, scale, letter_spacing_px, word_spacing_px)
            return MeasuredNode(
                kind="symbol",
                width_px=w,
                ascent_px=asc,
                descent_px=desc,
                scale=scale,
                missing_chars=miss,
                char_widths=widths,
            )

        if kind == "fraction":
            # Regra das duas pautas: T = P - D/2; numerador em T (ou acima se aninhado), denominador em P
            num_seq = self.measure_inlines(
                node.numerator, scale, letter_spacing_px, word_spacing_px, pauta_distance_px
            )
            den_seq = self.measure_inlines(
                node.denominator, scale, letter_spacing_px, word_spacing_px, pauta_distance_px
            )
            extra = int(round(self.DIVISOR_EXTRA_WIDTH_PX * scale))
            total_w = max(num_seq.width_px, den_seq.width_px, int(round(40 * scale))) + 2 * extra

            # Se numerador/denominador contêm fração aninhada, garante separação vertical suficiente
            base_half_d = int(round((pauta_distance_px / 2.0) * 0.92))
            min_sep = num_seq.descent_px + den_seq.ascent_px + int(round(10 * scale))
            div_offset = -max(base_half_d, min_sep)
            num_gap = max(2, int(round(8 * scale)))

            ascent = abs(div_offset) + num_gap + num_seq.ascent_px
            descent = max(den_seq.descent_px, int(round(20 * scale)))
            miss = tuple(sorted(set(
                m for item in (num_seq.items + den_seq.items) for m in item.missing_chars
            )))
            return MeasuredNode(
                kind="fraction",
                width_px=total_w,
                ascent_px=ascent,
                descent_px=descent,
                scale=scale,
                missing_chars=miss,
                slot_a=num_seq,
                slot_b=den_seq,
                divisor_y_offset_px=div_offset,
            )

        if kind == "power":
            base_seq = self.measure_inlines(
                node.base, scale, letter_spacing_px, word_spacing_px, pauta_distance_px
            )
            exp_scale = scale * self.SUPERSCRIPT_SCALE
            exp_seq = self.measure_inlines(
                node.exponent, exp_scale, letter_spacing_px, word_spacing_px, pauta_distance_px
            )
            v_off = int(round(self.SUPERSCRIPT_V_OFFSET_PX * scale))
            total_w = max(int(round(16 * scale)), base_seq.width_px + exp_seq.width_px)
            ascent = max(base_seq.ascent_px, abs(v_off) + exp_seq.ascent_px)
            descent = max(base_seq.descent_px, max(0, v_off + exp_seq.descent_px))
            miss = tuple(sorted(set(
                m for item in (base_seq.items + exp_seq.items) for m in item.missing_chars
            )))
            return MeasuredNode(
                kind="power",
                width_px=total_w,
                ascent_px=ascent,
                descent_px=descent,
                scale=scale,
                missing_chars=miss,
                slot_a=base_seq,
                slot_b=exp_seq,
                divisor_y_offset_px=v_off,
            )

        if kind == "root":
            idx_scale = scale * self.ROOT_INDEX_SCALE
            idx_seq = self.measure_inlines(
                node.index, idx_scale, letter_spacing_px, word_spacing_px, pauta_distance_px
            ) if getattr(node, "index", None) else MeasuredSequence(0, 0, 0, ())
            rad_sym_w, rad_sym_asc, rad_sym_desc, rad_sym_miss = self.measure_char(
                "√", scale, letter_spacing_px, word_spacing_px
            )
            rad_seq = self.measure_inlines(
                node.radicand, scale, letter_spacing_px, word_spacing_px, pauta_distance_px
            )
            idx_w = idx_seq.width_px if idx_seq.width_px > 0 else 0
            total_w = idx_w + rad_sym_w + max(int(round(20 * scale)), rad_seq.width_px)
            ascent = max(
                rad_sym_asc,
                int(round(63 * scale)),
                rad_seq.ascent_px + int(round(self.ROOT_OVERLINE_GAP_PX * scale)),
                abs(int(round(self.ROOT_INDEX_V_OFFSET_PX * scale))) + idx_seq.ascent_px if idx_w > 0 else 0,
            )
            descent = max(rad_sym_desc, rad_seq.descent_px)
            miss_set = set(m for item in (idx_seq.items + rad_seq.items) for m in item.missing_chars)
            if rad_sym_miss:
                miss_set.add("√")
            return MeasuredNode(
                kind="root",
                width_px=total_w,
                ascent_px=ascent,
                descent_px=descent,
                scale=scale,
                missing_chars=tuple(sorted(miss_set)),
                slot_a=idx_seq,
                slot_b=rad_seq,
            )

        return MeasuredNode(kind=kind, width_px=0, ascent_px=0, descent_px=0, scale=scale)

    def measure_inlines(
        self,
        inlines: List[Any],
        scale: float,
        letter_spacing_px: int,
        word_spacing_px: int,
        pauta_distance_px: int = DEFAULT_PAUTA_DISTANCE_PX,
    ) -> MeasuredSequence:
        """Mede uma lista recursiva de InlineNodes com posicionamento relativo exato."""
        items: List[MeasuredNode] = []
        x = 0
        max_asc = int(round(55 * scale)) if inlines else 0
        max_desc = int(round(20 * scale)) if inlines else 0

        for node in inlines:
            measured = self.measure_node(
                node, scale, letter_spacing_px, word_spacing_px, pauta_distance_px
            )
            positioned = MeasuredNode(
                kind=measured.kind,
                width_px=measured.width_px,
                ascent_px=measured.ascent_px,
                descent_px=measured.descent_px,
                rel_x_px=x,
                rel_baseline_y_px=0,
                scale=measured.scale,
                missing_chars=measured.missing_chars,
                slot_a=measured.slot_a,
                slot_b=measured.slot_b,
                divisor_y_offset_px=measured.divisor_y_offset_px,
                char_widths=measured.char_widths,
            )
            items.append(positioned)
            x += measured.width_px
            max_asc = max(max_asc, measured.ascent_px)
            max_desc = max(max_desc, measured.descent_px)

        return MeasuredSequence(
            width_px=x,
            ascent_px=max_asc,
            descent_px=max_desc,
            items=tuple(items),
        )
