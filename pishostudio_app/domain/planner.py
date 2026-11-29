#!/usr/bin/env python3
"""
PISHO STUDIO — DETERMINISTIC DOCUMENT PLANNER
Calcula paginação, quebras de linha, posições tipográficas base e caixas de hit-testing
usando métricas reais do GlyphStore e as 21 linhas úteis de baseline_positions.json.

100% determinístico e 100% independente de Qt/PySide6.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from engines.glyph_store import GlyphStore, WHITESPACE_CHARS
from engines.layout_metrics import LayoutMetricsCalculator
from engines.paper_models import PaperModelSpec, get_paper_model
from engines.paths import (
    MARGIN_LEFT_PX,
    MARGIN_RIGHT_PX,
    PAGE_H_PX,
    PAGE_W_PX,
    WRITING_AREA_LEFT,
    WRITING_AREA_RIGHT,
    get_baseline_path,
)
from .hyphenator import BrazilianHyphenator
from .document import (
    BlockType,
    ColumnSectionMeta,
    Document,
    FractionNode,
    InlineNode,
    LogicalPosition,
    ParagraphBlock,
    PowerNode,
    RootNode,
    SymbolNode,
    TableData,
    TextRun,
)

WRITING_AREA_WIDTH = WRITING_AREA_RIGHT - WRITING_AREA_LEFT  # 2008 px


@dataclass(frozen=True)
class HitBox:
    """Caixa retangular determinística para seleção e hit-testing."""
    x_px: int
    y_px: int
    width_px: int
    height_px: int
    start_pos: LogicalPosition
    end_pos: LogicalPosition
    kind: str  # "char", "space", "symbol", "fraction", "fraction_num", "fraction_den", "power", "table_cell"...
    sub_boxes: Tuple["HitBox", ...] = ()


@dataclass(frozen=True)
class PlannedTableCell:
    """Célula planejada dentro de uma tabela manuscrita."""
    row_index: int
    col_index: int
    is_header: bool
    x_px: int
    y_px: int
    width_px: int
    height_px: int
    baseline_y_px: int
    content_x_px: int
    content_width_px: int
    inlines: Tuple[InlineNode, ...]
    start_pos: LogicalPosition
    end_pos: LogicalPosition


@dataclass(frozen=True)
class PlannedTableSegment:
    """Segmento (ou tabela inteira) posicionado em uma página específica."""
    block_index: int
    x_px: int
    y_px: int
    width_px: int
    height_px: int
    col_widths_px: Tuple[int, ...]
    row_tops_px: Tuple[int, ...]
    row_bottoms_px: Tuple[int, ...]
    row_baselines_px: Tuple[int, ...]
    cells: Tuple[PlannedTableCell, ...]
    show_outer_border: bool = True
    show_grid: bool = True


@dataclass(frozen=True)
class PlannedRule:
    """Traço divisório manuscrito opcional (ex: separador de colunas)."""
    x0_px: int
    y0_px: int
    x1_px: int
    y1_px: int
    seed_offset: int = 0


@dataclass(frozen=True)
class PlannedElement:
    """Um elemento posicionado deterministicamente em uma linha planejada."""
    kind: str  # "text", "space", "symbol", "fraction", "power", "root"
    block_index: int
    node_index: int
    text: str
    node: Optional[InlineNode]
    x_px: int
    y_px: int
    width_px: int
    height_px: int
    baseline_y_px: int
    start_pos: LogicalPosition
    end_pos: LogicalPosition
    hit_box: HitBox
    missing_chars: Tuple[str, ...] = ()
    scale_factor: float = 1.0


@dataclass
class PlannedLine:
    """Uma linha lógica mapeada para uma das pautas úteis de uma página."""
    page_number: int
    line_index_on_page: int  # índice na lista de pautas úteis
    baseline_y_px: int
    block_index: int
    elements: List[PlannedElement] = field(default_factory=list)
    occupied_width_px: int = 0
    ascent_px: int = 0
    descent_px: int = 0
    is_empty: bool = True
    col_left_px: int = WRITING_AREA_LEFT
    col_right_px: int = WRITING_AREA_RIGHT
    column_index: int = 0

    @property
    def start_pos(self) -> LogicalPosition:
        if self.elements:
            return self.elements[0].start_pos
        return LogicalPosition(block_index=self.block_index, node_index=0, char_offset=0)

    @property
    def end_pos(self) -> LogicalPosition:
        if self.elements:
            return self.elements[-1].end_pos
        return LogicalPosition(block_index=self.block_index, node_index=0, char_offset=0)


@dataclass
class PlannedPage:
    """Uma página planejada com linhas, tabelas e divisórias."""
    page_number: int  # 1-based
    lines: List[PlannedLine] = field(default_factory=list)
    usable_baselines: Tuple[int, ...] = ()
    tables: List[PlannedTableSegment] = field(default_factory=list)
    rules: List[PlannedRule] = field(default_factory=list)

    @property
    def occupied_lines(self) -> int:
        return len(self.lines)


@dataclass
class DocumentPlan:
    """Plano completo determinístico do documento."""
    pages: List[PlannedPage] = field(default_factory=list)
    total_pages: int = 0
    total_lines: int = 0
    missing_chars: Tuple[str, ...] = ()
    all_baselines: Tuple[int, ...] = ()
    usable_baselines: Tuple[int, ...] = ()
    paper_model: str = "agenda"
    page_width_px: int = PAGE_W_PX
    page_height_px: int = PAGE_H_PX


class DocumentPlanner:
    """
    Planejador determinístico de layout manuscrito.
    Não aplica jitter, variantes visuais ou seeds aleatórias.
    """

    FALLBACK_CHAR_ADVANCE_PX = 44
    DIVISOR_EXTRA_WIDTH_PX = 10
    SUPERSCRIPT_SCALE = 0.75
    LINE_HEIGHT_ESTIMATE_PX = 80
    MIN_VERTICAL_CLEARANCE_PX = 12

    def __init__(
        self,
        glyph_store: Optional[GlyphStore] = None,
        baseline_path: Optional[Path] = None,
    ):
        self.glyph_store = glyph_store or GlyphStore()
        self.metrics = LayoutMetricsCalculator(self.glyph_store)
        self.hyphenator = BrazilianHyphenator()
        self._custom_baseline_path = baseline_path is not None
        self.baseline_path = Path(baseline_path) if baseline_path else get_baseline_path()
        self.all_baselines, self.usable_baselines = self._load_baselines()

    def _effective_scale(self, doc: Document, model: Optional[PaperModelSpec] = None) -> float:
        m = model or get_paper_model(doc.render.paper_model)
        return doc.writing.global_scale * m.writing_scale_multiplier

    def _load_baselines(self) -> Tuple[Tuple[int, ...], Tuple[int, ...]]:
        with open(self.baseline_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        centers = tuple(int(c) for c in data["centers"])
        if len(centers) < 3:
            raise ValueError(f"baseline_positions.json inválido: {len(centers)} pautas")
        # Ignora a primeira (0) e a última (-1) -> 21 linhas úteis
        return centers, centers[1:-1]

    def _measure_char_advance(
        self,
        ch: str,
        doc: Document,
        scale_override: Optional[float] = None,
    ) -> Tuple[int, bool]:
        """Retorna (avanço_px_escalado, is_missing) via LayoutMetricsCalculator."""
        scale = scale_override if scale_override is not None else self._effective_scale(doc)
        w, _, _, is_miss = self.metrics.measure_char(
            ch, scale, doc.writing.letter_spacing_px, doc.writing.word_spacing_px
        )
        return w, is_miss

    def _measure_string(
        self,
        text: str,
        doc: Document,
        scale_override: Optional[float] = None,
    ) -> Tuple[int, List[int], Tuple[str, ...]]:
        scale = scale_override if scale_override is not None else self._effective_scale(doc)
        total, _, _, widths, miss = self.metrics.measure_text(
            text, scale, doc.writing.letter_spacing_px, doc.writing.word_spacing_px
        )
        return total, list(widths), miss

    def _measure_math_node(
        self,
        node: InlineNode,
        doc: Document,
        scale_override: Optional[float] = None,
        pauta_distance_px: Optional[int] = None,
    ) -> Tuple[int, Tuple[str, ...]]:
        model = get_paper_model(doc.render.paper_model)
        scale = scale_override if scale_override is not None else self._effective_scale(doc, model)
        pd = pauta_distance_px if pauta_distance_px is not None else model.default_pauta_distance_px
        m = self.metrics.measure_node(
            node, scale, doc.writing.letter_spacing_px, doc.writing.word_spacing_px,
            pauta_distance_px=pd,
        )
        return m.width_px, m.missing_chars

    def _tokenize_block_for_wrap(
        self,
        block_index: int,
        block: ParagraphBlock,
        doc: Document,
        model: Optional[PaperModelSpec] = None,
    ) -> List[Tuple[str, int, InlineNode, int, int, int, Tuple[str, ...], Optional[str]]]:
        """
        Divide os inlines de um bloco em unidades atômicas para quebra de linha:
        (kind, node_index, node, char_start, char_end, width_px, missing_chars, display_text).
        Fórmulas estruturadas permanecem atômicas.
        """
        m = model or get_paper_model(doc.render.paper_model)
        eff_scale = self._effective_scale(doc, m)
        units: List[Tuple[str, int, InlineNode, int, int, int, Tuple[str, ...], Optional[str]]] = []
        for n_idx, node in enumerate(block.inlines):
            if isinstance(node, TextRun):
                txt = node.text
                i = 0
                n = len(txt)
                while i < n:
                    if txt[i] in WHITESPACE_CHARS:
                        w, _ = self._measure_char_advance(txt[i], doc, eff_scale)
                        units.append(("space", n_idx, node, i, i + 1, w, (), None))
                        i += 1
                    else:
                        start = i
                        while i < n and txt[i] not in WHITESPACE_CHARS:
                            i += 1
                        word = txt[start:i]
                        w, _, miss = self._measure_string(word, doc, eff_scale)
                        units.append(("text", n_idx, node, start, i, w, miss, None))
            elif isinstance(node, SymbolNode):
                w, miss = self._measure_math_node(node, doc, eff_scale, m.default_pauta_distance_px)
                units.append(("symbol", n_idx, node, 0, 1, w, miss, None))
            elif isinstance(node, FractionNode):
                w, miss = self._measure_math_node(node, doc, eff_scale, m.default_pauta_distance_px)
                units.append(("fraction", n_idx, node, 0, 1, w, miss, None))
            elif isinstance(node, PowerNode):
                w, miss = self._measure_math_node(node, doc, eff_scale, m.default_pauta_distance_px)
                units.append(("power", n_idx, node, 0, 1, w, miss, None))
            elif isinstance(node, RootNode):
                w, miss = self._measure_math_node(node, doc, eff_scale, m.default_pauta_distance_px)
                units.append(("root", n_idx, node, 0, 1, w, miss, None))
        return units

    def _build_element(
        self,
        kind: str,
        block_index: int,
        node_index: int,
        node: InlineNode,
        char_start: int,
        char_end: int,
        x_px: int,
        baseline_y: int,
        width_px: int,
        missing_chars: Tuple[str, ...],
        doc: Document,
        display_text: Optional[str] = None,
        model: Optional[PaperModelSpec] = None,
        scale_factor: float = 1.0,
    ) -> PlannedElement:
        m = model or get_paper_model(doc.render.paper_model)
        eff_scale = self._effective_scale(doc, m) * scale_factor
        line_h_est = max(40, int(round(self.LINE_HEIGHT_ESTIMATE_PX * m.writing_scale_multiplier)))
        top_y = baseline_y - line_h_est
        h_px = line_h_est + max(15, int(round(25 * m.writing_scale_multiplier)))
        start_pos = LogicalPosition(block_index, node_index, char_start)
        end_pos = LogicalPosition(block_index, node_index, char_end)

        if kind in ("text", "space") and isinstance(node, TextRun):
            sub_txt = display_text if display_text is not None else node.text[char_start:char_end]
            _, char_widths, _ = self._measure_string(sub_txt, doc, eff_scale)
            cx = x_px
            char_boxes: List[HitBox] = []
            max_orig_len = max(0, char_end - char_start)
            for offset_delta, cw in enumerate(char_widths):
                mapped_off = min(offset_delta, max_orig_len)
                mapped_end = min(offset_delta + 1, max_orig_len)
                c_pos = LogicalPosition(block_index, node_index, char_start + mapped_off)
                c_end = LogicalPosition(block_index, node_index, char_start + mapped_end)
                char_boxes.append(HitBox(cx, top_y, cw, h_px, c_pos, c_end, kind))
                cx += cw
            hb = HitBox(x_px, top_y, width_px, h_px, start_pos, end_pos, kind, tuple(char_boxes))
            return PlannedElement(
                kind, block_index, node_index, sub_txt, node,
                x_px, top_y, width_px, h_px, baseline_y,
                start_pos, end_pos, hb, missing_chars,
            )

        if kind == "fraction" and isinstance(node, FractionNode):
            m_node = self.metrics.measure_node(
                node, eff_scale, doc.writing.letter_spacing_px, doc.writing.word_spacing_px,
                pauta_distance_px=m.default_pauta_distance_px,
            )
            num_txt = node.slot_text("numerator")
            den_txt = node.slot_text("denominator")
            num_w = m_node.slot_a.width_px if m_node.slot_a else 0
            den_w = m_node.slot_b.width_px if m_node.slot_b else 0
            _, num_cw, _ = self._measure_string(num_txt, doc, eff_scale)
            _, den_cw, _ = self._measure_string(den_txt, doc, eff_scale)
            num_top = baseline_y - m_node.ascent_px
            num_h = max(40, abs(m_node.divisor_y_offset_px))
            den_top = baseline_y + m_node.divisor_y_offset_px
            den_h = max(40, abs(m_node.divisor_y_offset_px) + m_node.descent_px)
            num_x = x_px + max(0, (width_px - num_w) // 2)
            den_x = x_px + max(0, (width_px - den_w) // 2)

            num_chars = tuple(
                HitBox(
                    num_x + sum(num_cw[:i]), num_top, num_cw[i], num_h,
                    LogicalPosition(block_index, node_index, 0, "numerator", i),
                    LogicalPosition(block_index, node_index, 0, "numerator", i + 1),
                    "char",
                )
                for i in range(len(num_cw))
            )
            den_chars = tuple(
                HitBox(
                    den_x + sum(den_cw[:i]), den_top, den_cw[i], den_h,
                    LogicalPosition(block_index, node_index, 0, "denominator", i),
                    LogicalPosition(block_index, node_index, 0, "denominator", i + 1),
                    "char",
                )
                for i in range(len(den_cw))
            )
            num_box = HitBox(
                x_px, num_top, width_px, num_h,
                LogicalPosition(block_index, node_index, 0, "numerator", 0),
                LogicalPosition(block_index, node_index, 0, "numerator", len(num_txt)),
                "fraction_num", num_chars,
            )
            den_box = HitBox(
                x_px, den_top, width_px, den_h,
                LogicalPosition(block_index, node_index, 0, "denominator", 0),
                LogicalPosition(block_index, node_index, 0, "denominator", len(den_txt)),
                "fraction_den", den_chars,
            )
            hb = HitBox(x_px, num_top, width_px, m_node.ascent_px + m_node.descent_px, start_pos, end_pos, "fraction", (num_box, den_box))
            return PlannedElement(
                "fraction", block_index, node_index, f"{num_txt}/{den_txt}", node,
                x_px, num_top, width_px, m_node.ascent_px + m_node.descent_px, baseline_y,
                start_pos, end_pos, hb, missing_chars, scale_factor=scale_factor,
            )

        if kind == "power" and isinstance(node, PowerNode):
            m_node = self.metrics.measure_node(
                node, eff_scale, doc.writing.letter_spacing_px, doc.writing.word_spacing_px,
                pauta_distance_px=m.default_pauta_distance_px,
            )
            base_txt = node.slot_text("base")
            exp_txt = node.slot_text("exponent")
            base_w = m_node.slot_a.width_px if m_node.slot_a else 0
            exp_w_scaled = m_node.slot_b.width_px if m_node.slot_b else 0
            _, base_cw, _ = self._measure_string(base_txt, doc, eff_scale)
            base_box = HitBox(
                x_px, top_y, base_w, h_px,
                LogicalPosition(block_index, node_index, 0, "base", 0),
                LogicalPosition(block_index, node_index, 0, "base", len(base_txt)),
                "power_base",
                tuple(
                    HitBox(
                        x_px + sum(base_cw[:i]), top_y, base_cw[i], h_px,
                        LogicalPosition(block_index, node_index, 0, "base", i),
                        LogicalPosition(block_index, node_index, 0, "base", i + 1),
                        "char",
                    )
                    for i in range(len(base_cw))
                ),
            )
            exp_x = x_px + base_w
            exp_top = baseline_y - m_node.ascent_px
            exp_box = HitBox(
                exp_x, exp_top, max(12, exp_w_scaled), 55,
                LogicalPosition(block_index, node_index, 0, "exponent", 0),
                LogicalPosition(block_index, node_index, 0, "exponent", len(exp_txt)),
                "power_exp",
            )
            hb = HitBox(x_px, exp_top, width_px, m_node.ascent_px + m_node.descent_px, start_pos, end_pos, "power", (base_box, exp_box))
            return PlannedElement(
                "power", block_index, node_index, f"{base_txt}^{exp_txt}", node,
                x_px, exp_top, width_px, m_node.ascent_px + m_node.descent_px, baseline_y,
                start_pos, end_pos, hb, missing_chars, scale_factor=scale_factor,
            )

        if kind == "root" and isinstance(node, RootNode):
            m_node = self.metrics.measure_node(
                node, eff_scale, doc.writing.letter_spacing_px, doc.writing.word_spacing_px,
                pauta_distance_px=m.default_pauta_distance_px,
            )
            idx_txt = node.slot_text("index")
            rad_txt = node.slot_text("radicand")
            idx_w_scaled = m_node.slot_a.width_px if m_node.slot_a else 0
            rad_sym_w, _ = self._measure_char_advance("√", doc, eff_scale)
            rad_x = x_px + idx_w_scaled + rad_sym_w
            rad_w = max(20, width_px - idx_w_scaled - rad_sym_w)
            root_top = baseline_y - m_node.ascent_px
            idx_box = HitBox(
                x_px, root_top, max(10, idx_w_scaled), 45,
                LogicalPosition(block_index, node_index, 0, "index", 0),
                LogicalPosition(block_index, node_index, 0, "index", len(idx_txt)),
                "root_index",
            )
            rad_box = HitBox(
                rad_x, top_y, rad_w, h_px,
                LogicalPosition(block_index, node_index, 0, "radicand", 0),
                LogicalPosition(block_index, node_index, 0, "radicand", len(rad_txt)),
                "root_radicand",
            )
            hb = HitBox(x_px, root_top, width_px, m_node.ascent_px + m_node.descent_px, start_pos, end_pos, "root", (idx_box, rad_box))
            return PlannedElement(
                "root", block_index, node_index, f"{idx_txt}√{rad_txt}", node,
                x_px, root_top, width_px, m_node.ascent_px + m_node.descent_px, baseline_y,
                start_pos, end_pos, hb, missing_chars, scale_factor=scale_factor,
            )

        # SymbolNode
        txt = node.symbol if isinstance(node, SymbolNode) else ""
        hb = HitBox(x_px, top_y, width_px, h_px, start_pos, end_pos, "symbol")
        return PlannedElement(
            "symbol", block_index, node_index, txt, node,
            x_px, top_y, width_px, h_px, baseline_y,
            start_pos, end_pos, hb, missing_chars,
        )

    def _wrap_units_with_hyphenation(
        self,
        units: List[Tuple[str, int, InlineNode, int, int, int, Tuple[str, ...], Optional[str]]],
        doc: Document,
        model: PaperModelSpec,
        eff_scale: float,
        area_left: Optional[int] = None,
        area_right: Optional[int] = None,
    ) -> List[List[Tuple[str, int, InlineNode, int, int, int, Tuple[str, ...], Optional[str]]]]:
        """Quebra unidades em linhas respeitando [area_left, area_right] e divisão silábica pt_BR."""
        left_x = model.writing_area_left if area_left is None else int(area_left)
        right_x = model.writing_area_right if area_right is None else int(area_right)
        max_line_w = max(40, right_x - left_x)
        wrapped_lines: List[List[Tuple[str, int, InlineNode, int, int, int, Tuple[str, ...], Optional[str]]]] = []
        cur_units: List[Tuple[str, int, InlineNode, int, int, int, Tuple[str, ...], Optional[str]]] = []
        x = left_x

        for unit in units:
            kind, n_idx, node, c_start, c_end, w_px, miss, disp = unit
            if (x + w_px) <= right_x:
                cur_units.append(unit)
                x += w_px
                continue

            if kind == "space":
                if cur_units:
                    wrapped_lines.append(cur_units)
                    cur_units = []
                x = left_x
                continue

            if kind == "text" and isinstance(node, TextRun):
                cur_start = c_start
                cur_text = disp if disp is not None else node.text[c_start:c_end]
                cur_w = w_px
                cur_miss = miss

                while cur_text:
                    rem_w = right_x - x
                    if cur_w <= rem_w:
                        cur_units.append(("text", n_idx, node, cur_start, c_end, cur_w, cur_miss, cur_text))
                        x += cur_w
                        break

                    split = None
                    if doc.writing.hyphenation_enabled and rem_w > 0:
                        split = self.hyphenator.find_best_split(
                            cur_text,
                            rem_w,
                            lambda s: self._measure_string(s, doc, eff_scale)[0],
                        )

                    if split is not None:
                        fit_w, _, fit_miss = self._measure_string(split.fit_text, doc, eff_scale)
                        split_end = min(c_end, cur_start + split.core_split_len)
                        cur_units.append(("text", n_idx, node, cur_start, split_end, fit_w, fit_miss, split.fit_text))
                        wrapped_lines.append(cur_units)
                        cur_units = []
                        x = left_x
                        cur_start = split_end
                        cur_text = split.rest_text
                        cur_w, _, cur_miss = self._measure_string(cur_text, doc, eff_scale)
                        continue

                    if cur_units:
                        wrapped_lines.append(cur_units)
                        cur_units = []
                        x = left_x
                        continue

                    # Fallback caractere a caractere para nunca ultrapassar a coluna/margem direita
                    acc_chars = ""
                    acc_w = 0
                    taken = 0
                    for ch in cur_text:
                        cw, _ = self._measure_char_advance(ch, doc, eff_scale)
                        if taken > 0 and (acc_w + cw) > max_line_w:
                            break
                        acc_chars += ch
                        acc_w += cw
                        taken += 1
                    seg_end = min(c_end, cur_start + taken)
                    _, _, seg_miss = self._measure_string(acc_chars, doc, eff_scale)
                    cur_units.append(("text", n_idx, node, cur_start, seg_end, acc_w, seg_miss, acc_chars))
                    cur_start = seg_end
                    cur_text = cur_text[taken:]
                    if cur_text:
                        wrapped_lines.append(cur_units)
                        cur_units = []
                        x = left_x
                        cur_w, _, cur_miss = self._measure_string(cur_text, doc, eff_scale)
                    else:
                        x += acc_w
                        break
                continue

            # Nó matemático atômico ou outro elemento não-textual
            if cur_units:
                wrapped_lines.append(cur_units)
                cur_units = []
                x = left_x
            cur_units.append(unit)
            x += w_px

        if cur_units:
            wrapped_lines.append(cur_units)
        return wrapped_lines

    @staticmethod
    def _compute_column_tracks(
        model: PaperModelSpec,
        meta: ColumnSectionMeta,
    ) -> List[Tuple[int, int]]:
        """Calcula os sub-intervalos horizontais [(left_px, right_px), ...] das colunas na região escolhida."""
        full_left = model.writing_area_left
        full_right = model.writing_area_right
        full_w = max(80, full_right - full_left)

        r0, r1 = meta.normalized_ratios()
        reg_left = full_left + int(round(full_w * r0))
        reg_right = full_left + int(round(full_w * r1))
        reg_w = max(80, reg_right - reg_left)

        cols = max(1, min(4, int(meta.columns)))
        if cols == 1:
            return [(reg_left, reg_right)]

        gap = max(18, int(round(meta.column_gap_px * model.writing_scale_multiplier)))
        total_gap = gap * (cols - 1)
        if total_gap >= reg_w - cols * 40:
            gap = max(8, (reg_w - cols * 40) // max(1, cols - 1))
            total_gap = gap * (cols - 1)

        col_w = max(40, (reg_w - total_gap) // cols)
        tracks: List[Tuple[int, int]] = []
        cx = reg_left
        for idx in range(cols):
            rx = reg_right if idx == cols - 1 else min(reg_right, cx + col_w)
            tracks.append((cx, rx))
            cx = rx + gap
        return tracks

    @staticmethod
    def _partition_blocks_into_columns(
        section_items: List[Tuple[int, ParagraphBlock]],
        num_cols: int,
        auto_balance: bool,
    ) -> List[List[Tuple[int, ParagraphBlock]]]:
        """Divide blocos de uma seção em colunas respeitando QUEBRA DE COLUNA ou balanceamento modular."""
        buckets: List[List[Tuple[int, ParagraphBlock]]] = [[] for _ in range(num_cols)]
        has_manual_breaks = any(b.block_type == BlockType.COLUMN_BREAK for _, b in section_items)
        if has_manual_breaks or not auto_balance:
            col_idx = 0
            for b_idx, block in section_items:
                if block.block_type == BlockType.COLUMN_BREAK:
                    col_idx = min(num_cols - 1, col_idx + 1)
                else:
                    buckets[col_idx].append((b_idx, block))
            return buckets

        # Agrupa em unidades lógicas separadas por linhas em branco para não quebrar um mesmo cálculo/tabela
        groups: List[List[Tuple[int, ParagraphBlock]]] = []
        cur_grp: List[Tuple[int, ParagraphBlock]] = []
        for item in section_items:
            _, blk = item
            is_blank = blk.block_type == BlockType.BLANK_LINE or (
                not blk.inlines and blk.table is None
            )
            if is_blank:
                if cur_grp:
                    groups.append(cur_grp)
                    cur_grp = []
            else:
                cur_grp.append(item)
        if cur_grp:
            groups.append(cur_grp)

        # Fallback: se só existe 1 grupo grande sem linhas em branco, distribui blocos individuais
        if len(groups) < num_cols and len(section_items) >= num_cols:
            non_blank = [it for it in section_items if it[1].block_type != BlockType.BLANK_LINE]
            if len(non_blank) >= num_cols:
                groups = [[it] for it in non_blank]

        def _group_weight(grp: List[Tuple[int, ParagraphBlock]]) -> int:
            w = 0
            for _, b in grp:
                if b.block_type == BlockType.TABLE and b.table is not None:
                    w += max(2, b.table.num_rows + (1 if b.table.title else 0))
                else:
                    w += max(1, (len(b.plain_text()) // 28) + 1)
            return w

        if len(groups) <= num_cols:
            for idx, grp in enumerate(groups):
                buckets[min(idx, num_cols - 1)].extend(grp)
            return buckets

        # Particionamento contíguo equilibrado mantendo a ordem de leitura (esquerda -> direita)
        weights = [_group_weight(g) for g in groups]
        total_w = sum(weights)
        target_per_col = total_w / float(num_cols)
        col_idx = 0
        acc_w = 0
        for g_idx, (grp, gw) in enumerate(zip(groups, weights)):
            if buckets[col_idx] and col_idx < num_cols - 1:
                remaining_groups = len(groups) - g_idx
                remaining_cols = num_cols - col_idx
                if (acc_w + gw * 0.5 > target_per_col) or (remaining_groups <= remaining_cols - 1):
                    col_idx += 1
                    acc_w = 0
                    if buckets[col_idx]:
                        pass
            if buckets[col_idx]:
                # Adiciona um espaço lógico entre exercícios na mesma coluna apenas se já tinha outro grupo
                pass
            buckets[col_idx].extend(grp)
            acc_w += gw
        return buckets

    def plan_document(self, doc: Document) -> DocumentPlan:
        """
        Gera o plano completo determinístico nas pautas úteis do modelo de papel
        selecionado, respeitando colunas modulares, tabelas manuscritas e limites rígidos.
        """
        model = get_paper_model(doc.render.paper_model)
        eff_scale = self._effective_scale(doc, model)
        pauta_d = model.default_pauta_distance_px
        min_clear = max(6, int(round(self.MIN_VERTICAL_CLEARANCE_PX * model.writing_scale_multiplier)))

        if model.id == "agenda" and self._custom_baseline_path:
            all_baselines = self.all_baselines
            usable_baselines = self.usable_baselines
            top_boundary_y = all_baselines[0]
            bottom_boundary_y = all_baselines[-1]
        else:
            all_baselines = model.all_baselines
            usable_baselines = model.usable_baselines
            top_boundary_y = model.writing_area_top
            bottom_boundary_y = model.writing_area_bottom

        pages: List[PlannedPage] = [PlannedPage(page_number=1, usable_baselines=usable_baselines)]
        missing_all: set[str] = set()
        lines_per_page = len(usable_baselines)

        def _ensure_page(page_idx: int) -> PlannedPage:
            while page_idx >= len(pages):
                pages.append(
                    PlannedPage(
                        page_number=len(pages) + 1,
                        usable_baselines=usable_baselines,
                    )
                )
            return pages[page_idx]

        def _allocate_pauta_state(
            state: List[object],  # [page_idx: int, next_pauta_idx: int, prev_bottom_y: Optional[int]]
            alloc_asc: int,
            alloc_desc: int,
            true_asc: int,
            true_desc: int,
        ) -> Tuple[int, int, int]:
            """Aloca (page_idx, pauta_idx, base_y) sem ultrapassar limites verticais nem colidir."""
            while True:
                p_i = int(state[0])
                n_i = int(state[1])
                prev_b = state[2]
                if n_i >= lines_per_page:
                    state[0] = p_i + 1
                    state[1] = 0
                    state[2] = None
                    _ensure_page(int(state[0]))
                    continue

                cand_y = usable_baselines[n_i]
                fits_top = (cand_y - true_asc) >= (top_boundary_y + 2)
                fits_bottom = (cand_y + true_desc) <= (bottom_boundary_y - 2)
                fits_prev = prev_b is None or (cand_y - alloc_asc) >= (int(prev_b) + min_clear)

                if not fits_bottom:
                    state[0] = p_i + 1
                    state[1] = 0
                    state[2] = None
                    _ensure_page(int(state[0]))
                    continue
                if fits_top and fits_prev:
                    state[1] = n_i + 1
                    return p_i, n_i, cand_y
                state[1] = n_i + 1

        empty_asc = max(24, int(round(40 * model.writing_scale_multiplier)))
        empty_desc = max(10, int(round(15 * model.writing_scale_multiplier)))

        def _emit_text_inlines(
            state: List[object],
            b_idx: int,
            inlines: List[InlineNode],
            area_left: int,
            area_right: int,
            col_idx: int,
        ) -> None:
            temp_block = ParagraphBlock(block_type=BlockType.PARAGRAPH, inlines=inlines)
            units = self._tokenize_block_for_wrap(b_idx, temp_block, doc, model)
            if not units:
                p_i, n_i, base_y = _allocate_pauta_state(state, empty_asc, empty_desc, empty_asc, empty_desc)
                pg = _ensure_page(p_i)
                pg.lines.append(
                    PlannedLine(
                        page_number=pg.page_number,
                        line_index_on_page=n_i,
                        baseline_y_px=base_y,
                        block_index=b_idx,
                        ascent_px=empty_asc,
                        descent_px=empty_desc,
                        is_empty=True,
                        col_left_px=area_left,
                        col_right_px=area_right,
                        column_index=col_idx,
                    )
                )
                state[2] = None
                return

            for _, _, _, _, _, _, miss, _ in units:
                missing_all.update(miss)

            wrapped_lines = self._wrap_units_with_hyphenation(
                units, doc, model, eff_scale, area_left=area_left, area_right=area_right
            )

            cap_asc = int(round(pauta_d * 0.65))
            cap_desc = int(round(pauta_d * 0.24))
            tall_asc_thr = int(round(pauta_d * 0.72))
            tall_desc_thr = int(round(pauta_d * 0.42))

            avail_line_w = max(60, area_right - area_left)
            for line_units in wrapped_lines:
                has_tall_math = any(k in ("fraction", "root") for k, *_ in line_units)
                max_asc = int(round(55 * eff_scale))
                max_desc = int(round(20 * eff_scale))
                unit_scales: List[Tuple[float, int]] = []
                for kind, _, node, c_start, c_end, u_w, _, disp in line_units:
                    fit_sf = 1.0
                    adj_w = u_w
                    if kind in ("text", "space") and isinstance(node, TextRun):
                        txt_slice = disp if disp is not None else node.text[c_start:c_end]
                        _, asc, desc, _, _ = self.metrics.measure_text(
                            txt_slice,
                            eff_scale,
                            doc.writing.letter_spacing_px,
                            doc.writing.word_spacing_px,
                        )
                    else:
                        if kind in ("fraction", "power", "root") and u_w > avail_line_w and len(line_units) == 1:
                            fit_sf = max(0.45, (avail_line_w - 8) / float(max(1, u_w)))
                        m_node = self.metrics.measure_node(
                            node,
                            eff_scale * fit_sf,
                            doc.writing.letter_spacing_px,
                            doc.writing.word_spacing_px,
                            pauta_distance_px=pauta_d,
                        )
                        adj_w = m_node.width_px
                        asc, desc = m_node.ascent_px, m_node.descent_px
                    unit_scales.append((fit_sf, adj_w))
                    max_asc = max(max_asc, asc)
                    max_desc = max(max_desc, desc)

                alloc_asc = max_asc if has_tall_math or max_asc > tall_asc_thr else min(max_asc, cap_asc)
                alloc_desc = max_desc if has_tall_math or max_desc > tall_desc_thr else min(max_desc, cap_desc)
                p_i, n_i, base_y = _allocate_pauta_state(state, alloc_asc, alloc_desc, max_asc, max_desc)
                pg = _ensure_page(p_i)
                planned_line = PlannedLine(
                    page_number=pg.page_number,
                    line_index_on_page=n_i,
                    baseline_y_px=base_y,
                    block_index=b_idx,
                    ascent_px=alloc_asc,
                    descent_px=alloc_desc,
                    is_empty=False,
                    col_left_px=area_left,
                    col_right_px=area_right,
                    column_index=col_idx,
                )

                cur_x = area_left
                for (kind, n_idx, node, c_start, c_end, _w_px, miss, disp), (fit_sf, adj_w) in zip(line_units, unit_scales):
                    missing_all.update(miss)
                    elem = self._build_element(
                        kind, b_idx, n_idx, node, c_start, c_end,
                        cur_x, base_y, adj_w, miss, doc,
                        display_text=disp, model=model, scale_factor=fit_sf,
                    )
                    planned_line.elements.append(elem)
                    cur_x += adj_w
                planned_line.occupied_width_px = cur_x - area_left
                pg.lines.append(planned_line)
                state[2] = base_y + alloc_desc

        def _emit_table_block(
            state: List[object],
            b_idx: int,
            tbl: TableData,
            area_left: int,
            area_right: int,
            col_idx: int,
        ) -> None:
            if not tbl.rows or tbl.num_cols == 0:
                return

            if tbl.title.strip():
                _emit_text_inlines(state, b_idx, [TextRun(tbl.title.strip())], area_left, area_right, col_idx)

            n_cols = tbl.num_cols
            pad_x = max(18, int(round(28 * eff_scale)))
            min_col_w = max(80, int(round(125 * eff_scale)))
            avail_w = max(120, area_right - area_left)

            # 1. Mede largura e altura real de cada célula
            col_max_w = [min_col_w for _ in range(n_cols)]
            row_measurements: List[Tuple[List[Tuple[int, int, int]], int, int]] = []
            for r_cells in tbl.rows:
                row_asc = int(round(56 * eff_scale))
                row_desc = int(round(20 * eff_scale))
                cell_dims: List[Tuple[int, int, int]] = []
                for c_idx in range(n_cols):
                    inls = r_cells[c_idx] if c_idx < len(r_cells) else []
                    seq = self.metrics.measure_inlines(
                        inls, eff_scale, doc.writing.letter_spacing_px, doc.writing.word_spacing_px,
                        pauta_distance_px=pauta_d,
                    )
                    for item in seq.items:
                        missing_all.update(item.missing_chars)
                    col_max_w[c_idx] = max(col_max_w[c_idx], seq.width_px + 2 * pad_x)
                    row_asc = max(row_asc, seq.ascent_px)
                    row_desc = max(row_desc, seq.descent_px)
                    cell_dims.append((seq.width_px, seq.ascent_px, seq.descent_px))
                row_measurements.append((cell_dims, row_asc, row_desc))

            total_tbl_w = sum(col_max_w)
            if total_tbl_w > avail_w:
                ratio = avail_w / float(total_tbl_w)
                col_widths = [max(42, int(round(w * ratio))) for w in col_max_w]
                diff = avail_w - sum(col_widths)
                if col_widths:
                    col_widths[-1] += diff
                total_tbl_w = sum(col_widths)
            else:
                col_widths = col_max_w

            tbl_x = area_left + max(0, min(int(round(18 * eff_scale)), avail_w - total_tbl_w))
            cap_tbl_asc = int(round(pauta_d * 0.62))
            cap_tbl_desc = int(round(pauta_d * 0.18))
            tall_asc_thr = int(round(pauta_d * 0.72))
            tall_desc_thr = int(round(pauta_d * 0.42))
            outer_pad = max(6, int(round(10 * eff_scale)))

            # 2. Aloca linhas nas pautas úteis, dividindo entre páginas se necessário (repetindo cabeçalho)
            seg_rows: List[Tuple[int, int, int, int, int, List[List[InlineNode]], List[Tuple[int, int, int]]]] = []
            current_seg_page: Optional[int] = None

            def _flush_segment() -> None:
                nonlocal current_seg_page
                if not seg_rows or current_seg_page is None:
                    return
                pg = _ensure_page(current_seg_page)
                row_tops: List[int] = []
                row_bots: List[int] = []
                row_bases: List[int] = []
                cells_out: List[PlannedTableCell] = []

                for k, (r_orig_idx, n_i, base_y, r_asc, r_desc, r_cells, c_dims) in enumerate(seg_rows):
                    # Bordas horizontais alinhadas com a pauta sem invadir caracteres
                    if k == 0:
                        r_top = max(top_boundary_y + 2, base_y - max(r_asc + outer_pad, int(round(pauta_d * 0.70))))
                    else:
                        r_top = row_bots[-1]
                    if k + 1 < len(seg_rows):
                        next_base = seg_rows[k + 1][2]
                        next_asc = seg_rows[k + 1][3]
                        ideal_below = base_y + max(int(round(r_desc * 0.85)) + 3, int(round(pauta_d * 0.22)))
                        max_above_next = next_base - min(next_asc + 4, int(round(pauta_d * 0.72)))
                        if next_asc > tall_asc_thr:
                            max_above_next = next_base - next_asc - 6
                        r_bot = min(ideal_below, max_above_next) if max_above_next > base_y + 10 else ideal_below
                    else:
                        r_bot = min(bottom_boundary_y - 2, base_y + max(r_desc + 6, int(round(pauta_d * 0.24))))

                    row_tops.append(r_top)
                    row_bots.append(r_bot)
                    row_bases.append(base_y)

                    cx = tbl_x
                    # Também cria elementos na PlannedLine para seleção/hit-testing unificado
                    pl_line = PlannedLine(
                        page_number=pg.page_number,
                        line_index_on_page=n_i,
                        baseline_y_px=base_y,
                        block_index=b_idx,
                        ascent_px=r_asc,
                        descent_px=r_desc,
                        is_empty=False,
                        col_left_px=tbl_x,
                        col_right_px=tbl_x + total_tbl_w,
                        column_index=col_idx,
                    )
                    for c_i in range(n_cols):
                        cw = col_widths[c_i]
                        inls = r_cells[c_i] if c_i < len(r_cells) else []
                        content_w = c_dims[c_i][0] if c_i < len(c_dims) else 0
                        # Centraliza conteúdo dentro da célula horizontalmente
                        cell_content_x = cx + max(6, (cw - content_w) // 2)
                        s_pos = LogicalPosition(b_idx, 0, 0, cell_row=r_orig_idx, cell_col=c_i)
                        e_pos = LogicalPosition(
                            b_idx, 0, len(ParagraphBlock(inlines=list(inls)).plain_text()),
                            cell_row=r_orig_idx, cell_col=c_i,
                        )
                        cells_out.append(
                            PlannedTableCell(
                                row_index=r_orig_idx,
                                col_index=c_i,
                                is_header=(tbl.has_header and r_orig_idx == 0),
                                x_px=cx,
                                y_px=r_top,
                                width_px=cw,
                                height_px=max(20, r_bot - r_top),
                                baseline_y_px=base_y,
                                content_x_px=cell_content_x,
                                content_width_px=content_w,
                                inlines=tuple(inls),
                                start_pos=s_pos,
                                end_pos=e_pos,
                            )
                        )
                        hb = HitBox(
                            cx, r_top, cw, max(20, r_bot - r_top),
                            s_pos, e_pos, "table_cell",
                        )
                        pl_line.elements.append(
                            PlannedElement(
                                kind="table_cell",
                                block_index=b_idx,
                                node_index=c_i,
                                text=ParagraphBlock(inlines=list(inls)).plain_text(),
                                node=inls[0] if len(inls) == 1 else None,
                                x_px=cx,
                                y_px=r_top,
                                width_px=cw,
                                height_px=max(20, r_bot - r_top),
                                baseline_y_px=base_y,
                                start_pos=s_pos,
                                end_pos=e_pos,
                                hit_box=hb,
                            )
                        )
                        cx += cw
                    pl_line.occupied_width_px = total_tbl_w
                    pg.lines.append(pl_line)

                seg_y0 = row_tops[0]
                seg_y1 = row_bots[-1]
                pg.tables.append(
                    PlannedTableSegment(
                        block_index=b_idx,
                        x_px=tbl_x,
                        y_px=seg_y0,
                        width_px=total_tbl_w,
                        height_px=max(24, seg_y1 - seg_y0),
                        col_widths_px=tuple(col_widths),
                        row_tops_px=tuple(row_tops),
                        row_bottoms_px=tuple(row_bots),
                        row_baselines_px=tuple(row_bases),
                        cells=tuple(cells_out),
                        show_outer_border=tbl.show_outer_border,
                        show_grid=tbl.show_grid,
                    )
                )
                seg_rows.clear()
                current_seg_page = None

            def _alloc_and_push_row(r_orig_idx: int) -> None:
                nonlocal current_seg_page
                c_dims, r_asc, r_desc = row_measurements[r_orig_idx]
                has_tall = any(
                    getattr(n, "kind", "") in ("fraction", "root")
                    for cell in tbl.rows[r_orig_idx]
                    for n in cell
                )
                req_asc = r_asc if (has_tall or r_asc > tall_asc_thr) else min(r_asc, cap_tbl_asc)
                req_desc = r_desc if (has_tall or r_desc > tall_desc_thr) else min(r_desc, cap_tbl_desc)
                p_i, n_i, base_y = _allocate_pauta_state(state, req_asc, req_desc, r_asc, r_desc)
                if current_seg_page is not None and p_i != current_seg_page:
                    _flush_segment()
                    if tbl.has_header and r_orig_idx > 0:
                        # Repete cabeçalho no topo da página seguinte para tabelas longas
                        _alloc_and_push_row(0)
                if current_seg_page is None:
                    current_seg_page = p_i
                seg_rows.append((r_orig_idx, n_i, base_y, r_asc, r_desc, tbl.rows[r_orig_idx], c_dims))
                state[2] = base_y + req_desc

            for r_idx in range(len(tbl.rows)):
                _alloc_and_push_row(r_idx)
            _flush_segment()

        def _emit_single_block(
            state: List[object],
            b_idx: int,
            block: ParagraphBlock,
            area_left: int,
            area_right: int,
            col_idx: int,
        ) -> None:
            if block.block_type == BlockType.PAGE_BREAK:
                pg = _ensure_page(int(state[0]))
                if pg.lines:
                    state[0] = int(state[0]) + 1
                    state[1] = 0
                    state[2] = None
                    _ensure_page(int(state[0]))
                return

            if block.block_type == BlockType.TABLE and block.table is not None:
                _emit_table_block(state, b_idx, block.table, area_left, area_right, col_idx)
                return

            if block.block_type == BlockType.BLANK_LINE or not block.inlines or (
                len(block.inlines) == 1 and isinstance(block.inlines[0], TextRun) and block.inlines[0].text == ""
            ):
                p_i, n_i, base_y = _allocate_pauta_state(state, empty_asc, empty_desc, empty_asc, empty_desc)
                pg = _ensure_page(p_i)
                pg.lines.append(
                    PlannedLine(
                        page_number=pg.page_number,
                        line_index_on_page=n_i,
                        baseline_y_px=base_y,
                        block_index=b_idx,
                        ascent_px=empty_asc,
                        descent_px=empty_desc,
                        is_empty=True,
                        col_left_px=area_left,
                        col_right_px=area_right,
                        column_index=col_idx,
                    )
                )
                state[2] = None
                return

            _emit_text_inlines(state, b_idx, block.inlines, area_left, area_right, col_idx)

        main_state: List[object] = [0, 0, None]  # [page_idx, next_pauta_idx, prev_bottom_y]
        b_idx = 0
        total_blocks = len(doc.blocks)

        while b_idx < total_blocks:
            block = doc.blocks[b_idx]

            if block.block_type == BlockType.COLUMNS_START:
                meta = block.column_meta or ColumnSectionMeta()
                section_items: List[Tuple[int, ParagraphBlock]] = []
                end_idx = b_idx + 1
                while end_idx < total_blocks and doc.blocks[end_idx].block_type != BlockType.COLUMNS_END:
                    section_items.append((end_idx, doc.blocks[end_idx]))
                    end_idx += 1

                tracks = self._compute_column_tracks(model, meta)
                buckets = self._partition_blocks_into_columns(section_items, len(tracks), meta.auto_balance)

                start_snapshot = [int(main_state[0]), int(main_state[1]), main_state[2]]
                col_end_states: List[List[object]] = []

                for c_idx, (c_left, c_right) in enumerate(tracks):
                    col_state: List[object] = list(start_snapshot)
                    for item_b_idx, item_blk in buckets[c_idx]:
                        _emit_single_block(col_state, item_b_idx, item_blk, c_left, c_right, c_idx)
                    col_end_states.append(col_state)

                # Divisória vertical manuscrita opcional entre colunas
                if meta.show_divider and len(tracks) > 1:
                    max_end_page = max(int(s[0]) for s in col_end_states)
                    for pg_i in range(int(start_snapshot[0]), max_end_page + 1):
                        pg = _ensure_page(pg_i)
                        for c_i in range(len(tracks) - 1):
                            div_x = (tracks[c_i][1] + tracks[c_i + 1][0]) // 2
                            col_lines = [
                                ln for ln in pg.lines
                                if any(ln.block_index == b_id for b_id, _ in section_items)
                            ]
                            if col_lines:
                                y_top = max(top_boundary_y + 4, min(ln.baseline_y_px - ln.ascent_px for ln in col_lines))
                                y_bot = min(bottom_boundary_y - 4, max(ln.baseline_y_px + ln.descent_px for ln in col_lines))
                                if y_bot > y_top + 20:
                                    pg.rules.append(PlannedRule(div_x, y_top, div_x, y_bot, seed_offset=pg_i * 17 + c_i))

                # Sincroniza o cursor principal após a coluna mais longa
                furthest = max(
                    col_end_states,
                    key=lambda s: (int(s[0]), int(s[1]), int(s[2]) if s[2] is not None else 0),
                )
                main_state = [int(furthest[0]), int(furthest[1]), furthest[2]]
                b_idx = end_idx + 1 if end_idx < total_blocks else total_blocks
                continue

            if block.block_type in (BlockType.COLUMN_BREAK, BlockType.COLUMNS_END):
                b_idx += 1
                continue

            _emit_single_block(
                main_state, b_idx, block,
                model.writing_area_left, model.writing_area_right, 0,
            )
            b_idx += 1

        # Remove última página apenas se estiver totalmente vazia além da página 1
        while len(pages) > 1 and not pages[-1].lines and not pages[-1].tables:
            pages.pop()

        return DocumentPlan(
            pages=pages,
            total_pages=len(pages),
            total_lines=sum(p.occupied_lines for p in pages),
            missing_chars=tuple(sorted(missing_all)),
            all_baselines=all_baselines,
            usable_baselines=usable_baselines,
            paper_model=model.id,
            page_width_px=model.width_px,
            page_height_px=model.height_px,
        )

    def hit_test(self, plan: DocumentPlan, page_number: int, x_px: int, y_px: int) -> LogicalPosition:
        """Converte coordenada (x_px, y_px) em página A4 para LogicalPosition exata (inclui colunas e tabelas)."""
        if page_number < 1 or page_number > len(plan.pages):
            return LogicalPosition(0, 0, 0)
        page = plan.pages[page_number - 1]
        if not page.lines:
            return LogicalPosition(0, 0, 0)

        # 1. Hit direto nas caixas exatas dos elementos (inclui células de tabela e numeradores)
        for ln in page.lines:
            for elem in ln.elements:
                if (
                    elem.x_px <= x_px <= elem.x_px + elem.width_px
                    and elem.y_px <= y_px <= elem.y_px + elem.height_px
                ):
                    return self._hit_test_element(elem, x_px, y_px)

        # 2. Fallback: prioriza linhas próximas verticalmente e dentro da coluna clicada
        min_v = min(abs(ln.baseline_y_px - y_px) for ln in page.lines)
        near_lines = [ln for ln in page.lines if abs(ln.baseline_y_px - y_px) <= min_v + 35]
        in_col = [ln for ln in near_lines if ln.col_left_px - 20 <= x_px <= ln.col_right_px + 20]
        candidates = in_col or near_lines or page.lines
        line = min(
            candidates,
            key=lambda ln: (
                abs(ln.baseline_y_px - y_px),
                0 if ln.col_left_px <= x_px <= ln.col_right_px else min(abs(x_px - ln.col_left_px), abs(x_px - ln.col_right_px)),
            ),
        )
        if not line.elements:
            return line.start_pos

        if x_px <= line.elements[0].x_px:
            return line.elements[0].start_pos
        if x_px >= line.elements[-1].x_px + line.elements[-1].width_px:
            return line.elements[-1].end_pos

        for elem in line.elements:
            if elem.x_px <= x_px <= elem.x_px + elem.width_px:
                return self._hit_test_element(elem, x_px, y_px)

        return line.end_pos

    def get_cursor_caret_rect(self, plan: DocumentPlan, pos: LogicalPosition) -> Optional[Tuple[int, int, int, int, int]]:
        """
        Retorna (page_number, x_px, top_y_px, width_px, height_px) para desenhar o cursor
        diretamente no preview manuscrito na posição lógica atual.
        """
        for page in plan.pages:
            for ln in page.lines:
                if ln.block_index != pos.block_index:
                    continue
                if pos.cell_row >= 0 and ln.elements:
                    for elem in ln.elements:
                        if elem.kind == "table_cell" and elem.start_pos.cell_row == pos.cell_row and elem.start_pos.cell_col == pos.cell_col:
                            cx = elem.x_px + max(8, elem.width_px // 2)
                            return (page.page_number, cx, ln.baseline_y_px - max(45, ln.ascent_px), 4, max(60, ln.ascent_px + ln.descent_px))
                if not ln.elements:
                    if ln.is_empty:
                        return (page.page_number, ln.col_left_px, ln.baseline_y_px - max(45, ln.ascent_px), 4, max(60, ln.ascent_px + ln.descent_px))
                    continue

                # Verifica se a linha contém o offset procurado
                last_el = ln.elements[-1]
                for elem in ln.elements:
                    if elem.node_index != pos.node_index:
                        continue
                    if elem.kind in ("text", "space") and elem.hit_box.sub_boxes:
                        if elem.start_pos.char_offset <= pos.char_offset <= elem.end_pos.char_offset:
                            for cb in elem.hit_box.sub_boxes:
                                if pos.char_offset == cb.start_pos.char_offset:
                                    return (page.page_number, cb.x_px, cb.y_px, 4, cb.height_px)
                            return (page.page_number, elem.x_px + elem.width_px, elem.y_px, 4, elem.height_px)
                    elif elem.start_pos.node_index == pos.node_index:
                        cx = elem.x_px if pos.char_offset == 0 else (elem.x_px + elem.width_px)
                        return (page.page_number, cx, elem.y_px, 4, elem.height_px)

                if pos.node_index > last_el.node_index:
                    return (page.page_number, last_el.x_px + last_el.width_px, ln.baseline_y_px - max(45, ln.ascent_px), 4, max(60, ln.ascent_px + ln.descent_px))
        return None

    def get_selection_rects(
        self,
        plan: DocumentPlan,
        anchor: LogicalPosition,
        focus: LogicalPosition,
    ) -> Dict[int, List[Tuple[int, int, int, int]]]:
        """Retorna retângulos por página [(x, y, w, h), ...] cobrindo o intervalo selecionado."""
        key_a = (anchor.block_index, anchor.cell_row, anchor.cell_col, anchor.node_index, anchor.char_offset, anchor.sub_offset)
        key_b = (focus.block_index, focus.cell_row, focus.cell_col, focus.node_index, focus.char_offset, focus.sub_offset)
        start_p, end_p = (anchor, focus) if key_a <= key_b else (focus, anchor)
        rects_by_page: Dict[int, List[Tuple[int, int, int, int]]] = {}

        s_key = (start_p.block_index, start_p.node_index, start_p.char_offset)
        e_key = (end_p.block_index, end_p.node_index, end_p.char_offset)

        for page in plan.pages:
            for ln in page.lines:
                if ln.block_index < start_p.block_index or ln.block_index > end_p.block_index:
                    continue
                if not ln.elements:
                    if start_p.block_index < ln.block_index < end_p.block_index:
                        top = max(0, ln.baseline_y_px - ln.ascent_px - 4)
                        rects_by_page.setdefault(page.page_number, []).append(
                            (ln.col_left_px, top, max(40, (ln.col_right_px - ln.col_left_px) // 3), max(36, ln.ascent_px + ln.descent_px + 8))
                        )
                    continue

                row_x0: Optional[int] = None
                row_x1: Optional[int] = None
                row_top = max(0, ln.baseline_y_px - ln.ascent_px - 4)
                row_bot = ln.baseline_y_px + ln.descent_px + 4

                for elem in ln.elements:
                    if elem.kind == "table_cell":
                        el_in = (
                            (start_p.block_index < ln.block_index < end_p.block_index)
                            or (ln.block_index == start_p.block_index == end_p.block_index and (
                                elem.start_pos.cell_row, elem.start_pos.cell_col
                            ) >= (start_p.cell_row, start_p.cell_col) and (
                                elem.start_pos.cell_row, elem.start_pos.cell_col
                            ) <= (end_p.cell_row, end_p.cell_col))
                            or (ln.block_index == start_p.block_index != end_p.block_index and (elem.start_pos.cell_row, elem.start_pos.cell_col) >= (start_p.cell_row, start_p.cell_col))
                            or (ln.block_index == end_p.block_index != start_p.block_index and (elem.start_pos.cell_row, elem.start_pos.cell_col) <= (end_p.cell_row, end_p.cell_col))
                        )
                        if el_in:
                            rects_by_page.setdefault(page.page_number, []).append(
                                (elem.x_px, elem.y_px, elem.width_px, elem.height_px)
                            )
                        continue

                    if elem.kind in ("text", "space") and elem.hit_box.sub_boxes:
                        for cb in elem.hit_box.sub_boxes:
                            c_s = (cb.start_pos.block_index, cb.start_pos.node_index, cb.start_pos.char_offset)
                            c_e = (cb.end_pos.block_index, cb.end_pos.node_index, cb.end_pos.char_offset)
                            if c_e > s_key and c_s < e_key:
                                row_x0 = cb.x_px if row_x0 is None else min(row_x0, cb.x_px)
                                row_x1 = (cb.x_px + cb.width_px) if row_x1 is None else max(row_x1, cb.x_px + cb.width_px)
                                row_top = min(row_top, cb.y_px)
                                row_bot = max(row_bot, cb.y_px + cb.height_px)
                    else:
                        el_s = (elem.start_pos.block_index, elem.start_pos.node_index, elem.start_pos.char_offset)
                        el_e = (elem.end_pos.block_index, elem.end_pos.node_index, elem.end_pos.char_offset)
                        if el_e > s_key and el_s < e_key:
                            row_x0 = elem.x_px if row_x0 is None else min(row_x0, elem.x_px)
                            row_x1 = (elem.x_px + elem.width_px) if row_x1 is None else max(row_x1, elem.x_px + elem.width_px)
                            row_top = min(row_top, elem.y_px)
                            row_bot = max(row_bot, elem.y_px + elem.height_px)

                if row_x0 is not None and row_x1 is not None and row_x1 > row_x0:
                    rects_by_page.setdefault(page.page_number, []).append(
                        (row_x0, row_top, row_x1 - row_x0, max(24, row_bot - row_top))
                    )

        return rects_by_page

    def _hit_test_element(self, elem: PlannedElement, x_px: int, y_px: int) -> LogicalPosition:
        hb = elem.hit_box
        if hb.kind in ("text", "space") and hb.sub_boxes:
            for cb in hb.sub_boxes:
                if cb.x_px <= x_px <= cb.x_px + cb.width_px:
                    mid = cb.x_px + cb.width_px / 2.0
                    return cb.start_pos if x_px < mid else cb.end_pos
            return elem.end_pos

        if hb.kind == "fraction" and hb.sub_boxes:
            num_box, den_box = hb.sub_boxes[0], hb.sub_boxes[1]
            target_slot = num_box if y_px <= elem.baseline_y_px - 60 else den_box
            for cb in target_slot.sub_boxes:
                if cb.x_px <= x_px <= cb.x_px + cb.width_px:
                    mid = cb.x_px + cb.width_px / 2.0
                    return cb.start_pos if x_px < mid else cb.end_pos
            if x_px < target_slot.x_px + target_slot.width_px / 2.0:
                return target_slot.start_pos
            return target_slot.end_pos

        if hb.kind == "power" and hb.sub_boxes:
            base_box, exp_box = hb.sub_boxes[0], hb.sub_boxes[1]
            if x_px >= exp_box.x_px:
                return exp_box.start_pos if x_px < exp_box.x_px + exp_box.width_px / 2.0 else exp_box.end_pos
            for cb in base_box.sub_boxes:
                if cb.x_px <= x_px <= cb.x_px + cb.width_px:
                    mid = cb.x_px + cb.width_px / 2.0
                    return cb.start_pos if x_px < mid else cb.end_pos
            return base_box.end_pos

        if hb.kind == "root" and hb.sub_boxes:
            idx_box, rad_box = hb.sub_boxes[0], hb.sub_boxes[1]
            if x_px < rad_box.x_px and y_px < elem.baseline_y_px - 40:
                return idx_box.start_pos
            return rad_box.start_pos if x_px < rad_box.x_px + rad_box.width_px / 2.0 else rad_box.end_pos

        mid = elem.x_px + elem.width_px / 2.0
        return elem.start_pos if x_px < mid else elem.end_pos
