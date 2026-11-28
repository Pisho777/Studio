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
    Document,
    FractionNode,
    InlineNode,
    LogicalPosition,
    ParagraphBlock,
    PowerNode,
    RootNode,
    SymbolNode,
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
    kind: str  # "char", "space", "symbol", "fraction", "fraction_num", "fraction_den", "power", ...
    sub_boxes: Tuple["HitBox", ...] = ()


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


@dataclass
class PlannedLine:
    """Uma linha lógica mapeada para uma das 21 pautas úteis de uma página."""
    page_number: int
    line_index_on_page: int  # 0..20 (índice na lista de pautas úteis)
    baseline_y_px: int
    block_index: int
    elements: List[PlannedElement] = field(default_factory=list)
    occupied_width_px: int = 0
    ascent_px: int = 0
    descent_px: int = 0
    is_empty: bool = True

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
    """Uma página A4 planejada (21 pautas úteis)."""
    page_number: int  # 1-based
    lines: List[PlannedLine] = field(default_factory=list)
    usable_baselines: Tuple[int, ...] = ()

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
    ) -> PlannedElement:
        m = model or get_paper_model(doc.render.paper_model)
        eff_scale = self._effective_scale(doc, m)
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
                start_pos, end_pos, hb, missing_chars,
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
                start_pos, end_pos, hb, missing_chars,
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
                start_pos, end_pos, hb, missing_chars,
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
    ) -> List[List[Tuple[str, int, InlineNode, int, int, int, Tuple[str, ...], Optional[str]]]]:
        """Quebra unidades em linhas respeitando a largura útil e divisão silábica pt_BR."""
        left_x = model.writing_area_left
        right_x = model.writing_area_right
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

                    # Linha vazia e palavra ainda maior que a largura útil inteira sem divisão válida:
                    # fallback caractere a caractere para nunca ultrapassar a margem direita.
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

    def plan_document(self, doc: Document) -> DocumentPlan:
        """
        Gera o plano completo determinístico nas pautas úteis do modelo de papel
        selecionado, respeitando limites rígidos e dimensões reais dos elementos.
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

        pages: List[PlannedPage] = []
        missing_all: set[str] = set()
        lines_per_page = len(usable_baselines)

        current_page = PlannedPage(page_number=1, usable_baselines=usable_baselines)
        next_pauta_idx = 0
        prev_bottom_y: Optional[int] = None

        def _start_new_page() -> None:
            nonlocal current_page, next_pauta_idx, prev_bottom_y
            pages.append(current_page)
            current_page = PlannedPage(
                page_number=len(pages) + 1,
                usable_baselines=usable_baselines,
            )
            next_pauta_idx = 0
            prev_bottom_y = None

        def _allocate_pauta(
            alloc_asc: int,
            alloc_desc: int,
            true_asc: int,
            true_desc: int,
        ) -> Tuple[int, int]:
            """Encontra a primeira pauta útil válida sem colisão vertical nem invasão de limites."""
            nonlocal next_pauta_idx
            while True:
                if next_pauta_idx >= lines_per_page:
                    _start_new_page()
                cand_idx = next_pauta_idx
                cand_y = usable_baselines[cand_idx]

                # Limites absolutos da folha (com extensão real sem truncamento)
                fits_top = (cand_y - true_asc) >= (top_boundary_y + 2)
                fits_bottom = (cand_y + true_desc) <= (bottom_boundary_y - 2)
                # Sem colisão com a linha anterior na mesma página
                fits_prev = (
                    prev_bottom_y is None
                    or (cand_y - alloc_asc) >= (prev_bottom_y + min_clear)
                )

                if not fits_bottom:
                    _start_new_page()
                    continue
                if fits_top and fits_prev:
                    next_pauta_idx = cand_idx + 1
                    return cand_idx, cand_y
                next_pauta_idx += 1

        empty_asc = max(24, int(round(40 * model.writing_scale_multiplier)))
        empty_desc = max(10, int(round(15 * model.writing_scale_multiplier)))

        for b_idx, block in enumerate(doc.blocks):
            if block.block_type == BlockType.PAGE_BREAK:
                if current_page.lines:
                    _start_new_page()
                continue
            if block.block_type == BlockType.BLANK_LINE or not block.inlines or (
                len(block.inlines) == 1 and isinstance(block.inlines[0], TextRun) and block.inlines[0].text == ""
            ):
                p_idx, base_y = _allocate_pauta(empty_asc, empty_desc, empty_asc, empty_desc)
                current_page.lines.append(
                    PlannedLine(
                        page_number=current_page.page_number,
                        line_index_on_page=p_idx,
                        baseline_y_px=base_y,
                        block_index=b_idx,
                        ascent_px=empty_asc,
                        descent_px=empty_desc,
                        is_empty=True,
                    )
                )
                prev_bottom_y = None
                continue

            units = self._tokenize_block_for_wrap(b_idx, block, doc, model)
            if not units:
                p_idx, base_y = _allocate_pauta(empty_asc, empty_desc, empty_asc, empty_desc)
                current_page.lines.append(
                    PlannedLine(
                        page_number=current_page.page_number,
                        line_index_on_page=p_idx,
                        baseline_y_px=base_y,
                        block_index=b_idx,
                        ascent_px=empty_asc,
                        descent_px=empty_desc,
                        is_empty=True,
                    )
                )
                prev_bottom_y = None
                continue

            for _, _, _, _, _, _, miss, _ in units:
                missing_all.update(miss)

            wrapped_lines = self._wrap_units_with_hyphenation(units, doc, model, eff_scale)

            # 2. Mede extensão vertical real de cada linha quebrada e aloca pauta sem colisão
            cap_asc = int(round(pauta_d * 0.65))
            cap_desc = int(round(pauta_d * 0.24))
            tall_asc_thr = int(round(pauta_d * 0.72))
            tall_desc_thr = int(round(pauta_d * 0.42))

            for line_units in wrapped_lines:
                has_tall_math = any(k in ("fraction", "root") for k, *_ in line_units)
                max_asc = int(round(55 * eff_scale))
                max_desc = int(round(20 * eff_scale))
                for kind, _, node, c_start, c_end, _, _, disp in line_units:
                    if kind in ("text", "space") and isinstance(node, TextRun):
                        txt_slice = disp if disp is not None else node.text[c_start:c_end]
                        _, asc, desc, _, _ = self.metrics.measure_text(
                            txt_slice,
                            eff_scale,
                            doc.writing.letter_spacing_px,
                            doc.writing.word_spacing_px,
                        )
                    else:
                        m_node = self.metrics.measure_node(
                            node,
                            eff_scale,
                            doc.writing.letter_spacing_px,
                            doc.writing.word_spacing_px,
                            pauta_distance_px=pauta_d,
                        )
                        asc, desc = m_node.ascent_px, m_node.descent_px
                    max_asc = max(max_asc, asc)
                    max_desc = max(max_desc, desc)

                alloc_asc = max_asc if has_tall_math or max_asc > tall_asc_thr else min(max_asc, cap_asc)
                alloc_desc = max_desc if has_tall_math or max_desc > tall_desc_thr else min(max_desc, cap_desc)
                p_idx, base_y = _allocate_pauta(alloc_asc, alloc_desc, max_asc, max_desc)
                planned_line = PlannedLine(
                    page_number=current_page.page_number,
                    line_index_on_page=p_idx,
                    baseline_y_px=base_y,
                    block_index=b_idx,
                    ascent_px=alloc_asc,
                    descent_px=alloc_desc,
                    is_empty=False,
                )

                cur_x = model.writing_area_left
                for kind, n_idx, node, c_start, c_end, w_px, miss, disp in line_units:
                    missing_all.update(miss)
                    elem = self._build_element(
                        kind, b_idx, n_idx, node, c_start, c_end,
                        cur_x, base_y, w_px, miss, doc,
                        display_text=disp, model=model,
                    )
                    planned_line.elements.append(elem)
                    cur_x += w_px
                planned_line.occupied_width_px = cur_x - model.writing_area_left
                current_page.lines.append(planned_line)
                prev_bottom_y = base_y + alloc_desc

        if current_page.lines or not pages:
            pages.append(current_page)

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
        """Converte coordenada (x_px, y_px) em página A4 para LogicalPosition exata."""
        if page_number < 1 or page_number > len(plan.pages):
            return LogicalPosition(0, 0, 0)
        page = plan.pages[page_number - 1]
        if not page.lines:
            return LogicalPosition(0, 0, 0)

        # 1. Primeiro verifica hit direto nas caixas dos elementos (inclui numerador de fração acima da baseline)
        for ln in page.lines:
            for elem in ln.elements:
                if (
                    elem.x_px <= x_px <= elem.x_px + elem.width_px
                    and elem.y_px <= y_px <= elem.y_px + elem.height_px
                ):
                    return self._hit_test_element(elem, x_px, y_px)

        # 2. Fallback: seleciona linha pela baseline mais próxima
        line = min(page.lines, key=lambda ln: abs(ln.baseline_y_px - y_px))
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
