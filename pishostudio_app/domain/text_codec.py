#!/usr/bin/env python3
"""
PISHO STUDIO — UNIFIED TEXT <-> DOCUMENT CODEC
Fonte única de verdade para converter texto estruturado (.txt / Editor / CLI)
em blocos do Document (parágrafos, matemática, tabelas e colunas modulares).

Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Dict, List, Optional, Tuple

from .document import (
    BlockType,
    ColumnSectionMeta,
    InlineNode,
    MathSettings,
    ParagraphBlock,
    TableData,
    TextRun,
)
from .math_converter import _convert_latex_constructs, detect_table_from_text
from .math_parser import parse_mixed_line_to_inlines

PAGE_BREAK_TOKEN = "=== QUEBRA DE PÁGINA ==="
COLUMN_BREAK_TOKEN = "--- PRÓXIMA COLUNA ---"
COLUMNS_END_TOKEN = "=== FIM COLUNAS ==="
TABLE_END_TOKEN = "=== FIM TABELA ==="

_LATEX_HINT_RE = re.compile(
    r"(?:\\(?:d|t)?frac\b|\\sqrt\b|\\times\b|\\cdot\b|\\div\b|\\pm\b|\\neq\b|\\leq\b|\\geq\b|\\approx\b|\\Delta\b|\\cap\b|\\cup\b|\$[^$\n]+\$)"
)


@dataclass(frozen=True)
class ParsedTextResult:
    """Resultado completo do parsing de texto estruturado em blocos + mapa de linhas."""
    blocks: List[ParagraphBlock]
    line_map: List[Tuple[int, int]]     # linha_idx -> (block_index, cell_row_ou_-1)
    block_first_line: Dict[int, int]    # block_index -> 1ª linha no texto


def _maybe_normalize_latex(line: str, enabled: bool) -> str:
    if not enabled or not _LATEX_HINT_RE.search(line):
        return line
    return _convert_latex_constructs(line)


def _parse_table_rows_lines(
    row_lines: List[str],
    ms: MathSettings,
    smart_latex: bool = False,
) -> List[List[List[InlineNode]]]:
    parsed_rows: List[List[List[InlineNode]]] = []
    delim = "\t" if any("\t" in r for r in row_lines) else ("|" if any("|" in r for r in row_lines) else "\t")
    for r_ln in row_lines:
        if delim == "|":
            raw_cells = [c.strip() for c in r_ln.strip().strip("|").split("|")]
        else:
            raw_cells = [c.strip() for c in r_ln.split(delim)]
        parsed_cells = [
            parse_mixed_line_to_inlines(
                _maybe_normalize_latex(c_txt, smart_latex),
                fraction_enabled=ms.fraction_enabled and ms.auto_fraction,
                power_enabled=ms.power_enabled,
                root_enabled=ms.root_enabled,
            )
            for c_txt in raw_cells
        ]
        parsed_rows.append(parsed_cells)

    max_c = max((len(r) for r in parsed_rows), default=0)
    for r in parsed_rows:
        while len(r) < max_c:
            r.append([TextRun("")])
    return parsed_rows


def _looks_like_implicit_table_row(line: str) -> bool:
    s = line.strip()
    if not s or s.startswith("===") or s.startswith("---"):
        return False
    if "\t" in line and len([p for p in line.split("\t") if p.strip()]) >= 2:
        return True
    if "|" in s and len([p for p in s.strip("|").split("|") if p.strip()]) >= 2:
        # Evita confundir decomposição MMC com uma única barra e múltiplas vírgulas?
        # Não: "x | y" e "30, 75 | 2" têm 2 colunas; só agrupa se houver >=2 linhas seguidas
        return True
    return False


def parse_text_to_blocks(
    text: str,
    math_settings: Optional[MathSettings] = None,
    *,
    smart_latex: bool = False,
    auto_detect_tables: bool = False,
) -> ParsedTextResult:
    """
    Converte texto plano/estruturado em lista determinística de ParagraphBlock,
    preservando quebras de página, colunas modulares, tabelas manuscritas e matemática.
    """
    ms = math_settings or MathSettings()
    raw_lines = text.split("\n")
    new_blocks: List[ParagraphBlock] = []
    new_line_map: List[Tuple[int, int]] = []
    new_first_line: Dict[int, int] = {}

    i = 0
    n = len(raw_lines)
    while i < n:
        ln = raw_lines[i]
        s = ln.strip()
        b_idx = len(new_blocks)
        new_first_line[b_idx] = i

        if s == PAGE_BREAK_TOKEN:
            new_blocks.append(ParagraphBlock(block_type=BlockType.PAGE_BREAK, inlines=[]))
            new_line_map.append((b_idx, -1))
            i += 1
            continue

        if s == COLUMN_BREAK_TOKEN:
            new_blocks.append(ParagraphBlock(block_type=BlockType.COLUMN_BREAK, inlines=[]))
            new_line_map.append((b_idx, -1))
            i += 1
            continue

        if s == COLUMNS_END_TOKEN:
            new_blocks.append(ParagraphBlock(block_type=BlockType.COLUMNS_END, inlines=[]))
            new_line_map.append((b_idx, -1))
            i += 1
            continue

        col_meta = ColumnSectionMeta.from_editor_token(s)
        if col_meta is not None:
            new_blocks.append(ParagraphBlock(block_type=BlockType.COLUMNS_START, inlines=[], column_meta=col_meta))
            new_line_map.append((b_idx, -1))
            i += 1
            continue

        if s.startswith("=== TABELA") and s.endswith("==="):
            title = ""
            if s.startswith("=== TABELA:") and len(s) > len("=== TABELA:") + 3:
                title = s[len("=== TABELA:") : -3].strip()
            new_line_map.append((b_idx, -1))
            i += 1
            row_lines: List[str] = []
            while i < n and raw_lines[i].strip() != TABLE_END_TOKEN:
                if raw_lines[i].strip():
                    row_lines.append(raw_lines[i])
                new_line_map.append((b_idx, max(0, len(row_lines) - 1)))
                i += 1
            if i < n and raw_lines[i].strip() == TABLE_END_TOKEN:
                new_line_map.append((b_idx, -1))
                i += 1

            parsed_rows = _parse_table_rows_lines(row_lines, ms, smart_latex=smart_latex)
            new_blocks.append(
                ParagraphBlock(
                    block_type=BlockType.TABLE,
                    inlines=[],
                    table=TableData(title=title, rows=parsed_rows, has_header=True),
                )
            )
            continue

        # Auto-detecção opcional de tabelas implícitas (ex: "Tabela de valores:\nx\ty\n-3\t-17") em imports/.txt
        if auto_detect_tables:
            # Caso 1: linha título + >=2 linhas tabulares imediatamente abaixo
            if (
                s
                and not _looks_like_implicit_table_row(ln)
                and (s.endswith(":") or "tabela" in s.lower())
                and i + 2 < n
                and _looks_like_implicit_table_row(raw_lines[i + 1])
                and _looks_like_implicit_table_row(raw_lines[i + 2])
            ):
                j = i + 1
                while j < n and _looks_like_implicit_table_row(raw_lines[j]):
                    j += 1
                cand = detect_table_from_text("\n".join(raw_lines[i:j]))
                if cand is not None:
                    row_lines = [raw_lines[k] for k in range(i + 1, j)]
                    parsed_rows = _parse_table_rows_lines(row_lines, ms, smart_latex=smart_latex)
                    for k in range(i, j):
                        new_line_map.append((b_idx, -1 if k == i else (k - i - 1)))
                    new_blocks.append(
                        ParagraphBlock(
                            block_type=BlockType.TABLE,
                            inlines=[],
                            table=TableData(title=cand.title, rows=parsed_rows, has_header=True),
                        )
                    )
                    i = j
                    continue

            # Caso 2: >=2 linhas tabulares consecutivas sem título acima
            if _looks_like_implicit_table_row(ln) and i + 1 < n and _looks_like_implicit_table_row(raw_lines[i + 1]):
                j = i
                while j < n and _looks_like_implicit_table_row(raw_lines[j]):
                    j += 1
                cand = detect_table_from_text("\n".join(raw_lines[i:j]))
                if cand is not None:
                    row_lines = [raw_lines[k] for k in range(i, j)]
                    parsed_rows = _parse_table_rows_lines(row_lines, ms, smart_latex=smart_latex)
                    for k in range(i, j):
                        new_line_map.append((b_idx, k - i))
                    new_blocks.append(
                        ParagraphBlock(
                            block_type=BlockType.TABLE,
                            inlines=[],
                            table=TableData(title="", rows=parsed_rows, has_header=True),
                        )
                    )
                    i = j
                    continue

        if not s:
            new_blocks.append(ParagraphBlock(block_type=BlockType.BLANK_LINE, inlines=[]))
            new_line_map.append((b_idx, -1))
            i += 1
            continue

        norm_line = _maybe_normalize_latex(ln, smart_latex)
        inlines = parse_mixed_line_to_inlines(
            norm_line,
            fraction_enabled=ms.fraction_enabled and ms.auto_fraction,
            power_enabled=ms.power_enabled,
            root_enabled=ms.root_enabled,
        )
        new_blocks.append(ParagraphBlock(block_type=BlockType.PARAGRAPH, inlines=inlines))
        new_line_map.append((b_idx, -1))
        i += 1

    if not new_blocks:
        new_blocks.append(ParagraphBlock(block_type=BlockType.PARAGRAPH, inlines=[TextRun("")]))
        new_line_map = [(0, -1)]
        new_first_line = {0: 0}

    return ParsedTextResult(blocks=new_blocks, line_map=new_line_map, block_first_line=new_first_line)
