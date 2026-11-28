#!/usr/bin/env python3
"""
PISHO STUDIO — DOCUMENT OPERATIONS (Puro Python / Reversível)
Operações puras de edição sobre o Document Model com suporte exato a Undo/Redo.

Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .document import (
    BlockType,
    Document,
    FractionNode,
    InlineNode,
    LogicalPosition,
    ParagraphBlock,
    PowerNode,
    RootNode,
    SelectionRange,
    SymbolNode,
    TextRun,
)

_MATH_SLOTS = {
    FractionNode: ("numerator", "denominator"),
    PowerNode: ("base", "exponent"),
    RootNode: ("index", "radicand"),
}


@dataclass(frozen=True)
class UndoRecord:
    """Registro imutável para reversão exata (Undo/Redo) de uma operação."""
    description: str
    start_block: int
    before_block_count: int
    after_block_count: int
    before_blocks: Tuple[ParagraphBlock, ...]
    after_blocks: Tuple[ParagraphBlock, ...]
    before_cursor: LogicalPosition
    after_cursor: LogicalPosition
    before_selection: Optional[SelectionRange]
    after_selection: Optional[SelectionRange]
    before_modified: bool
    after_modified: bool
    before_revision: int
    after_revision: int


@dataclass(frozen=True)
class OperationResult:
    """Resultado de uma operação de edição."""
    document: Document
    cursor: LogicalPosition
    selection: Optional[SelectionRange]
    undo_record: UndoRecord


def _ensure_non_empty_doc(doc: Document) -> None:
    if not doc.blocks:
        doc.blocks.append(ParagraphBlock(block_type=BlockType.PARAGRAPH, inlines=[TextRun("")]))


def _normalize_block_inlines(block: ParagraphBlock) -> None:
    """Mescla TextRuns adjacentes e garante consistência de BLANK_LINE/PARAGRAPH."""
    merged: List[InlineNode] = []
    for node in block.inlines:
        if isinstance(node, TextRun):
            if merged and isinstance(merged[-1], TextRun) and merged[-1].style == node.style:
                merged[-1].text += node.text
            else:
                merged.append(node)
        else:
            merged.append(node)

    # Remove TextRuns vazios se houver outros nós no bloco
    if len(merged) > 1:
        merged = [n for n in merged if not (isinstance(n, TextRun) and n.text == "")]

    if not merged:
        block.inlines = []
        block.block_type = BlockType.BLANK_LINE
    elif len(merged) == 1 and isinstance(merged[0], TextRun) and merged[0].text == "":
        block.inlines = [merged[0]]
        if block.block_type == BlockType.BLANK_LINE:
            block.block_type = BlockType.PARAGRAPH
    else:
        block.inlines = merged
        if block.block_type == BlockType.BLANK_LINE:
            block.block_type = BlockType.PARAGRAPH


def _clamp_position(doc: Document, pos: LogicalPosition) -> LogicalPosition:
    _ensure_non_empty_doc(doc)
    b_idx = max(0, min(pos.block_index, len(doc.blocks) - 1))
    block = doc.blocks[b_idx]
    if not block.inlines:
        return LogicalPosition(block_index=b_idx, node_index=0, char_offset=0)
    n_idx = max(0, min(pos.node_index, len(block.inlines) - 1))
    node = block.inlines[n_idx]
    if pos.sub_slot and isinstance(node, (FractionNode, PowerNode, RootNode)):
        slots = _MATH_SLOTS[type(node)]
        slot = pos.sub_slot if pos.sub_slot in slots else slots[0]
        val = node.slot_text(slot)
        s_off = max(0, min(pos.sub_offset, len(val)))
        return LogicalPosition(b_idx, n_idx, 0, sub_slot=slot, sub_offset=s_off)
    if isinstance(node, TextRun):
        c_off = max(0, min(pos.char_offset, len(node.text)))
    else:
        c_off = max(0, min(pos.char_offset, 1))
    return LogicalPosition(b_idx, n_idx, c_off)


def _pos_sort_key(pos: LogicalPosition) -> Tuple[int, int, int, int]:
    return (pos.block_index, pos.node_index, pos.char_offset, pos.sub_offset)


def _ordered_selection(sel: SelectionRange) -> Tuple[LogicalPosition, LogicalPosition]:
    if _pos_sort_key(sel.anchor) <= _pos_sort_key(sel.focus):
        return sel.anchor, sel.focus
    return sel.focus, sel.anchor


def _snapshot_blocks(doc: Document, start: int, count: int) -> Tuple[ParagraphBlock, ...]:
    return tuple(copy.deepcopy(b) for b in doc.blocks[start : start + count])


def _build_undo(
    doc: Document,
    description: str,
    start_block: int,
    before_count: int,
    before_blocks: Tuple[ParagraphBlock, ...],
    before_cursor: LogicalPosition,
    before_selection: Optional[SelectionRange],
    before_modified: bool,
    before_revision: int,
    after_cursor: LogicalPosition,
    after_selection: Optional[SelectionRange],
) -> UndoRecord:
    after_count = max(0, len(doc.blocks) - (before_revision * 0) )  # placeholder, computed below
    delta = len(before_blocks)
    # Calcula quantos blocos existem agora na região modificada:
    # len(doc.blocks) = old_len - before_count + after_count =>
    # passamos after_count explícito via wrapper; aqui calculamos direto:
    raise NotImplementedError


def _make_undo_record(
    doc: Document,
    description: str,
    start_block: int,
    before_blocks: Tuple[ParagraphBlock, ...],
    after_block_count: int,
    before_cursor: LogicalPosition,
    before_selection: Optional[SelectionRange],
    before_modified: bool,
    before_revision: int,
    after_cursor: LogicalPosition,
    after_selection: Optional[SelectionRange],
) -> UndoRecord:
    after_blocks = _snapshot_blocks(doc, start_block, after_block_count)
    return UndoRecord(
        description=description,
        start_block=start_block,
        before_block_count=len(before_blocks),
        after_block_count=after_block_count,
        before_blocks=before_blocks,
        after_blocks=after_blocks,
        before_cursor=before_cursor,
        after_cursor=after_cursor,
        before_selection=before_selection,
        after_selection=after_selection,
        before_modified=before_modified,
        after_modified=doc.modified,
        before_revision=before_revision,
        after_revision=doc.revision,
    )


def apply_undo(doc: Document, record: UndoRecord) -> OperationResult:
    """Reverte exatamente uma operação usando seu UndoRecord."""
    s = record.start_block
    doc.blocks[s : s + record.after_block_count] = [copy.deepcopy(b) for b in record.before_blocks]
    doc.modified = record.before_modified
    doc.revision = record.before_revision
    return OperationResult(doc, record.before_cursor, record.before_selection, record)


def apply_redo(doc: Document, record: UndoRecord) -> OperationResult:
    """Reaplica exatamente uma operação usando seu UndoRecord."""
    s = record.start_block
    doc.blocks[s : s + record.before_block_count] = [copy.deepcopy(b) for b in record.after_blocks]
    doc.modified = record.after_modified
    doc.revision = record.after_revision
    return OperationResult(doc, record.after_cursor, record.after_selection, record)


# ─── Operações Públicas ───

def insert_text(doc: Document, pos: LogicalPosition, text: str) -> OperationResult:
    """Insere texto simples (sem quebras de linha) na posição lógica."""
    if "\n" in text:
        return paste_multiline_text(doc, pos, text)

    _ensure_non_empty_doc(doc)
    before_mod, before_rev = doc.modified, doc.revision
    pos = _clamp_position(doc, pos)
    before_blocks = _snapshot_blocks(doc, pos.block_index, 1)

    if pos.is_inside_math:
        return edit_math_slot(doc, pos, insert_text_val=text)

    block = doc.blocks[pos.block_index]
    if not block.inlines:
        block.inlines = [TextRun(text)]
        new_cursor = LogicalPosition(pos.block_index, 0, len(text))
    else:
        node = block.inlines[pos.node_index]
        if isinstance(node, TextRun):
            node.text = node.text[: pos.char_offset] + text + node.text[pos.char_offset :]
            new_offset = pos.char_offset + len(text)
            new_cursor = LogicalPosition(pos.block_index, pos.node_index, new_offset)
        else:
            # Insere novo TextRun antes (char_offset == 0) ou depois (char_offset >= 1) do nó não-texto
            insert_idx = pos.node_index if pos.char_offset == 0 else pos.node_index + 1
            block.inlines.insert(insert_idx, TextRun(text))
            new_cursor = LogicalPosition(pos.block_index, insert_idx, len(text))

    _normalize_block_inlines(block)
    # Recalcula node_index após normalização se houver mesclagem
    if new_cursor.node_index >= len(block.inlines):
        new_cursor = LogicalPosition(pos.block_index, max(0, len(block.inlines) - 1), len(text))
    doc.touch()
    record = _make_undo_record(
        doc, f"Inserir '{text}'", pos.block_index, before_blocks, 1,
        pos, None, before_mod, before_rev, new_cursor, None,
    )
    return OperationResult(doc, new_cursor, None, record)


def edit_math_slot(
    doc: Document,
    pos: LogicalPosition,
    insert_text_val: str = "",
    delete_left: bool = False,
    delete_right: bool = False,
) -> OperationResult:
    """Edita um campo interno (numerador, denominador, base, expoente, índice, radicando)."""
    _ensure_non_empty_doc(doc)
    before_mod, before_rev = doc.modified, doc.revision
    pos = _clamp_position(doc, pos)
    before_blocks = _snapshot_blocks(doc, pos.block_index, 1)

    block = doc.blocks[pos.block_index]
    node = block.inlines[pos.node_index]
    if not pos.sub_slot or not isinstance(node, (FractionNode, PowerNode, RootNode)):
        raise ValueError(f"Posição lógica não aponta para um slot matemático: {pos}")

    val = node.slot_text(pos.sub_slot)
    off = pos.sub_offset

    if insert_text_val:
        new_val = val[:off] + insert_text_val + val[off:]
        new_off = off + len(insert_text_val)
    elif delete_left and off > 0:
        new_val = val[: off - 1] + val[off:]
        new_off = off - 1
    elif delete_right and off < len(val):
        new_val = val[:off] + val[off + 1 :]
        new_off = off
    else:
        new_val = val
        new_off = off

    setattr(node, pos.sub_slot, [TextRun(new_val)] if new_val else [])
    new_cursor = LogicalPosition(pos.block_index, pos.node_index, 0, sub_slot=pos.sub_slot, sub_offset=new_off)
    doc.touch()
    record = _make_undo_record(
        doc, f"Editar {pos.sub_slot}", pos.block_index, before_blocks, 1,
        pos, None, before_mod, before_rev, new_cursor, None,
    )
    return OperationResult(doc, new_cursor, None, record)


def _delete_within_single_block(block: ParagraphBlock, start: LogicalPosition, end: LogicalPosition) -> LogicalPosition:
    """Remove conteúdo entre start e end dentro do mesmo bloco."""
    if start.node_index == end.node_index:
        node = block.inlines[start.node_index]
        if isinstance(node, TextRun):
            node.text = node.text[: start.char_offset] + node.text[end.char_offset :]
            _normalize_block_inlines(block)
            return LogicalPosition(start.block_index, min(start.node_index, max(0, len(block.inlines) - 1)), start.char_offset)
        else:
            # Nó atômico selecionado por inteiro (0 -> 1)
            if start.char_offset == 0 and end.char_offset >= 1:
                block.inlines.pop(start.node_index)
                _normalize_block_inlines(block)
                return LogicalPosition(start.block_index, min(start.node_index, max(0, len(block.inlines) - 1)), 0)
            return start

    # Seleção entre múltiplos nós no mesmo bloco
    first = block.inlines[start.node_index]
    last = block.inlines[end.node_index]
    prefix_nodes: List[InlineNode] = list(block.inlines[: start.node_index])
    suffix_nodes: List[InlineNode] = list(block.inlines[end.node_index + 1 :])

    if isinstance(first, TextRun):
        kept_left = first.text[: start.char_offset]
        if kept_left:
            prefix_nodes.append(TextRun(kept_left, first.style))
    elif start.char_offset >= 1:
        prefix_nodes.append(first)

    if isinstance(last, TextRun):
        kept_right = last.text[end.char_offset :]
        if kept_right:
            suffix_nodes.insert(0, TextRun(kept_right, last.style))
    elif end.char_offset == 0:
        suffix_nodes.insert(0, last)

    block.inlines = prefix_nodes + suffix_nodes
    _normalize_block_inlines(block)
    target_node_idx = max(0, min(len(prefix_nodes) - 1, len(block.inlines) - 1)) if prefix_nodes else 0
    target_off = len(prefix_nodes[-1].text) if (prefix_nodes and isinstance(prefix_nodes[-1], TextRun)) else 0
    return LogicalPosition(start.block_index, target_node_idx, target_off)


def delete_range(doc: Document, selection: SelectionRange) -> OperationResult:
    """Remove o intervalo selecionado (intra-nó, entre nós ou entre múltiplos blocos)."""
    _ensure_non_empty_doc(doc)
    before_mod, before_rev = doc.modified, doc.revision
    start, end = _ordered_selection(selection)
    start = _clamp_position(doc, start)
    end = _clamp_position(doc, end)

    count = end.block_index - start.block_index + 1
    before_blocks = _snapshot_blocks(doc, start.block_index, count)

    if start == end:
        record = _make_undo_record(
            doc, "Exclusão vazia", start.block_index, before_blocks, count,
            end, selection, before_mod, before_rev, start, None,
        )
        return OperationResult(doc, start, None, record)

    if start.block_index == end.block_index:
        new_cursor = _delete_within_single_block(doc.blocks[start.block_index], start, end)
        after_count = 1
    else:
        first_block = doc.blocks[start.block_index]
        last_block = doc.blocks[end.block_index]

        # Trunca cauda do primeiro bloco e cabeça do último
        end_of_first = LogicalPosition(start.block_index, max(0, len(first_block.inlines) - 1),
                                       len(first_block.inlines[-1].text) if (first_block.inlines and isinstance(first_block.inlines[-1], TextRun)) else 1)
        new_cursor = _delete_within_single_block(first_block, start, end_of_first)

        start_of_last = LogicalPosition(end.block_index, 0, 0)
        _delete_within_single_block(last_block, start_of_last, end)

        first_block.inlines.extend(last_block.inlines)
        _normalize_block_inlines(first_block)
        del doc.blocks[start.block_index + 1 : end.block_index + 1]
        after_count = 1

    doc.touch()
    record = _make_undo_record(
        doc, "Excluir seleção", start.block_index, before_blocks, after_count,
        end, selection, before_mod, before_rev, new_cursor, None,
    )
    return OperationResult(doc, new_cursor, None, record)


def replace_selection(doc: Document, selection: SelectionRange, text: str) -> OperationResult:
    """Substitui uma seleção por novo texto (com suporte exato a Undo único)."""
    _ensure_non_empty_doc(doc)
    before_mod, before_rev = doc.modified, doc.revision
    start, end = _ordered_selection(selection)
    start = _clamp_position(doc, start)
    end = _clamp_position(doc, end)

    count = end.block_index - start.block_index + 1
    before_blocks = _snapshot_blocks(doc, start.block_index, count)

    del_res = delete_range(doc, SelectionRange(start, end))
    ins_res = paste_multiline_text(doc, del_res.cursor, text) if "\n" in text else insert_text(doc, del_res.cursor, text)
    doc.modified = True
    doc.revision = before_rev + 1

    after_count = len(doc.blocks) - (len(doc.blocks) - ins_res.undo_record.after_block_count)
    # Calcula quantos blocos ocupam a região substituída:
    after_count = 1 + text.count("\n") if "\n" in text else 1
    record = _make_undo_record(
        doc, "Substituir seleção", start.block_index, before_blocks, after_count,
        end, selection, before_mod, before_rev, ins_res.cursor, None,
    )
    return OperationResult(doc, ins_res.cursor, None, record)


def split_paragraph(doc: Document, pos: LogicalPosition) -> OperationResult:
    """Divide o parágrafo atual na posição lógica (Enter)."""
    _ensure_non_empty_doc(doc)
    before_mod, before_rev = doc.modified, doc.revision
    pos = _clamp_position(doc, pos)
    before_blocks = _snapshot_blocks(doc, pos.block_index, 1)

    block = doc.blocks[pos.block_index]
    if not block.inlines:
        new_block = ParagraphBlock(block_type=BlockType.BLANK_LINE, inlines=[])
        doc.blocks.insert(pos.block_index + 1, new_block)
        new_cursor = LogicalPosition(pos.block_index + 1, 0, 0)
    else:
        node = block.inlines[pos.node_index]
        left_inlines = list(block.inlines[: pos.node_index])
        right_inlines = list(block.inlines[pos.node_index + 1 :])
        if isinstance(node, TextRun):
            l_txt = node.text[: pos.char_offset]
            r_txt = node.text[pos.char_offset :]
            if l_txt:
                left_inlines.append(TextRun(l_txt, node.style))
            if r_txt:
                right_inlines.insert(0, TextRun(r_txt, node.style))
        else:
            if pos.char_offset == 0:
                right_inlines.insert(0, node)
            else:
                left_inlines.append(node)

        block.inlines = left_inlines
        _normalize_block_inlines(block)
        new_block = ParagraphBlock(block_type=BlockType.PARAGRAPH, inlines=right_inlines or [TextRun("")])
        _normalize_block_inlines(new_block)
        doc.blocks.insert(pos.block_index + 1, new_block)
        new_cursor = LogicalPosition(pos.block_index + 1, 0, 0)

    doc.touch()
    record = _make_undo_record(
        doc, "Quebrar parágrafo", pos.block_index, before_blocks, 2,
        pos, None, before_mod, before_rev, new_cursor, None,
    )
    return OperationResult(doc, new_cursor, None, record)


def merge_paragraphs(doc: Document, block_index: int) -> OperationResult:
    """Junta o parágrafo `block_index` ao final de `block_index - 1` (Backspace no início da linha)."""
    _ensure_non_empty_doc(doc)
    if block_index <= 0 or block_index >= len(doc.blocks):
        pos = LogicalPosition(0, 0, 0)
        rec = _make_undo_record(doc, "Junção ignorada", 0, _snapshot_blocks(doc, 0, 1), 1, pos, None, doc.modified, doc.revision, pos, None)
        return OperationResult(doc, pos, None, rec)

    before_mod, before_rev = doc.modified, doc.revision
    before_cursor = LogicalPosition(block_index, 0, 0)
    before_blocks = _snapshot_blocks(doc, block_index - 1, 2)

    prev_block = doc.blocks[block_index - 1]
    curr_block = doc.blocks[block_index]

    join_node_idx = max(0, len(prev_block.inlines) - 1)
    join_offset = len(prev_block.inlines[-1].text) if (prev_block.inlines and isinstance(prev_block.inlines[-1], TextRun)) else (1 if prev_block.inlines else 0)

    prev_block.inlines.extend(curr_block.inlines)
    _normalize_block_inlines(prev_block)
    del doc.blocks[block_index]

    new_cursor = LogicalPosition(block_index - 1, join_node_idx, join_offset)
    doc.touch()
    record = _make_undo_record(
        doc, "Juntar parágrafos", block_index - 1, before_blocks, 1,
        before_cursor, None, before_mod, before_rev, new_cursor, None,
    )
    return OperationResult(doc, new_cursor, None, record)


def paste_multiline_text(
    doc: Document,
    pos: LogicalPosition,
    text: str,
    selection: Optional[SelectionRange] = None,
) -> OperationResult:
    """Cola texto com uma ou múltiplas linhas preservando Undo único."""
    _ensure_non_empty_doc(doc)
    before_mod, before_rev = doc.modified, doc.revision
    start_pos = _clamp_position(doc, pos)

    if selection and not selection.is_empty:
        s_a, s_b = _ordered_selection(selection)
        start_block = s_a.block_index
        before_count = s_b.block_index - s_a.block_index + 1
        before_blocks = _snapshot_blocks(doc, start_block, before_count)
        del_res = delete_range(doc, selection)
        start_pos = del_res.cursor
    else:
        start_block = start_pos.block_index
        before_blocks = _snapshot_blocks(doc, start_block, 1)

    lines = text.split("\n")
    if len(lines) == 1:
        res = insert_text(doc, start_pos, lines[0])
        doc.revision = before_rev + 1
        record = _make_undo_record(
            doc, "Colar texto", start_block, before_blocks, 1,
            pos, selection, before_mod, before_rev, res.cursor, None,
        )
        return OperationResult(doc, res.cursor, None, record)

    # Divide o bloco inicial no cursor
    split_res = split_paragraph(doc, start_pos)
    first_block = doc.blocks[start_pos.block_index]
    tail_block = doc.blocks[start_pos.block_index + 1]

    # Adiciona primeira linha colada ao fim do primeiro bloco
    if lines[0]:
        first_block.inlines.append(TextRun(lines[0]))
        _normalize_block_inlines(first_block)

    # Cria blocos intermediários
    middle_blocks = [
        ParagraphBlock(
            block_type=BlockType.BLANK_LINE if not ln.strip() else BlockType.PARAGRAPH,
            inlines=[] if not ln.strip() else [TextRun(ln)],
        )
        for ln in lines[1:-1]
    ]
    for idx, mb in enumerate(middle_blocks):
        doc.blocks.insert(start_pos.block_index + 1 + idx, mb)

    # Insere última linha colada no início do bloco final
    last_line = lines[-1]
    if last_line:
        tail_block.inlines.insert(0, TextRun(last_line))
        _normalize_block_inlines(tail_block)
    new_cursor = LogicalPosition(start_pos.block_index + len(lines) - 1, 0, len(last_line))

    doc.modified = True
    doc.revision = before_rev + 1
    after_count = len(lines)
    record = _make_undo_record(
        doc, "Colar múltiplas linhas", start_block, before_blocks, after_count,
        pos, selection, before_mod, before_rev, new_cursor, None,
    )
    return OperationResult(doc, new_cursor, None, record)


def insert_math_node(
    doc: Document,
    pos: LogicalPosition,
    node: InlineNode,
    selection: Optional[SelectionRange] = None,
) -> OperationResult:
    """Insere um nó matemático estruturado (FractionNode, PowerNode, RootNode, SymbolNode)."""
    _ensure_non_empty_doc(doc)
    before_mod, before_rev = doc.modified, doc.revision

    if selection and not selection.is_empty:
        s_a, s_b = _ordered_selection(selection)
        start_block = s_a.block_index
        before_blocks = _snapshot_blocks(doc, start_block, s_b.block_index - s_a.block_index + 1)
        pos = delete_range(doc, selection).cursor
    else:
        pos = _clamp_position(doc, pos)
        start_block = pos.block_index
        before_blocks = _snapshot_blocks(doc, start_block, 1)

    block = doc.blocks[pos.block_index]
    if not block.inlines:
        block.inlines = [node]
        new_idx = 0
    else:
        cur = block.inlines[pos.node_index]
        if isinstance(cur, TextRun):
            left = cur.text[: pos.char_offset]
            right = cur.text[pos.char_offset :]
            replacement: List[InlineNode] = []
            if left:
                replacement.append(TextRun(left, cur.style))
            new_idx = pos.node_index + len(replacement)
            replacement.append(node)
            if right:
                replacement.append(TextRun(right, cur.style))
            block.inlines[pos.node_index : pos.node_index + 1] = replacement
        else:
            new_idx = pos.node_index if pos.char_offset == 0 else pos.node_index + 1
            block.inlines.insert(new_idx, node)

    _normalize_block_inlines(block)
    new_cursor = LogicalPosition(pos.block_index, min(new_idx, len(block.inlines) - 1), 1)
    doc.modified = True
    doc.revision = before_rev + 1
    record = _make_undo_record(
        doc, f"Inserir {getattr(node, 'kind', 'math')}", start_block, before_blocks, 1,
        pos, selection, before_mod, before_rev, new_cursor, None,
    )
    return OperationResult(doc, new_cursor, None, record)


def remove_math_node(doc: Document, block_index: int, node_index: int) -> OperationResult:
    """Remove um nó matemático inteiro de um parágrafo."""
    pos_start = LogicalPosition(block_index, node_index, 0)
    pos_end = LogicalPosition(block_index, node_index, 1)
    return delete_range(doc, SelectionRange(pos_start, pos_end))


def move_cursor(doc: Document, pos: LogicalPosition, direction: str) -> LogicalPosition:
    """
    Movimentação lógica determinística do cursor, incluindo entrada e saída
    de sub-slots matemáticos (numerador/denominador, base/expoente, índice/radicando).
    """
    _ensure_non_empty_doc(doc)
    pos = _clamp_position(doc, pos)
    block = doc.blocks[pos.block_index]

    if direction == "home":
        return LogicalPosition(pos.block_index, 0, 0)
    if direction == "end":
        if not block.inlines:
            return LogicalPosition(pos.block_index, 0, 0)
        last_idx = len(block.inlines) - 1
        last = block.inlines[last_idx]
        return LogicalPosition(pos.block_index, last_idx, len(last.text) if isinstance(last, TextRun) else 1)

    if direction == "right":
        if not block.inlines:
            if pos.block_index + 1 < len(doc.blocks):
                return LogicalPosition(pos.block_index + 1, 0, 0)
            return pos
        node = block.inlines[pos.node_index]
        if pos.sub_slot and isinstance(node, (FractionNode, PowerNode, RootNode)):
            slots = _MATH_SLOTS[type(node)]
            val = node.slot_text(pos.sub_slot)
            if pos.sub_offset < len(val):
                return LogicalPosition(pos.block_index, pos.node_index, 0, pos.sub_slot, pos.sub_offset + 1)
            slot_idx = slots.index(pos.sub_slot)
            if slot_idx + 1 < len(slots):
                return LogicalPosition(pos.block_index, pos.node_index, 0, slots[slot_idx + 1], 0)
            return LogicalPosition(pos.block_index, pos.node_index, 1)

        if isinstance(node, TextRun) and pos.char_offset < len(node.text):
            return LogicalPosition(pos.block_index, pos.node_index, pos.char_offset + 1)
        if isinstance(node, (FractionNode, PowerNode, RootNode)) and pos.char_offset == 0:
            first_slot = _MATH_SLOTS[type(node)][0]
            return LogicalPosition(pos.block_index, pos.node_index, 0, first_slot, 0)
        if isinstance(node, SymbolNode) and pos.char_offset == 0:
            return LogicalPosition(pos.block_index, pos.node_index, 1)
        if pos.node_index + 1 < len(block.inlines):
            return LogicalPosition(pos.block_index, pos.node_index + 1, 0)
        if pos.block_index + 1 < len(doc.blocks):
            return LogicalPosition(pos.block_index + 1, 0, 0)
        return pos

    if direction == "left":
        if not block.inlines:
            if pos.block_index > 0:
                return move_cursor(doc, LogicalPosition(pos.block_index - 1, 0, 0), "end")
            return pos
        node = block.inlines[pos.node_index]
        if pos.sub_slot and isinstance(node, (FractionNode, PowerNode, RootNode)):
            slots = _MATH_SLOTS[type(node)]
            if pos.sub_offset > 0:
                return LogicalPosition(pos.block_index, pos.node_index, 0, pos.sub_slot, pos.sub_offset - 1)
            slot_idx = slots.index(pos.sub_slot)
            if slot_idx > 0:
                prev_slot = slots[slot_idx - 1]
                return LogicalPosition(pos.block_index, pos.node_index, 0, prev_slot, len(node.slot_text(prev_slot)))
            return LogicalPosition(pos.block_index, pos.node_index, 0)

        if isinstance(node, TextRun) and pos.char_offset > 0:
            return LogicalPosition(pos.block_index, pos.node_index, pos.char_offset - 1)
        if isinstance(node, (FractionNode, PowerNode, RootNode)) and pos.char_offset >= 1:
            last_slot = _MATH_SLOTS[type(node)][-1]
            return LogicalPosition(pos.block_index, pos.node_index, 0, last_slot, len(node.slot_text(last_slot)))
        if isinstance(node, SymbolNode) and pos.char_offset >= 1:
            return LogicalPosition(pos.block_index, pos.node_index, 0)
        if pos.node_index > 0:
            prev_node = block.inlines[pos.node_index - 1]
            off = len(prev_node.text) if isinstance(prev_node, TextRun) else 1
            return LogicalPosition(pos.block_index, pos.node_index - 1, off)
        if pos.block_index > 0:
            return move_cursor(doc, LogicalPosition(pos.block_index - 1, 0, 0), "end")
        return pos

    return pos
