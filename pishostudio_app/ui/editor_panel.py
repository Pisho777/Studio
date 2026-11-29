#!/usr/bin/env python3
"""
PISHO STUDIO — EDITOR PANEL (Painel Esquerdo)
Editor de texto familiar estilo Word/WordPad sincronizado 1:1 com o Document (SSOT),
com suporte a tabelas, colunas modulares, seleção bidirecional e menu de contexto inteligente.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QCoreApplication, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QContextMenuEvent,
    QFont,
    QKeyEvent,
    QSyntaxHighlighter,
    QTextBlock,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from pishostudio_app.domain import (
    BlockType,
    ColumnSectionMeta,
    Document,
    LogicalPosition,
    ParagraphBlock,
    TableData,
    TextRun,
    detect_table_from_text,
    parse_mixed_line_to_inlines,
)

PAGE_BREAK_TOKEN = "=== QUEBRA DE PÁGINA ==="
COLUMN_BREAK_TOKEN = "--- PRÓXIMA COLUNA ---"
COLUMNS_END_TOKEN = "=== FIM COLUNAS ==="
TABLE_END_TOKEN = "=== FIM TABELA ==="


class _ContextPlainTextEdit(QPlainTextEdit):
    """QPlainTextEdit com sinal de menu de contexto customizado."""

    custom_context_menu = Signal(object)  # QPoint global

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        self.custom_context_menu.emit(event.globalPos())


class _MathHighlighter(QSyntaxHighlighter):
    """Realce visual discreto para expressões matemáticas, tabelas e colunas."""

    def __init__(self, doc: QTextDocument):
        super().__init__(doc)
        self._rules = [
            (
                re.compile(r"\(\s*[^()\n]+\s*\)\s*/\s*\(\s*[^()\n]+\s*\)|(?<![A-Za-z0-9_/])\d+\s*/\s*\d+(?![/\d])"),
                QColor("#B02A37"),
                True,
            ),
            (
                re.compile(r"(?:\([^()\n]+\)|[A-Za-z0-9']+)\^(?:\([^()\n]+\)|[+-]?[A-Za-z0-9]+)|[A-Za-z0-9']+[⁰¹²³⁴⁵⁶⁷⁸⁹ⁿ]+"),
                QColor("#6F42C1"),
                True,
            ),
            (
                re.compile(r"[√∛∜]\s*(?:\([^()\n]+\)|[A-Za-z0-9Δ]+)|sqrt\s*\([^()\n]+\)"),
                QColor("#198754"),
                True,
            ),
            (
                re.compile(r"[×÷±≠≤≥≈≡]"),
                QColor("#173F73"),
                True,
            ),
        ]
        self._marker_fmt = QTextCharFormat()
        self._marker_fmt.setForeground(QColor("#0D6EFD"))
        self._marker_fmt.setFontWeight(QFont.Weight.DemiBold)

        self._break_fmt = QTextCharFormat()
        self._break_fmt.setForeground(QColor("#6C757D"))
        self._break_fmt.setFontItalic(True)

    def highlightBlock(self, text: str) -> None:
        s = text.strip()
        if s in (PAGE_BREAK_TOKEN, COLUMN_BREAK_TOKEN, COLUMNS_END_TOKEN, TABLE_END_TOKEN):
            self.setFormat(0, len(text), self._break_fmt)
            return
        if s.startswith("=== TABELA") or s.startswith("=== COLUNAS"):
            self.setFormat(0, len(text), self._marker_fmt)
            return
        for pattern, color, bold in self._rules:
            fmt = QTextCharFormat()
            fmt.setForeground(color)
            if bold:
                fmt.setFontWeight(QFont.Weight.DemiBold)
            for m in pattern.finditer(text):
                start, end = m.span()
                self.setFormat(start, end - start, fmt)


class EditorPanel(QWidget):
    """Painel esquerdo: edição confortável e sincronizada 1:1 com o Document."""

    document_edited = Signal()
    cursor_moved = Signal(int, int)                    # block_index, char_offset_in_block
    selection_changed_logical = Signal(object, object) # anchor: LogicalPosition, focus: LogicalPosition
    context_menu_requested = Signal(object)            # QPoint global

    def __init__(self, parent=None):
        super().__init__(parent)
        self._document: Optional[Document] = None
        self._syncing_from_model = False
        # Mapeamento linha do editor -> (block_index, cell_row) (-1 fora de tabela)
        self._line_map: List[Tuple[int, int]] = []
        self._block_first_line: Dict[int, int] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        header = QLabel("  Documento")
        header.setStyleSheet("font-weight: 600; font-size: 10pt; padding: 4px 2px;")
        layout.addWidget(header)

        self.text_edit = _ContextPlainTextEdit()
        self.text_edit.setObjectName("documentEditor")
        self.text_edit.setFont(QFont("Segoe UI", 12))
        self.text_edit.setPlaceholderText(
            "Comece a digitar ou cole seu texto aqui...\n\n"
            "Dica: selecione qualquer texto ou tabela e clique com o botão direito para:\n"
            "• Converter Seleção para Equação\n"
            "• Formatar como Tabela Manuscrita\n"
            "• Colocar em Colunas / Parte da Página"
        )
        self.text_edit.setTabStopDistance(32)
        layout.addWidget(self.text_edit, 1)

        self._highlighter = _MathHighlighter(self.text_edit.document())
        self.text_edit.textChanged.connect(self._on_text_changed)
        self.text_edit.cursorPositionChanged.connect(self._on_cursor_or_selection_changed)
        self.text_edit.selectionChanged.connect(self._on_cursor_or_selection_changed)
        self.text_edit.custom_context_menu.connect(self.context_menu_requested)

    def _rebuild_line_map_from_blocks(self, doc: Document) -> List[str]:
        lines: List[str] = []
        self._line_map.clear()
        self._block_first_line.clear()

        for b_idx, block in enumerate(doc.blocks):
            self._block_first_line[b_idx] = len(lines)
            if block.block_type == BlockType.PAGE_BREAK:
                lines.append(PAGE_BREAK_TOKEN)
                self._line_map.append((b_idx, -1))
            elif block.block_type == BlockType.COLUMN_BREAK:
                lines.append(COLUMN_BREAK_TOKEN)
                self._line_map.append((b_idx, -1))
            elif block.block_type == BlockType.COLUMNS_END:
                lines.append(COLUMNS_END_TOKEN)
                self._line_map.append((b_idx, -1))
            elif block.block_type == BlockType.COLUMNS_START:
                lines.append(block.plain_text())
                self._line_map.append((b_idx, -1))
            elif block.block_type == BlockType.TABLE and block.table is not None:
                t_lines = block.table.editor_lines()
                for t_i, t_ln in enumerate(t_lines):
                    row_tag = -1 if (t_i == 0 or t_i == len(t_lines) - 1) else (t_i - 1)
                    lines.append(t_ln)
                    self._line_map.append((b_idx, row_tag))
            else:
                lines.append(block.plain_text())
                self._line_map.append((b_idx, -1))
        return lines

    def set_document(self, doc: Document) -> None:
        self._document = doc
        self._syncing_from_model = True
        try:
            lines = self._rebuild_line_map_from_blocks(doc)
            self.text_edit.setPlainText("\n".join(lines))
        finally:
            self._syncing_from_model = False

    def sync_to_document(self) -> None:
        """Atualiza `Document.blocks` a partir do texto do editor preservando tabelas e colunas."""
        if self._document is None:
            return
        raw_lines = self.text_edit.toPlainText().split("\n")
        new_blocks: List[ParagraphBlock] = []
        new_line_map: List[Tuple[int, int]] = []
        new_first_line: Dict[int, int] = {}
        ms = self._document.math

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
                row_line_indices: List[int] = []
                while i < n and raw_lines[i].strip() != TABLE_END_TOKEN:
                    if raw_lines[i].strip():
                        row_lines.append(raw_lines[i])
                        row_line_indices.append(i)
                    new_line_map.append((b_idx, max(0, len(row_lines) - 1)))
                    i += 1
                if i < n and raw_lines[i].strip() == TABLE_END_TOKEN:
                    new_line_map.append((b_idx, -1))
                    i += 1

                # Converte linhas da tabela para TableData preservando matemática nas células
                parsed_rows: List[List[List]] = []
                delim = "\t" if any("\t" in r for r in row_lines) else ("|" if any("|" in r for r in row_lines) else "\t")
                for r_ln in row_lines:
                    raw_cells = [c.strip() for c in r_ln.strip().strip("|").split(delim)] if delim == "|" else [c.strip() for c in r_ln.split(delim)]
                    parsed_cells = [
                        parse_mixed_line_to_inlines(
                            c_txt,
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

                new_blocks.append(
                    ParagraphBlock(
                        block_type=BlockType.TABLE,
                        inlines=[],
                        table=TableData(title=title, rows=parsed_rows, has_header=True),
                    )
                )
                continue

            if not s:
                new_blocks.append(ParagraphBlock(block_type=BlockType.BLANK_LINE, inlines=[]))
                new_line_map.append((b_idx, -1))
                i += 1
                continue

            inlines = parse_mixed_line_to_inlines(
                ln,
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

        self._document.blocks = new_blocks
        self._line_map = new_line_map
        self._block_first_line = new_first_line

    def _on_text_changed(self) -> None:
        if self._syncing_from_model or self._document is None:
            return
        self.sync_to_document()
        self._document.touch()
        self.document_edited.emit()

    def _doc_pos_to_logical(self, abs_pos: int) -> LogicalPosition:
        doc = self.text_edit.document()
        blk = doc.findBlock(max(0, min(abs_pos, max(0, doc.characterCount() - 1))))
        if not blk.isValid():
            return LogicalPosition(0, 0, 0)
        line_num = blk.blockNumber()
        char_in_line = max(0, abs_pos - blk.position())

        b_idx, cell_row = self._line_map[line_num] if 0 <= line_num < len(self._line_map) else (line_num, -1)
        if cell_row >= 0:
            # Estima coluna dentro da linha da tabela separada por '\t' ou '|'
            txt_before = blk.text()[:char_in_line]
            delim = "\t" if "\t" in blk.text() else ("|" if "|" in blk.text() else "\t")
            col_idx = txt_before.count(delim)
            return LogicalPosition(block_index=b_idx, node_index=0, char_offset=char_in_line, cell_row=cell_row, cell_col=col_idx)

        if self._document and 0 <= b_idx < len(self._document.blocks):
            dom_blk = self._document.blocks[b_idx]
            rem = char_in_line
            for n_idx, node in enumerate(dom_blk.inlines):
                node_len = len(ParagraphBlock(inlines=[node]).plain_text())
                if rem <= node_len:
                    return LogicalPosition(block_index=b_idx, node_index=n_idx, char_offset=rem)
                rem -= node_len
            if dom_blk.inlines:
                last_n = len(dom_blk.inlines) - 1
                last_len = len(ParagraphBlock(inlines=[dom_blk.inlines[last_n]]).plain_text())
                return LogicalPosition(block_index=b_idx, node_index=last_n, char_offset=last_len)
        return LogicalPosition(block_index=b_idx, node_index=0, char_offset=char_in_line)

    def _logical_to_doc_pos(self, pos: LogicalPosition) -> int:
        doc = self.text_edit.document()
        first_line = self._block_first_line.get(pos.block_index, pos.block_index)
        target_line = first_line
        if pos.cell_row >= 0 and self._document and 0 <= pos.block_index < len(self._document.blocks):
            dom_blk = self._document.blocks[pos.block_index]
            if dom_blk.block_type == BlockType.TABLE and dom_blk.table is not None:
                target_line = first_line + 1 + pos.cell_row
        target_line = max(0, min(target_line, doc.blockCount() - 1))
        blk: QTextBlock = doc.findBlockByNumber(target_line)
        if not blk.isValid():
            return 0

        if pos.cell_row >= 0 and pos.cell_col >= 0:
            line_txt = blk.text()
            delim = "\t" if "\t" in line_txt else ("|" if "|" in line_txt else "\t")
            parts = line_txt.split(delim)
            c_idx = min(pos.cell_col, max(0, len(parts) - 1))
            off = sum(len(p) + 1 for p in parts[:c_idx]) + min(pos.char_offset, len(parts[c_idx]) if parts else 0)
            return blk.position() + max(0, min(off, len(line_txt)))

        char_off = pos.char_offset
        if self._document and 0 <= pos.block_index < len(self._document.blocks):
            dom_block = self._document.blocks[pos.block_index]
            prefix = 0
            for idx, node in enumerate(dom_block.inlines):
                if idx == pos.node_index:
                    if isinstance(node, TextRun):
                        prefix += min(pos.char_offset, len(node.text))
                    elif pos.sub_slot and hasattr(node, "slot_text") and hasattr(node, pos.sub_slot):
                        prefix += min(pos.sub_offset, len(node.slot_text(pos.sub_slot)))
                    elif pos.char_offset >= 1:
                        prefix += len(ParagraphBlock(inlines=[node]).plain_text())
                    break
                prefix += len(ParagraphBlock(inlines=[node]).plain_text())
            char_off = prefix
        char_off = max(0, min(char_off, len(blk.text())))
        return blk.position() + char_off

    def _on_cursor_or_selection_changed(self) -> None:
        if self._syncing_from_model:
            return
        cur = self.text_edit.textCursor()
        anchor_lp = self._doc_pos_to_logical(cur.anchor())
        focus_lp = self._doc_pos_to_logical(cur.position())
        self.cursor_moved.emit(focus_lp.block_index, focus_lp.char_offset)
        self.selection_changed_logical.emit(anchor_lp, focus_lp)

    def current_logical_cursor_and_selection(self) -> Tuple[LogicalPosition, LogicalPosition]:
        cur = self.text_edit.textCursor()
        return self._doc_pos_to_logical(cur.anchor()), self._doc_pos_to_logical(cur.position())

    def insert_text_at_cursor(self, text: str) -> None:
        cur = self.text_edit.textCursor()
        cur.insertText(text)
        self.text_edit.setTextCursor(cur)
        self.text_edit.setFocus()

    def insert_page_break(self) -> None:
        cur = self.text_edit.textCursor()
        if cur.positionInBlock() > 0:
            cur.insertText("\n")
        cur.insertText(f"{PAGE_BREAK_TOKEN}\n")
        self.text_edit.setTextCursor(cur)
        self.text_edit.setFocus()

    def insert_column_break(self) -> None:
        cur = self.text_edit.textCursor()
        if cur.positionInBlock() > 0:
            cur.insertText("\n")
        cur.insertText(f"{COLUMN_BREAK_TOKEN}\n")
        self.text_edit.setTextCursor(cur)
        self.text_edit.setFocus()

    def focus_logical_position(self, pos: LogicalPosition, focus_widget: bool = True) -> None:
        """Sincronização reversa: clique no preview posiciona o cursor no editor."""
        abs_p = self._logical_to_doc_pos(pos)
        cur = self.text_edit.textCursor()
        cur.setPosition(abs_p)
        self._syncing_from_model = True
        try:
            self.text_edit.setTextCursor(cur)
            self.text_edit.ensureCursorVisible()
            if focus_widget:
                self.text_edit.setFocus()
        finally:
            self._syncing_from_model = False

    def select_logical_range(self, anchor: LogicalPosition, focus: LogicalPosition) -> None:
        """Espelha seleção de texto feita no preview diretamente no editor."""
        p0 = self._logical_to_doc_pos(anchor)
        p1 = self._logical_to_doc_pos(focus)
        cur = self.text_edit.textCursor()
        cur.setPosition(p0)
        cur.setPosition(p1, QTextCursor.MoveMode.KeepAnchor)
        self._syncing_from_model = True
        try:
            self.text_edit.setTextCursor(cur)
            self.text_edit.ensureCursorVisible()
        finally:
            self._syncing_from_model = False

    def handle_preview_key_event(self, event: QKeyEvent) -> bool:
        """Encaminha digitação/atalhos quando o foco está no preview manuscrito."""
        clone = QKeyEvent(
            event.type(),
            event.key(),
            event.modifiers(),
            event.text(),
            event.isAutoRepeat(),
            event.count(),
        )
        res = QCoreApplication.sendEvent(self.text_edit, clone)
        self.text_edit.ensureCursorVisible()
        return bool(res)

    def get_selected_text(self) -> str:
        return self.text_edit.textCursor().selectedText().replace("\u2029", "\n")

    def get_selected_or_current_line_text(self) -> Tuple[str, bool]:
        """Retorna (texto, is_explicit_selection)."""
        cur = self.text_edit.textCursor()
        if cur.hasSelection():
            return cur.selectedText().replace("\u2029", "\n"), True
        return cur.block().text(), False

    def replace_selection_or_current_line(self, new_text: str) -> None:
        cur = self.text_edit.textCursor()
        if not cur.hasSelection():
            cur.movePosition(QTextCursor.MoveOperation.StartOfBlock)
            cur.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        cur.insertText(new_text)
        self.text_edit.setTextCursor(cur)

    def wrap_selection_with_lines(self, header_line: str, footer_line: str) -> None:
        """Envolve linhas selecionadas (ou o bloco atual) com marcadores modulares."""
        cur = self.text_edit.textCursor()
        doc = self.text_edit.document()
        if cur.hasSelection():
            s_pos = min(cur.anchor(), cur.position())
            e_pos = max(cur.anchor(), cur.position())
            s_blk = doc.findBlock(s_pos)
            e_blk = doc.findBlock(max(s_pos, e_pos - 1) if e_pos > s_pos else s_pos)
        else:
            s_blk = cur.block()
            e_blk = s_blk

        cur.setPosition(s_blk.position())
        cur.setPosition(e_blk.position() + len(e_blk.text()), QTextCursor.MoveMode.KeepAnchor)
        selected_block_text = cur.selectedText().replace("\u2029", "\n")
        cur.insertText(f"{header_line}\n{selected_block_text}\n{footer_line}")
        self.text_edit.setTextCursor(cur)

    def format_selection_as_table(self, candidate) -> None:
        """Substitui o trecho selecionado por bloco === TABELA === ... === FIM TABELA ===."""
        title_line = f"=== TABELA: {candidate.title} ===" if candidate.title else "=== TABELA ==="
        body_lines = ["\t".join(candidate.headers)]
        for r in candidate.rows:
            body_lines.append("\t".join(r))
        replacement = "\n".join([title_line, *body_lines, TABLE_END_TOKEN])

        cur = self.text_edit.textCursor()
        if cur.hasSelection():
            s_pos = min(cur.anchor(), cur.position())
            e_pos = max(cur.anchor(), cur.position())
            s_blk = self.text_edit.document().findBlock(s_pos)
            e_blk = self.text_edit.document().findBlock(max(s_pos, e_pos - 1) if e_pos > s_pos else s_pos)
            cur.setPosition(s_blk.position())
            cur.setPosition(e_blk.position() + len(e_blk.text()), QTextCursor.MoveMode.KeepAnchor)
        cur.insertText(replacement)
        self.text_edit.setTextCursor(cur)

    def get_current_block_math_expression(self) -> Optional[str]:
        cur = self.text_edit.textCursor()
        return cur.block().text().strip() or None

    def replace_block_text(self, block_index: int, new_text: str) -> None:
        doc = self.text_edit.document()
        first_line = self._block_first_line.get(block_index, block_index)
        block = doc.findBlockByNumber(first_line)
        if not block.isValid():
            return
        cur = QTextCursor(block)
        cur.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        cur.insertText(new_text)
        self.text_edit.setTextCursor(cur)
        self.text_edit.setFocus()

    def stats(self) -> tuple[int, int]:
        txt = self.text_edit.toPlainText()
        for tok in (PAGE_BREAK_TOKEN, COLUMN_BREAK_TOKEN, COLUMNS_END_TOKEN, TABLE_END_TOKEN):
            txt = txt.replace(tok, "")
        txt = re.sub(r"===\s*(?:TABELA|COLUNAS)[^=\n]*===", "", txt)
        words = len(txt.split())
        chars = len(txt.replace("\n", ""))
        return words, chars
